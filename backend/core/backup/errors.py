"""Exceptions raised by the RailGuard backup and restore tooling.

The hierarchy keeps operator-facing failures distinguishable: an unsafe
archive must never be reported the same way as a transient I/O error, and a
provider that is not implemented must never silently fall back to another
backend.
"""
from __future__ import annotations


class BackupError(Exception):
    """Base class for every backup/restore failure."""


class BackupConfigurationError(BackupError):
    """The requested backup layout or configuration is unsafe."""


class BackupFailedError(BackupError):
    """A backup could not be produced or verified."""


class DatabaseVerificationError(BackupError):
    """A SQLite database failed integrity, foreign-key or schema checks."""


class ProviderUnavailableError(BackupError):
    """The configured database backend has no implemented backup provider."""


class RestoreError(BackupError):
    """A restore was rejected or failed before completing."""


class UnsafeArchiveError(RestoreError):
    """An archive member is absolute, traverses directories or is disallowed."""


class ArchiveIntegrityError(RestoreError):
    """An archive is corrupt, incomplete or does not match its manifest."""


class LegacyArchiveError(ArchiveIntegrityError):
    """A genuinely legacy archive with no manifest.json was supplied."""


class RestoreConflictError(RestoreError):
    """Existing data would be overwritten or conflicts with the restore type."""


__all__ = [
    'ArchiveIntegrityError',
    'BackupConfigurationError',
    'BackupError',
    'BackupFailedError',
    'DatabaseVerificationError',
    'LegacyArchiveError',
    'ProviderUnavailableError',
    'RestoreConflictError',
    'RestoreError',
    'UnsafeArchiveError',
]
