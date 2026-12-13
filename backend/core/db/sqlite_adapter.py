"""SQLite implementation of the database adapter contract.

All ``sqlite3`` usage lives here. The adapter is stateless: every operation
opens a fresh connection, exactly like the pre-seam helpers, so the background
processing thread and request handlers never share a connection. Writes are
serialised with a process-local re-entrant lock.
"""
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional

from backend.core.config import BaseConfig
from backend.core.db.base import DatabaseAdapter
from backend.core.db.dialect import SQLITE_DIALECT, Dialect
from backend.core.db.rows import identifier, normalise_row
from backend.core.db.schema import (
    ADD_EXECUTION_MODE_SQL,
    ADD_OWNER_ID_SQL,
    BACKFILL_EXECUTION_MODE_SQL,
    DATASETS_TABLE_INFO_SQL,
    EXECUTION_MODE_COLUMN,
    JOBS_TABLE_INFO_SQL,
    OWNER_ID_COLUMN,
    OWNER_ID_INDEX_SQL,
    RECOVER_INTERRUPTED_JOBS_SQL,
    RECOVER_PROCESSING_DATASETS_SQL,
    SCHEMA,
    TABLES,
)

# Re-entrant so ``initialise`` can hold the lock across its whole sequence
# without deadlocking if a helper ever needs it again.
_WRITE_LOCK = threading.RLock()


