"""PostgreSQL implementation of the database adapter contract.

Phase 2.2-I uses ``psycopg`` 3 with a bounded ``psycopg_pool`` pool. The adapter
keeps the same public helper API as SQLite, translates ``?`` placeholders and
``LIKE`` safely, verifies the versioned schema at startup and never falls back to
SQLite when a DSN is configured.

Storage representations follow ADR-0010: TEXT ids/timestamps/JSON, SMALLINT
booleans and DOUBLE PRECISION numerics. That keeps API response shapes and the
existing service SQL unchanged.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from backend.core.config import BaseConfig
from backend.core.db.base import DatabaseAdapter
from backend.core.db.dialect import POSTGRES_DIALECT, Dialect
from backend.core.db.errors import (
    DatabaseConfigurationError,
    DatabaseError,
    DatabaseMigrationError,
    DatabaseUnavailableError,
)
from backend.core.db.migrations import (
    apply_migrations,
    verify_migrations,
)
from backend.core.db.sql_translation import prepare_sql
from backend.core.db.urls import (
    database_url_ssl_mode,
    is_transaction_pooler,
    parse_database_url,
    redacted_database_url,
)

_LOGGER = logging.getLogger(__name__)

# The columns the service layer relies on. Additive migrations may add more, but
# a missing required column means the schema is not the one this build expects.
EXPECTED_COLUMNS: Dict[str, Tuple[str, ...]] = {
    'datasets': (
        'id', 'name', 'original_filename', 'stored_filename', 'raw_path',
        'cleaned_path', 'file_size', 'encoding', 'delimiter', 'row_count',
        'column_count', 'columns_json', 'schema_json', 'missing_values',
        'duplicate_count', 'invalid_dates', 'invalid_numeric', 'quality_score',
        'completeness', 'status', 'quality_json', 'processing_mode',
        'created_at', 'updated_at',
    ),
    'jobs': (
        'id', 'dataset_id', 'job_type', 'mode', 'execution_mode', 'status',
        'progress', 'created_at', 'started_at', 'completed_at',
        'duration_seconds', 'hadoop_app_id', 'output_path', 'quarantine_path',
        'summary_json', 'config_json', 'logs', 'error',
    ),
    'reports': (
        'id', 'dataset_id', 'job_id', 'report_type', 'format', 'path',
        'summary_json', 'created_at',
    ),
    'dataset_profiles': (
        'id', 'dataset_id', 'source', 'source_path', 'source_mtime', 'rows',
        'columns', 'profile_json', 'generated_at',
    ),
    'quality_rules': (
        'id', 'rule_key', 'name', 'description', 'dimension', 'rule_type',
        'target', 'column_name', 'params_json', 'severity',
        'max_violation_percentage', 'enabled', 'builtin', 'created_at',
        'updated_at',
    ),
    'rule_evaluations': (
        'id', 'dataset_id', 'source', 'source_mtime', 'rules_signature', 'rows',
        'rules_total', 'rules_passed', 'rules_failed', 'rules_skipped',
        'overall_score', 'summary_json', 'results_json', 'created_at',
    ),
    'anomaly_runs': (
        'id', 'dataset_id', 'source', 'source_mtime', 'signature', 'method',
        'sensitivity', 'rows', 'columns', 'anomaly_count', 'summary_json',
        'results_json', 'created_at',
    ),
}

# Recovery timestamps must stay in the same shape SQLite's datetime('now')
# produces: UTC, space separator, second precision.
_RECOVER_INTERRUPTED_JOBS_SQL = """
    UPDATE jobs SET status = 'failed',
        error = COALESCE(error, 'Interrupted by application restart'),
        completed_at = COALESCE(
            completed_at,
            to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
        )
    WHERE status IN ('running', 'queued')
"""
_RECOVER_PROCESSING_DATASETS_SQL = """
    UPDATE datasets SET status = 'failed',
        updated_at = to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
    WHERE status = 'processing'
