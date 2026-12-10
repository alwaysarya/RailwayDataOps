"""Database backup providers.

Only SQLite is implemented. A configured PostgreSQL DSN deliberately fails
closed instead of archiving a stale SQLite file: a PostgreSQL provider needs a
logical export (``pg_dump`` or an equivalent managed mechanism), and claiming
that support without implementing and testing it would be dishonest.

All direct database-module usage lives in the SQLite adapter; this module only
composes it into a provider interface.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from backend.core.backup.errors import (
    DatabaseVerificationError,
    ProviderUnavailableError,
)
from backend.core.db.sqlite_adapter import (
    SQLiteSnapshotError,
    snapshot_database,
    verify_database_file,
)

POSTGRES_MESSAGE = (
    'PostgreSQL backup is not implemented. The SQLite metadata store is backed '
    'up through the SQLite online backup API. A PostgreSQL provider must use a '
    'logical export (pg_dump or an equivalent supported/managed mechanism), be '
    'verified with a restore drill, and be tested before it can be enabled.'
)


class BackupProvider:
    """Interface every database backup provider must implement."""

    backend = 'unknown'
    mechanism = 'unknown'

    def snapshot_database(self, destination: Path) -> Dict[str, Any]:
        """Write a consistent snapshot of the database to ``destination``."""
        raise NotImplementedError

    def verify_database(self, path: Path) -> Dict[str, Any]:
        """Verify a database file and return a JSON-serialisable report."""
        raise NotImplementedError


class SqliteBackupProvider(BackupProvider):
    """Consistent SQLite snapshots through the adapter's online backup helper."""

    backend = 'sqlite'
    mechanism = 'sqlite-backup-api'

    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)

    def snapshot_database(self, destination: Path) -> Dict[str, Any]:
        try:
            size = snapshot_database(self.database_path, Path(destination))
        except SQLiteSnapshotError as exc:
            raise DatabaseVerificationError(str(exc)) from exc
        verification = self.verify_database(Path(destination))
        verification['size'] = size
        return verification

    def verify_database(self, path: Path) -> Dict[str, Any]:
        try:
            return verify_database_file(Path(path))
        except SQLiteSnapshotError as exc:
            raise DatabaseVerificationError(str(exc)) from exc


class PostgresBackupProvider(BackupProvider):
    """Explicitly unimplemented PostgreSQL provider.

    Constructing it raises. This is intentional: the application must not
    pretend that archiving the SQLite file is a PostgreSQL backup.
    """

    backend = 'postgresql'
    mechanism = 'pg_dump (not implemented)'

    def __init__(self, *args: Any, **kwargs: Any):
        raise ProviderUnavailableError(POSTGRES_MESSAGE)


def resolve_provider(
    database_url: str = '',
    database_path: Optional[Path] = None,
) -> BackupProvider:
    """Return the provider for the configured backend, or fail closed."""
    if (database_url or '').strip():
        raise ProviderUnavailableError(POSTGRES_MESSAGE)
    if database_path is None:
        from backend.core.config import BaseConfig

        database_path = BaseConfig.DATABASE_PATH
    return SqliteBackupProvider(Path(database_path))


__all__ = [
    'BackupProvider',
    'POSTGRES_MESSAGE',
    'PostgresBackupProvider',
    'SqliteBackupProvider',
    'resolve_provider',
]