class SQLiteAdapter(DatabaseAdapter):
    """SQLite adapter that reproduces the original helper behaviour exactly."""

    dialect: Dialect = SQLITE_DIALECT

    def connect(self, db_path: Optional[Path] = None) -> sqlite3.Connection:
        """Return a new SQLite connection with row dict-like access."""
        path = Path(db_path or BaseConfig.DATABASE_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA foreign_keys=ON')
        return conn

    @staticmethod
    def _execute_on(conn: sqlite3.Connection, sql: str,
                    params: Iterable[Any] = ()) -> sqlite3.Cursor:
        """Execute on an existing connection without opening or committing one."""
        return conn.execute(sql, tuple(params))

    def initialise(self, db_path: Optional[Path] = None) -> None:
        """Create the schema and recover any jobs interrupted by a restart."""
        BaseConfig.ensure_dirs()
        with _WRITE_LOCK:
            conn = self.connect(db_path)
            try:
                conn.executescript(SCHEMA)
                columns = {
                    row['name'] for row in conn.execute(JOBS_TABLE_INFO_SQL).fetchall()
                }
                if EXECUTION_MODE_COLUMN not in columns:
                    self._execute_on(conn, ADD_EXECUTION_MODE_SQL)
                    self._execute_on(conn, BACKFILL_EXECUTION_MODE_SQL)
                dataset_columns = {
                    row['name'] for row in conn.execute(DATASETS_TABLE_INFO_SQL).fetchall()
                }
                if OWNER_ID_COLUMN not in dataset_columns:
                    self._execute_on(conn, ADD_OWNER_ID_SQL)
                self._execute_on(conn, OWNER_ID_INDEX_SQL)
                self._execute_on(
                    conn,
                    RECOVER_INTERRUPTED_JOBS_SQL.format(now=self.dialect.now_expression),
                )
                self._execute_on(
                    conn,
                    RECOVER_PROCESSING_DATASETS_SQL.format(now=self.dialect.now_expression),
                )
                conn.commit()
            finally:
                conn.close()

    def query_all(self, sql: str, params: Iterable[Any] = (),
                  db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
        conn = self.connect(db_path)
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [normalise_row(row) for row in rows]
        finally:
            conn.close()

    def query_one(self, sql: str, params: Iterable[Any] = (),
                  db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
        rows = self.query_all(sql, params, db_path)
        return rows[0] if rows else None

    def execute(self, sql: str, params: Iterable[Any] = (),
                db_path: Optional[Path] = None) -> int:
        """Execute a write statement and return lastrowid / affected count."""
        with _WRITE_LOCK:
            conn = self.connect(db_path)
            try:
                cur = conn.execute(sql, tuple(params))
                conn.commit()
                return cur.rowcount if cur.rowcount and cur.rowcount > 0 else cur.lastrowid or 0
            finally:
                conn.close()


class SQLiteSnapshotError(RuntimeError):
    """A SQLite file could not be opened, copied or verified."""


def _require_file(path: Path) -> Path:
    path = Path(path)
    if not path.exists():
        raise SQLiteSnapshotError(f'database does not exist: {path}')
    if not path.is_file():
        raise SQLiteSnapshotError(f'database path is not a file: {path}')
    return path


def snapshot_database(source_path: Path, destination: Path) -> int:
    """Copy ``source_path`` to ``destination`` with the online backup API.

    The copy is transactionally consistent even while the source is in WAL
    mode and other connections are writing, so no WAL/SHM sidecar is needed
    next to the snapshot. Returns the size of the snapshot in bytes.
    """
    source_path = _require_file(source_path)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.resolve() == source_path.resolve():
        raise SQLiteSnapshotError('refusing to back a database onto itself')
    if destination.exists():
        destination.unlink()

    try:
        source = sqlite3.connect(
            f'{source_path.resolve().as_uri()}?mode=ro', uri=True, timeout=30.0
        )
    except sqlite3.Error as exc:
        raise SQLiteSnapshotError(
            f'cannot open source database read-only: {exc}'
        ) from exc
    try:
        target = sqlite3.connect(str(destination), timeout=30.0)
        try:
            source.backup(target, pages=256, sleep=0.05)
            target.commit()
        finally:
            target.close()
    except sqlite3.Error as exc:
        raise SQLiteSnapshotError(f'SQLite online backup failed: {exc}') from exc
    finally:
        source.close()
    return destination.stat().st_size


def verify_database_file(path: Path) -> Dict[str, Any]:
    """Read-only integrity, foreign-key and schema check of a database file."""
    path = _require_file(path)
    try:
        connection = sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)
    except sqlite3.Error as exc:
        raise SQLiteSnapshotError(
            f'cannot open database read-only: {exc}'
        ) from exc
    try:
        row = connection.execute('PRAGMA integrity_check').fetchone()
        integrity = row[0] if row else 'unknown'
        if integrity != 'ok':
            raise SQLiteSnapshotError(f'integrity_check failed: {integrity}')

        violations = connection.execute('PRAGMA foreign_key_check').fetchall()
        if violations:
            raise SQLiteSnapshotError(
                f'foreign_key_check returned {len(violations)} violation(s)'
            )

        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        missing = [name for name in TABLES if name not in tables]
        if missing:
            raise SQLiteSnapshotError(
                'database is missing required tables: ' + ', '.join(missing)
            )

        row_counts = {
            name: connection.execute(
                f'SELECT COUNT(*) FROM "{name}"'  # nosec B608 - table name comes from the fixed TABLES tuple
            ).fetchone()[0]
            for name in TABLES
        }
        version = connection.execute('SELECT sqlite_version()').fetchone()[0]
    except sqlite3.Error as exc:
        raise SQLiteSnapshotError(f'database verification failed: {exc}') from exc
    finally:
        connection.close()

    return {
        'integrity_check': integrity,
        'foreign_key_violations': 0,
        'tables': tables,
        'missing_tables': [],
        'row_counts': row_counts,
        'sqlite_version': version,
    }


__all__ = [
    'SQLiteAdapter',
    'SQLiteSnapshotError',
    'expected_schema',
    'introspect_schema',
    'open_read_only',
    'snapshot_database',
    'verify_database_file',
]


@contextmanager
def open_read_only(path: Path) -> Iterator[sqlite3.Connection]:
    """Open an existing database read-only for inspection.

    ``query_only`` is set as a second guard: even if the URI mode were
    misconfigured, the connection rejects writes. Callers treat the connection
    as strictly read-only and close it through this context manager.
    """
    path = _require_file(path)
    try:
        connection = sqlite3.connect(
            f'{path.resolve().as_uri()}?mode=ro', uri=True, timeout=30.0
        )
    except sqlite3.Error as exc:
        raise SQLiteSnapshotError(
            f'cannot open database read-only: {exc}'
        ) from exc
    connection.row_factory = sqlite3.Row
    try:
        connection.execute('PRAGMA query_only=ON')
        yield connection
    finally:
        connection.close()


def _pragma_rows(
    connection: sqlite3.Connection, pragma: str, name: str
) -> List[Dict[str, Any]]:
    """Return one ``PRAGMA`` result as plain dictionaries."""
    safe_name = identifier(name)
    return [
        dict(row)
        for row in connection.execute(f'PRAGMA {pragma}("{safe_name}")')
    ]


def introspect_schema(connection: sqlite3.Connection) -> Dict[str, Any]:
    """Return tables, columns, constraints and indexes for a database.

    The shape is intentionally JSON-friendly so the migration preflight can
    compare a source snapshot with the schema this build creates without
    duplicating the DDL.
    """
    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]
    detail: Dict[str, Any] = {}
    for table in tables:
        indexes: List[Dict[str, Any]] = []
        for index in _pragma_rows(connection, 'index_list', table):
            index_columns = _pragma_rows(connection, 'index_info', index['name'])
            indexes.append({
                'name': index['name'],
                'unique': int(index.get('unique', 0)),
                'origin': str(index.get('origin', '')),
                'partial': int(index.get('partial', 0)),
                'columns': [item['name'] for item in index_columns],
            })
        foreign_keys = [
            {
                'from': item['from'],
                'to': item['to'],
                'table': item['table'],
                'on_delete': item.get('on_delete'),
                'on_update': item.get('on_update'),
            }
            for item in _pragma_rows(connection, 'foreign_key_list', table)
        ]
        sql_row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name = ?",
            (table,),
        ).fetchone()
        detail[table] = {
            'columns': _pragma_rows(connection, 'table_info', table),
            'indexes': indexes,
            'foreign_keys': foreign_keys,
            'sql': sql_row[0] if sql_row else None,
        }
    return {'tables': tables, 'tables_detail': detail}


def expected_schema() -> Dict[str, Any]:
    """Return the schema this build creates, introspected in an empty database.

    The database is in-memory only; no file or configured database is touched.
    """
    connection = sqlite3.connect(':memory:')
    try:
        connection.row_factory = sqlite3.Row
        connection.executescript(SCHEMA)
        # Ownership is added by the legacy upgrade path in ``initialise``; add
        # its index here too so the expected schema matches a real database.
        connection.execute(OWNER_ID_INDEX_SQL)
        return introspect_schema(connection)
    finally:
        connection.close()
