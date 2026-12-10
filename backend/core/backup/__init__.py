"""Production backup and restore for RailGuard runtime data.

The package exposes a small, testable surface:

``create_backup`` / ``verify_archive``
    Build a timestamped, manifest-verified ZIP of the SQLite metadata database
    and the runtime data directories, and verify an existing archive.
``restore_backup``
    Verify an archive fully, then restore it with path-traversal protection,
    conflict detection and rollback on failure.
``resolve_provider``
    Select the database backup provider. SQLite is implemented through the
    SQLite online backup API; PostgreSQL fails closed because a logical export
    provider is not implemented yet.
"""
from backend.core.backup.archive import BackupResult, create_backup, verify_archive
from backend.core.backup.errors import (
    ArchiveIntegrityError,
    BackupConfigurationError,
    BackupError,
    BackupFailedError,
    DatabaseVerificationError,
    LegacyArchiveError,
    ProviderUnavailableError,
    RestoreConflictError,
    RestoreError,
    UnsafeArchiveError,
)
from backend.core.backup.manifest import (
    ALLOWED_PREFIXES,
    ArchiveLimits,
    DEFAULT_BACKUP_ROOTS,
    MANIFEST_NAME,
    REQUIRED_TABLES,
    safe_relative_path,
    sha256_file,
)
from backend.core.backup.providers import (
    BackupProvider,
    POSTGRES_MESSAGE,
    PostgresBackupProvider,
    SqliteBackupProvider,
    resolve_provider,
)
from backend.core.backup.restore import RestoreResult, restore_backup

__all__ = [
    'ALLOWED_PREFIXES',
    'ArchiveIntegrityError',
    'ArchiveLimits',
    'BackupConfigurationError',
    'BackupError',
    'BackupFailedError',
    'BackupProvider',
    'BackupResult',
    'DEFAULT_BACKUP_ROOTS',
    'DatabaseVerificationError',
    'LegacyArchiveError',
    'MANIFEST_NAME',
    'POSTGRES_MESSAGE',
    'PostgresBackupProvider',
    'ProviderUnavailableError',
    'REQUIRED_TABLES',
    'RestoreConflictError',
    'RestoreError',
    'RestoreResult',
    'SqliteBackupProvider',
    'UnsafeArchiveError',
    'create_backup',
    'resolve_provider',
    'restore_backup',
    'safe_relative_path',
    'sha256_file',
    'verify_archive',
]
