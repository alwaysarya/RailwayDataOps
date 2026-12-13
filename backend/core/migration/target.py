"""Read-only PostgreSQL target checks for the migration preflight.

The target connection is forced into a read-only session at the server:
``default_transaction_read_only=on`` is set in the connection options and the
session value is verified before any catalog query runs. The module never
issues DDL or DML, never creates a database or schema and never prints a DSN.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from backend.core.db.errors import DatabaseConfigurationError
from backend.core.db.migrations import migration_status
from backend.core.db.rows import identifier
from backend.core.db.schema import TABLES
from backend.core.db.sqlite_adapter import expected_schema
from backend.core.db.urls import (
    database_url_options,
    parse_database_url,
    redacted_database_url,
)
from backend.core.migration.findings import (
    ERROR,
    REPAIRABLE,
    WARNING,
    Finding,
)

TARGET_SCHEMA_EXCLUSIONS = {'schema_migrations'}

_PK_RE = re.compile(r'PRIMARY KEY\s*\(([^)]+)\)', re.IGNORECASE)
_UNIQUE_RE = re.compile(r'UNIQUE\s*\(([^)]+)\)', re.IGNORECASE)
_FK_RE = re.compile(
    r'FOREIGN KEY\s*\(([^)]+)\)\s*REFERENCES\s+([^\s(]+)\s*\(([^)]+)\)',
    re.IGNORECASE,
)

_EXPECTED_FOREIGN_KEYS: Tuple[Tuple[str, str, str, str], ...] = (
    ('jobs', 'dataset_id', 'datasets', 'id'),
    ('dataset_profiles', 'dataset_id', 'datasets', 'id'),
    ('rule_evaluations', 'dataset_id', 'datasets', 'id'),
    ('anomaly_runs', 'dataset_id', 'datasets', 'id'),
)

_EXPECTED_UNIQUE: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ('dataset_profiles', ('dataset_id', 'source')),
    ('quality_rules', ('rule_key',)),
)


def expected_postgres_types() -> Dict[str, Dict[str, str]]:
    """Map the current SQLite contract to the Phase 2.2-I PostgreSQL types."""
    schema = expected_schema()
    result: Dict[str, Dict[str, str]] = {}
    for table, detail in schema['tables_detail'].items():
        columns: Dict[str, str] = {}
        for column in detail['columns']:
            name = column['name']
            declared = str(column.get('type') or '').strip().upper()
            if table == 'quality_rules' and name in ('enabled', 'builtin'):
                postgres_type = 'smallint'
            elif declared == 'TEXT':
                postgres_type = 'text'
            elif declared == 'INTEGER':
                postgres_type = 'bigint'
            elif declared == 'REAL':
                postgres_type = 'double precision'
            else:
                postgres_type = ''
            columns[name] = postgres_type
        result[table] = columns
    return result


def expected_not_null() -> Dict[str, Set[str]]:
    schema = expected_schema()
    return {
        table: {
            column['name']
            for column in detail['columns']
            if int(column.get('notnull') or 0)
        }
        for table, detail in schema['tables_detail'].items()
    }


def expected_index_names() -> Set[str]:
    schema = expected_schema()
    return {
        str(index['name'])
        for detail in schema['tables_detail'].values()
        for index in detail['indexes']
        if str(index.get('origin') or '') == 'c'
    }


def empty_target_report() -> Dict[str, Any]:
    return {
        'configured': False,
        'reachable': False,
        'read_only': None,
        'redacted_url': '',
        'database': None,
        'schema': None,
        'server_version': None,
        'migration': None,
        'row_counts': {},
        'tables': [],
        'missing_tables': [],
        'missing_indexes': [],
    }


def _fetch_all(connection: Any, sql: str,
               params: Optional[Sequence[Any]] = None) -> List[Dict[str, Any]]:
    result = connection.execute(sql, params)
    rows = result.fetchall()
    return [row if isinstance(row, dict) else dict(row) for row in rows]


def _value(row: Dict[str, Any], key: str, fallback: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, fallback)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return fallback


def _relname(value: Any) -> str:
    text = str(value or '').strip()
    return text.split('.')[-1].strip('"')


def _columns_from_definition(value: Any) -> Tuple[str, ...]:
    return tuple(
        part.strip().strip('"')
        for part in str(value or '').split(',')
        if part.strip()
    )


def _parse_constraints(rows: Sequence[Dict[str, Any]]) -> Tuple[
    Dict[str, Tuple[str, ...]],
    Set[Tuple[str, Tuple[str, ...]]],
    Set[Tuple[str, Tuple[str, ...], str, Tuple[str, ...]]],
]:
    primary_keys: Dict[str, Tuple[str, ...]] = {}
    unique_keys: Set[Tuple[str, Tuple[str, ...]]] = set()
    foreign_keys: Set[
        Tuple[str, Tuple[str, ...], str, Tuple[str, ...]]
    ] = set()
    for row in rows:
        table = _relname(_value(row, 'table_name'))
        kind = str(_value(row, 'constraint_type') or '').lower()
        definition = str(_value(row, 'definition') or '')
        if kind == 'p':
            match = _PK_RE.search(definition)
            if match:
                primary_keys[table] = _columns_from_definition(match.group(1))
        elif kind == 'u':
            match = _UNIQUE_RE.search(definition)
            if match:
                unique_keys.add(
                    (table, _columns_from_definition(match.group(1)))
                )
        elif kind == 'f':
            match = _FK_RE.search(definition)
            if match:
                foreign_keys.add((
                    table,
                    _columns_from_definition(match.group(1)),
                    _relname(match.group(2)),
                    _columns_from_definition(match.group(3)),
                ))
    return primary_keys, unique_keys, foreign_keys


def _default_connect(url: str) -> Any:
    from psycopg import connect
    from psycopg.rows import dict_row

    options = ' '.join(
        part
        for part in (
            database_url_options(url),
            '-c default_transaction_read_only=on',
        )
        if part
    )
    return connect(
        url,
        connect_timeout=15,
        application_name='railguard-preflight',
        row_factory=dict_row,
        autocommit=True,
        options=options,
    )


def _verify_read_only(connection: Any, findings: List[Finding]) -> bool:
    try:
        rows = _fetch_all(connection, 'SHOW transaction_read_only')
    except Exception as exc:  # noqa: BLE001 - normalize driver failures
        findings.append(Finding(
            'TGT-READ-ONLY-UNVERIFIED',
            ERROR,
            f'could not verify the target read-only session '
            f'({type(exc).__name__})',
            action='refusing to inspect a target whose session mode is unknown',
        ))
        return False
    value = ''
    if rows:
        value = str(_value(rows[0], 'transaction_read_only', '')).strip().lower()
    if value != 'on':
        findings.append(Finding(
            'TGT-READ-ONLY-NOT-ENFORCED',
            ERROR,
            'the target session is not read-only '
            f'(transaction_read_only={value or "unknown"!r})',
            action='refusing to inspect a writable target',
        ))
        return False
    return True


def _check_migrations(connection: Any, report: Dict[str, Any],
                      findings: List[Finding]) -> None:
    status = migration_status(connection)
    report['migration'] = status
    if status['unknown']:
        findings.append(Finding(
            'TGT-MIGRATION-UNKNOWN',
            ERROR,
            'the target has unknown migration version(s): '
            + ', '.join(status['unknown']),
            action='stop and reconcile the target schema before importing',
        ))
    elif not status['applied']:
        findings.append(Finding(
            'TGT-MIGRATION-MISSING',
            ERROR,
            'the target has no applied schema migration',
            action='apply the PostgreSQL schema with scripts/migrate_database.py',
        ))
    elif status['pending']:
        findings.append(Finding(
            'TGT-MIGRATION-PENDING',
            ERROR,
            'the target is behind; pending migration(s): '
            + ', '.join(status['pending']),
            action='apply the pending migrations before importing',
        ))


def _check_structure(
    tables: Set[str],
    columns: Dict[str, Dict[str, Dict[str, Any]]],
    constraint_rows: Sequence[Dict[str, Any]],
    index_names: Set[str],
    report: Dict[str, Any],
    findings: List[Finding],
) -> None:
    expected_tables = set(TABLES)
    actual_tables = tables - TARGET_SCHEMA_EXCLUSIONS
    missing_tables = expected_tables - actual_tables
    report['tables'] = sorted(actual_tables)
    report['missing_tables'] = sorted(missing_tables)
    for table in sorted(missing_tables):
        findings.append(Finding(
            'TGT-TABLE-MISSING',
            ERROR,
            f'target table {table!r} is missing',
            table=table,
            action='apply the PostgreSQL schema before importing',
        ))
    for table in sorted(actual_tables - expected_tables):
        findings.append(Finding(
            'TGT-TABLE-EXTRA',
            WARNING,
            f'target table {table!r} is not part of the migration contract',
            table=table,
            action='confirm the extra table is intentional',
        ))

    expected_types = expected_postgres_types()
    expected_required = expected_not_null()
    for table in sorted(expected_tables & actual_tables):
        actual_columns = columns.get(table, {})
        expected_names = set(expected_types.get(table, {}))
        actual_names = set(actual_columns)
        for column in sorted(expected_names - actual_names):
            findings.append(Finding(
                'TGT-COLUMN-MISSING',
                ERROR,
                f'target column {table}.{column} is missing',
                table=table,
                column=column,
                action='apply the PostgreSQL schema before importing',
            ))
        for column in sorted(actual_names - expected_names):
            findings.append(Finding(
                'TGT-COLUMN-EXTRA',
                WARNING,
                f'target column {table}.{column} is not in the migration contract',
                table=table,
                column=column,
                action='confirm the extra column is intentional',
            ))
        for column in sorted(expected_names & actual_names):
            expected_type = expected_types[table][column]
            actual_type = str(
                _value(actual_columns[column], 'data_type', '')
            ).strip().lower()
            if expected_type and actual_type != expected_type:
                findings.append(Finding(
                    'TGT-COLUMN-TYPE',
                    ERROR,
                    f'target column {table}.{column} is {actual_type or "unknown"}; '
                    f'expected {expected_type}',
                    table=table,
                    column=column,
                    action='align the target schema with the versioned migration',
                ))
            if column in expected_required.get(table, set()):
                nullable = str(
                    _value(actual_columns[column], 'is_nullable', '')
                ).strip().upper()
                if nullable != 'NO':
                    findings.append(Finding(
                        'TGT-NULLABILITY',
                        ERROR,
                        f'target column {table}.{column} is nullable; the contract '
                        'requires NOT NULL',
                        table=table,
                        column=column,
                        action='align the target schema with the versioned migration',
                    ))

    primary_keys, unique_keys, foreign_keys = _parse_constraints(
        constraint_rows
    )
    for table in sorted(expected_tables & actual_tables):
        if primary_keys.get(table) != ('id',):
            findings.append(Finding(
                'TGT-PRIMARY-KEY',
                ERROR,
                f'target table {table} primary key is '
                f'{primary_keys.get(table) or "(none)"}; expected ("id",)',
                table=table,
                action='apply the PostgreSQL schema before importing',
            ))
    for table, columns_tuple in _EXPECTED_UNIQUE:
        if table not in actual_tables:
            continue
        if (table, columns_tuple) not in unique_keys:
            findings.append(Finding(
                'TGT-UNIQUE-MISSING',
                ERROR,
                f'target table {table} is missing UNIQUE'
                f'({", ".join(columns_tuple)})',
                table=table,
                action='apply the PostgreSQL schema before importing',
            ))
    expected_foreign_keys = {
        (table, (source_column,), target_table, (target_column,))
        for table, source_column, target_table, target_column
        in _EXPECTED_FOREIGN_KEYS
    }
    for table, source_columns, target_table, target_columns in sorted(
        expected_foreign_keys - foreign_keys
    ):
        findings.append(Finding(
            'TGT-FOREIGN-KEY-MISSING',
            ERROR,
            f'target table {table} is missing FOREIGN KEY '
            f'({", ".join(source_columns)}) -> '
            f'{target_table}({", ".join(target_columns)})',
            table=table,
            action='apply the PostgreSQL schema before importing',
        ))
    for table, source_columns, target_table, target_columns in sorted(
        foreign_keys - expected_foreign_keys
    ):
        severity = ERROR if table == 'reports' else WARNING
        code = (
            'TGT-REPORTS-FOREIGN-KEY'
            if table == 'reports'
            else 'TGT-FOREIGN-KEY-EXTRA'
        )
        findings.append(Finding(
            code,
            severity,
            f'target table {table} declares FOREIGN KEY '
            f'({", ".join(source_columns)}) -> '
            f'{target_table}({", ".join(target_columns)})',
            table=table,
            action='the contract intentionally has no foreign key on reports',
        ))

    expected_indexes = expected_index_names()
    missing_indexes = expected_indexes - index_names
    report['missing_indexes'] = sorted(missing_indexes)
    for name in sorted(missing_indexes):
        findings.append(Finding(
            'TGT-INDEX-MISSING',
            ERROR,
            f'target index {name!r} is missing',
            action='apply the PostgreSQL schema before importing',
        ))


def _check_counts(connection: Any, tables: Set[str],
                  report: Dict[str, Any], findings: List[Finding]) -> None:
    counts: Dict[str, int] = {}
    for table in TABLES:
        if table not in tables:
            continue
        safe_table = identifier(table)
        rows = _fetch_all(
            connection, f'SELECT COUNT(*) AS count FROM "{safe_table}"'  # nosec B608 - identifier allow-listed above
        )
        counts[table] = int(_value(rows[0], 'count', 0)) if rows else 0
    report['row_counts'] = counts
    non_empty = {table: count for table, count in counts.items() if count}
    if non_empty:
        listed = ', '.join(
            f'{table}={count}' for table, count in sorted(non_empty.items())
        )
        findings.append(Finding(
            'TGT-NOT-EMPTY',
            REPAIRABLE,
            f'the target already contains rows: {listed}',
            action='use a clean target database, or confirm the M2 idempotent '
                   'rerun strategy before importing',
        ))


def check_target(
    url: str,
    connect: Optional[Callable[[str], Any]] = None,
) -> Tuple[Dict[str, Any], List[Finding]]:
    """Inspect a PostgreSQL target without writing to it.

    ``connect`` is injectable so tests can prove the read-only statement
    contract without a server. Production always uses :func:`_default_connect`.
    """
    url = (url or '').strip()
    if not url:
        return empty_target_report(), [Finding(
            'TGT-NOT-CONFIGURED',
            WARNING,
            'no PostgreSQL target URL was provided; target readiness was not checked',
            action='pass --database-url or set DATABASE_URL to validate the target',
        )]

    report = empty_target_report()
    report['configured'] = True
    findings: List[Finding] = []
    try:
        parse_database_url(url)
    except DatabaseConfigurationError as exc:
        findings.append(Finding(
            'TGT-INVALID-URL',
            ERROR,
            str(exc),
            action='provide a valid PostgreSQL DSN',
        ))
        return report, findings
    report['redacted_url'] = redacted_database_url(url)

    if connect is None:
        try:
            import psycopg  # noqa: F401 - presence check only
        except ImportError:
            findings.append(Finding(
                'TGT-DRIVER-MISSING',
                ERROR,
                'psycopg is required to inspect the PostgreSQL target',
                action='install the dependencies from requirements.txt',
            ))
            return report, findings

    connection = None
    try:
        connection = (connect or _default_connect)(url)
        try:
            connection.read_only = True
        except Exception:  # noqa: BLE001 - the server option is the real guard  # nosec B110 - the server option is the real guard
            pass
        if not _verify_read_only(connection, findings):
            return report, findings
        report['read_only'] = True

        identity = _fetch_all(
            connection,
            'SELECT current_database() AS database, '
            'current_schema() AS schema, version() AS version',
        )
        if identity:
            report['database'] = _value(identity[0], 'database')
            report['schema'] = _value(identity[0], 'schema')
            report['server_version'] = _value(identity[0], 'version')

        _check_migrations(connection, report, findings)

        table_rows = _fetch_all(
            connection,
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = current_schema()
              AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """,
        )
        tables = {
            str(_value(row, 'table_name'))
            for row in table_rows
            if _value(row, 'table_name')
        }
        column_rows = _fetch_all(
            connection,
            """
            SELECT table_name, column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_schema = current_schema()
            ORDER BY table_name, ordinal_position
            """,
        )
        columns: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for row in column_rows:
            table = str(_value(row, 'table_name'))
            column = str(_value(row, 'column_name'))
            columns.setdefault(table, {})[column] = row
        constraint_rows = _fetch_all(
            connection,
            """
            SELECT c.conrelid::regclass::text AS table_name,
                   c.conname AS constraint_name,
                   c.contype AS constraint_type,
                   pg_get_constraintdef(c.oid) AS definition
            FROM pg_constraint AS c
            JOIN pg_namespace AS n ON n.oid = c.connamespace
            WHERE n.nspname = current_schema()
            ORDER BY c.conrelid::regclass::text, c.conname
            """,
        )
        index_rows = _fetch_all(
            connection,
            """
            SELECT schemaname, tablename, indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = current_schema()
            ORDER BY tablename, indexname
            """,
        )
        index_names = {
            str(_value(row, 'indexname'))
            for row in index_rows
            if _value(row, 'indexname')
        }
        _check_structure(
            tables, columns, constraint_rows, index_names, report, findings
        )
        _check_counts(connection, tables, report, findings)
        report['reachable'] = True
    except Exception as exc:  # noqa: BLE001 - never leak a DSN or traceback
        findings.append(Finding(
            'TGT-UNREACHABLE',
            ERROR,
            f'could not inspect the PostgreSQL target ({type(exc).__name__})',
            action='verify the DSN, network access and server availability',
        ))
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:  # noqa: BLE001 - shutdown must not mask a finding  # nosec B110 - shutdown must not mask a finding
                pass
    return report, findings


__all__ = [
    'check_target',
    'empty_target_report',
    'expected_index_names',
    'expected_not_null',
    'expected_postgres_types',
]