"""


class _PooledConnection:
    """Proxy that returns the underlying connection to the pool on close.

    ``psycopg_pool`` connections are returned with ``putconn``; calling
    ``connection.close()`` would destroy them. Callers of the public
    ``get_connection`` helper only know the close protocol, so the proxy makes
    the pool lifecycle correct without changing the façade.
    """

    def __init__(self, pool: Any, connection: Any):
        self._pool = pool
        self._connection = connection

    def __getattr__(self, name: str) -> Any:
        return getattr(self._connection, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in {'_pool', '_connection'}:
            object.__setattr__(self, name, value)
        else:
            setattr(self._connection, name, value)

    def close(self) -> None:
        connection = self._connection
        if connection is None:
            return
        self._connection = None
        try:
            if not getattr(connection, 'closed', True):
                try:
                    connection.rollback()
                except Exception:  # noqa: BLE001 - return the connection anyway  # nosec B110 - return the connection even if rollback fails
                    pass
            self._pool.putconn(connection)
        except Exception:  # noqa: BLE001 - never leak on a failed putconn
            try:
                self._pool.putconn(connection, close=True)
            except Exception:  # nosec B110 - closing a broken connection is best effort
                pass

    def __enter__(self) -> '_PooledConnection':
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        connection = self._connection
        try:
            if connection is not None and not getattr(connection, 'closed', True):
                if exc_type is None:
                    connection.commit()
                else:
                    connection.rollback()
        finally:
            self.close()
        return False


class PostgreSQLAdapter(DatabaseAdapter):
    """Bounded-pool PostgreSQL adapter with fail-closed schema verification."""

    dialect: Dialect = POSTGRES_DIALECT

    def __init__(self, url: str, *, auto_migrate: Optional[bool] = None):
        parse_database_url(url)
        self._url = url.strip()
        self._redacted = redacted_database_url(self._url)
        self._pool = None
        self._pool_lock = threading.Lock()

        try:
            from psycopg import conninfo
        except ImportError as exc:  # pragma: no cover - dependency is required
            raise DatabaseConfigurationError(
                'psycopg is required when DATABASE_URL is set'
            ) from exc

        try:
            parameters = conninfo.conninfo_to_dict(self._url)
        except Exception:  # noqa: BLE001 - normalize driver parsing errors
            raise DatabaseConfigurationError(
                'DATABASE_URL is not a valid PostgreSQL connection string'
            ) from None

        self._url_options = str(parameters.pop('options', '') or '')
        self._ssl_mode = (
            str(BaseConfig.DATABASE_SSL_MODE or '').strip()
            or database_url_ssl_mode(self._url)
        )
        if self._ssl_mode and not parameters.get('sslmode'):
            parameters['sslmode'] = self._ssl_mode

        # Keep the full DSN only in this private field; repr() and errors use the
        # redacted description.
        self._conninfo = conninfo.make_conninfo(**parameters)
        self._auto_migrate = (
            bool(BaseConfig.DATABASE_AUTO_MIGRATE)
            if auto_migrate is None
            else bool(auto_migrate)
        )
        self._transaction_pooler = is_transaction_pooler(self._url)
        self._disable_prepared = bool(
            BaseConfig.DATABASE_DISABLE_PREPARED_STATEMENTS
        ) or self._transaction_pooler

    def __repr__(self) -> str:
        return f'PostgreSQLAdapter({self._redacted})'

    # ------------------------------------------------------------------
    # Pool lifecycle
    # ------------------------------------------------------------------
    def _create_pool(self) -> Any:
        try:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
        except ImportError as exc:  # pragma: no cover - dependency is required
            raise DatabaseConfigurationError(
                'psycopg and psycopg_pool are required when DATABASE_URL is set'
            ) from exc

        min_size = int(BaseConfig.DATABASE_POOL_MIN)
        max_size = int(BaseConfig.DATABASE_POOL_MAX)
        if min_size < 0 or max_size < 1 or min_size > max_size:
            raise DatabaseConfigurationError(
                'DATABASE_POOL_MIN/DATABASE_POOL_MAX must define a bounded pool '
                'with 0 <= min <= max and max >= 1'
            )

        kwargs: Dict[str, Any] = {
            'row_factory': dict_row,
            'application_name': 'railguard',
            'connect_timeout': max(1, int(BaseConfig.DATABASE_CONNECT_TIMEOUT)),
        }
        options: List[str] = []
        if self._url_options:
            options.append(self._url_options)
        statement_timeout = int(BaseConfig.DATABASE_STATEMENT_TIMEOUT_MS or 0)
        idle_timeout = int(BaseConfig.DATABASE_IDLE_TRANSACTION_TIMEOUT_MS or 0)
        if statement_timeout > 0:
            options.append(f'-c statement_timeout={statement_timeout}')
        if idle_timeout > 0:
            options.append(f'-c idle_in_transaction_session_timeout={idle_timeout}')
        if options:
            kwargs['options'] = ' '.join(options)
        if self._disable_prepared:
            # Transaction poolers cannot keep per-session prepared statements.
            kwargs['prepare_threshold'] = None

        return ConnectionPool(
            conninfo=self._conninfo,
            min_size=min_size,
            max_size=max_size,
            timeout=max(1, int(BaseConfig.DATABASE_POOL_TIMEOUT)),
            max_lifetime=max(0, int(BaseConfig.DATABASE_MAX_LIFETIME)),
            max_idle=max(0, int(BaseConfig.DATABASE_MAX_IDLE)),
            open=False,
            kwargs=kwargs,
            name='railguard',
        )

    def _ensure_pool(self) -> Any:
        with self._pool_lock:
            if self._pool is None:
                self._pool = self._create_pool()
            if self._pool.closed:
                try:
                    self._pool.open(wait=True)
                except Exception:  # noqa: BLE001 - fail closed, never leak the DSN
                    raise DatabaseUnavailableError(
                        f'PostgreSQL is unreachable at {self._redacted}'
                    ) from None
        return self._pool

    def close(self) -> None:
        pool = self._pool
        self._pool = None
        if pool is not None:
            try:
                pool.close()
            except Exception:  # noqa: BLE001 - shutdown must not raise  # nosec B110 - shutdown must not raise
                pass

    def pool_stats(self) -> Dict[str, Any]:
        """Return bounded-pool diagnostics without a DSN or credentials."""
        pool = self._pool
        if pool is None:
            return {
                'opened': False,
                'min_size': int(BaseConfig.DATABASE_POOL_MIN),
                'max_size': int(BaseConfig.DATABASE_POOL_MAX),
                'size': 0,
                'available': 0,
                'waiting': 0,
            }
        stats = pool.get_stats() if hasattr(pool, 'get_stats') else {}
        return {
            'opened': not bool(getattr(pool, 'closed', True)),
            'min_size': int(BaseConfig.DATABASE_POOL_MIN),
            'max_size': int(BaseConfig.DATABASE_POOL_MAX),
            'size': stats.get('pool_size', getattr(pool, 'size', 0)),
            'available': stats.get('pool_available', 0),
            'waiting': stats.get('requests_waiting', 0),
        }

    # ------------------------------------------------------------------
    # Contract
    # ------------------------------------------------------------------
    @staticmethod
    def _reject_db_path(db_path: Optional[Path]) -> None:
        if db_path is not None:
            raise DatabaseConfigurationError(
                'db_path is SQLite-only; PostgreSQL uses DATABASE_URL'
            )

    def connect(self, db_path: Optional[Path] = None) -> Any:
        self._reject_db_path(db_path)
        pool = self._ensure_pool()
        try:
            connection = pool.getconn(timeout=max(1, int(BaseConfig.DATABASE_POOL_TIMEOUT)))
        except Exception:  # noqa: BLE001 - fail closed, never leak the DSN
            raise DatabaseUnavailableError(
                f'Could not acquire a PostgreSQL connection at {self._redacted}'
            ) from None
        return _PooledConnection(pool, connection)

    def initialise(self, db_path: Optional[Path] = None) -> None:
        """Verify (or explicitly apply) migrations and run startup recovery.

        The application profile must never apply DDL implicitly in production.
        ``DATABASE_AUTO_MIGRATE`` is an explicit non-production convenience and
        is rejected by production configuration validation.
        """
        self._reject_db_path(db_path)
        BaseConfig.ensure_dirs()
        profile = str(BaseConfig.ENV or '').strip().lower()
        if self._auto_migrate and profile in ('production', 'staging'):
            raise DatabaseConfigurationError(
                'DATABASE_AUTO_MIGRATE is not allowed in production/staging; '
                'apply migrations with scripts/migrate_database.py'
            )

        self._ensure_pool()
        try:
            with self._pool.connection() as connection:
                if self._auto_migrate:
                    apply_migrations(connection)
                else:
                    verify_migrations(connection)
                self._verify_schema_shape(connection)
                connection.execute(_RECOVER_INTERRUPTED_JOBS_SQL)
                connection.execute(_RECOVER_PROCESSING_DATASETS_SQL)
        except DatabaseError:
            raise
        except Exception:  # noqa: BLE001 - fail closed, never fall back
            raise DatabaseUnavailableError(
                f'PostgreSQL schema verification failed at {self._redacted}'
            ) from None

    def _verify_schema_shape(self, connection: Any) -> None:
        for table, expected in EXPECTED_COLUMNS.items():
            result = connection.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = %s
                """,
                (table,),
            )
            actual = {_row_value(row, 'column_name') for row in result.fetchall()}
            missing = sorted(set(expected) - actual)
            if missing:
                raise DatabaseMigrationError(
                    f'PostgreSQL table {table} is missing column(s): '
                    + ', '.join(missing)
                )

        # Parity guard: reports intentionally has no foreign key.
        result = connection.execute(
            """
            SELECT constraint_name
            FROM information_schema.table_constraints
            WHERE table_schema = current_schema()
              AND table_name = 'reports'
              AND constraint_type = 'FOREIGN KEY'
            """
        )
        if result.fetchall():
            raise DatabaseMigrationError(
                'reports must not declare a foreign key in Phase 2.2-I'
            )

    def query_all(self, sql: str, params: Iterable[Any] = (),
                  db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
        self._reject_db_path(db_path)
        statement = prepare_sql(sql, self.dialect, params)
        pool = self._ensure_pool()
        try:
            with pool.connection() as connection:
                result = connection.execute(statement, tuple(params))
                rows = result.fetchall()
        except DatabaseError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalize and redact
            self._unavailable(exc)
        return [dict(row) if isinstance(row, dict) else _row_dict(row) for row in rows]

    def query_one(self, sql: str, params: Iterable[Any] = (),
                  db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
        rows = self.query_all(sql, params, db_path)
        return rows[0] if rows else None

    def execute(self, sql: str, params: Iterable[Any] = (),
                db_path: Optional[Path] = None) -> int:
        """Execute a write and return an affected-row/identity integer.

        PostgreSQL has no ``lastrowid``. A single integer returned by
        ``RETURNING`` is surfaced as the generated identifier; otherwise the
        method returns the affected-row count (or zero for statements such as
        DDL that report ``-1``).
        """
        self._reject_db_path(db_path)
        statement = prepare_sql(sql, self.dialect, params)
        pool = self._ensure_pool()
        try:
            with pool.connection() as connection:
                result = connection.execute(statement, tuple(params))
                rowcount = result.rowcount
                rows = result.fetchall() if result.description is not None else None
        except DatabaseError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalize and redact
            self._unavailable(exc)
        return _execute_result(rowcount, rows)

    def table_columns(self, table: str) -> List[str]:
        """Schema inspection replacing SQLite's ``PRAGMA table_info``."""
        from backend.core.db.rows import identifier

        safe_table = identifier(table)
        rows = self.query_all(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = ?
            ORDER BY ordinal_position
            """,
            (safe_table,),
        )
        return [row['column_name'] for row in rows]

    def applied_migrations(self) -> List[str]:
        """Return the migration versions recorded in the database."""
        from backend.core.db.migrations import _applied_versions

        pool = self._ensure_pool()
        with pool.connection() as connection:
            return _applied_versions(connection)

    def _unavailable(self, exc: Exception) -> None:
        detail = ''
        diagnostics = getattr(exc, 'diag', None)
        if diagnostics is not None:
            detail = str(getattr(diagnostics, 'message_primary', '') or '')[:200]
        suffix = f' ({detail})' if detail else ''
        raise DatabaseUnavailableError(
            f'PostgreSQL operation failed at {self._redacted}{suffix}'
        ) from None


def _row_value(row: Any, key: str) -> Any:
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (IndexError, KeyError, TypeError):
        return row[0]


def _row_dict(row: Any) -> Dict[str, Any]:
    if hasattr(row, 'keys'):
        keys = row.keys()
        return {key: row[key] for key in keys}
    return dict(row)


def _execute_result(rowcount: int, rows: Optional[Sequence[Any]]) -> int:
    if rows:
        if len(rows) == 1:
            row = rows[0]
            values = list(row.values()) if isinstance(row, dict) else list(row)
            if len(values) == 1 and isinstance(values[0], int) and not isinstance(values[0], bool):
                return int(values[0])
        return int(rowcount) if rowcount and rowcount > 0 else len(rows)
    return int(rowcount) if rowcount and rowcount > 0 else 0


__all__ = [
    'EXPECTED_COLUMNS',
    'PostgreSQLAdapter',
]
