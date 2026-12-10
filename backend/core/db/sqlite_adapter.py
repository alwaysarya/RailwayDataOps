"""SQLite implementation of the database adapter contract.

All ``sqlite3`` usage lives here. The adapter is stateless: every operation
opens a fresh connection, exactly like the pre-seam helpers, so the background
processing thread and request handlers never share a connection. Writes are
serialised with a process-local re-entrant lock.
"""
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from backend.core.config import BaseConfig
from backend.core.db.base import DatabaseAdapter
from backend.core.db.dialect import SQLITE_DIALECT, Dialect
from backend.core.db.rows import normalise_row
from backend.core.db.schema import (
    ADD_EXECUTION_MODE_SQL,
    BACKFILL_EXECUTION_MODE_SQL,
    EXECUTION_MODE_COLUMN,
    JOBS_TABLE_INFO_SQL,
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
                f'SELECT COUNT(*) FROM "{name}"'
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
    'snapshot_database',
    'verify_database_file',
]
