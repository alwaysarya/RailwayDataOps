"""Read-only source inventory for the SQLite -> PostgreSQL preflight.

The source file is never used for validation directly. A single consistent
snapshot is taken with SQLite's online backup API, the snapshot is opened
read-only (with ``query_only`` as a second guard) and every check reads only
that copy. The original file's SHA-256 is recorded before and after, so the
preflight can prove it did not mutate the source.
"""
from __future__ import annotations

import hashlib
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence

from backend.core.db.rows import identifier
from backend.core.db.sqlite_adapter import (
    SQLiteSnapshotError,
    introspect_schema,
    open_read_only,
    snapshot_database,
)


class SourceError(RuntimeError):
    """The source database could not be read safely."""


def sha256_file(path: Path) -> str:
    """Return the SHA-256 of a file without loading it all into memory."""
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


class SourceDatabase:
    """A consistent, read-only view of the source database."""

    def __init__(self, path: Path, workspace: Path):
        self.path = Path(path).expanduser()
        self.workspace = Path(workspace)
        self._stack = ExitStack()
        self.connection: Optional[Any] = None
        self.sha256_before = ''
        self.sha256_after = ''
        self.size_bytes = 0
        self.integrity_check = 'unknown'
        self.sqlite_version = ''
        self.foreign_key_violations = 0
        self.schema: Dict[str, Any] = {'tables': [], 'tables_detail': {}}
        self.row_counts: Dict[str, int] = {}

    def __enter__(self) -> 'SourceDatabase':
        if not self.path.exists():
            raise SourceError(f'source database does not exist: {self.path}')
        if not self.path.is_file():
            raise SourceError(
                f'source database path is not a file: {self.path}'
            )

        self.size_bytes = self.path.stat().st_size
        self.sha256_before = sha256_file(self.path)
        snapshot_path = self.workspace / 'source-snapshot.db'
        try:
            snapshot_database(self.path, snapshot_path)
        except SQLiteSnapshotError as exc:
            raise SourceError(
                f'cannot snapshot the source database: {exc}'
            ) from exc

        try:
            self.connection = self._stack.enter_context(
                open_read_only(snapshot_path)
            )
            self.integrity_check = str(
                self.connection.execute('PRAGMA integrity_check').fetchone()[0]
            )
            self.foreign_key_violations = len(
                self.connection.execute('PRAGMA foreign_key_check').fetchall()
            )
            self.sqlite_version = str(
                self.connection.execute('SELECT sqlite_version()').fetchone()[0]
            )
            self.schema = introspect_schema(self.connection)
            for table in self.schema['tables']:
                safe_table = identifier(table)
                self.row_counts[table] = int(
                    self.connection.execute(
                        f'SELECT COUNT(*) FROM "{safe_table}"'  # nosec B608 - identifier allow-listed above
                    ).fetchone()[0]
                )
        except Exception as exc:  # noqa: BLE001 - normalize driver failures
            self._stack.close()
            if isinstance(exc, SourceError):
                raise
            raise SourceError(
                f'cannot inspect the source snapshot ({type(exc).__name__})'
            ) from exc
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        try:
            self._stack.close()
        finally:
            try:
                self.sha256_after = sha256_file(self.path)
            except OSError:
                self.sha256_after = ''
        return False

    @property
    def unchanged(self) -> bool:
        return bool(self.sha256_before) and (
            self.sha256_before == self.sha256_after
        )

    def columns(self, table: str) -> Dict[str, Dict[str, Any]]:
        detail = self.schema['tables_detail'].get(table) or {}
        return {column['name']: column for column in detail.get('columns', [])}

    def query(
        self, sql: str, params: Sequence[Any] = ()
    ) -> List[Dict[str, Any]]:
        if self.connection is None:
            raise RuntimeError('Migration source connection is closed.')
        return [
            dict(row)
            for row in self.connection.execute(sql, tuple(params)).fetchall()
        ]

    def rows(self, table: str) -> Iterator[Dict[str, Any]]:
        """Yield every row in deterministic primary-key order."""
        if table not in self.schema['tables_detail']:
            return
        if self.connection is None:
            raise RuntimeError('Migration source connection is closed.')
        safe_table = identifier(table)
        if 'id' in self.columns(table):
            cursor = self.connection.execute(
                f'SELECT * FROM "{safe_table}" ORDER BY "id"'  # nosec B608 - identifier allow-listed above
            )
        else:
            cursor = self.connection.execute(f'SELECT * FROM "{safe_table}"')  # nosec B608 - identifier allow-listed above
        while True:
            batch = cursor.fetchmany(500)
            if not batch:
                break
            for row in batch:
                yield dict(row)


__all__ = ['SourceDatabase', 'SourceError', 'sha256_file']
