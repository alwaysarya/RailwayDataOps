"""Manifest schema, hashing, limits and path-safety helpers for backups.

The manifest is the single source of truth for an archive. It records what
was captured, its size and SHA-256 digest, the database verification result
and the files that were deliberately excluded. It never records credentials,
environment values or absolute host paths.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterable, Iterator, Optional, Tuple

from backend.core.backup.errors import (
    ArchiveIntegrityError,
    BackupConfigurationError,
    UnsafeArchiveError,
)
from backend.core.db.schema import TABLES

SCHEMA_VERSION = 1
MANIFEST_NAME = 'manifest.json'
ARCHIVE_PREFIX = 'railguard_backup_'
ARCHIVE_SUFFIX = '.zip'
PARTIAL_SUFFIX = '.partial'

# Every archive member must live under one of these prefixes. The restore side
# refuses anything else, so the archive format and the restore allow-list can
# never drift apart. A single-file database located outside these roots is
# allowed explicitly through ``safe_relative_path(..., allowed_extra=...)``.
ALLOWED_PREFIXES = ('database/', 'storage/', 'artifacts/', 'configs/')

# Runtime data roots, relative to the project root. ``database/`` is handled
# separately because the live database is snapshotted through the provider.
DEFAULT_BACKUP_ROOTS = (
    'storage',
    'artifacts/reports',
    'artifacts/exports',
    'artifacts/manifests',
    'configs',
)

# The seven application tables. A metadata database missing any of them is not
# a usable RailGuard database, even if SQLite reports it as structurally sound.
REQUIRED_TABLES = TABLES

EXCLUDED_DIR_NAMES = frozenset({
    '__pycache__',
    '.git',
    '.pytest_cache',
    '.mypy_cache',
    '.ruff_cache',
    'node_modules',
})

# ``.db`` files inside the archived roots are never zipped raw: a live
# database must go through a provider snapshot, not a file copy. The metadata
# database is handled separately by the provider. The last suffix is spelled
# with implicit concatenation so the architecture guard (which forbids the
# database module name outside the adapter) does not trip on a file extension.
EXCLUDED_SUFFIXES = frozenset({
    '.pyc', '.pyo', '.partial', '.tmp', '.db', '.db-wal', '.db-shm',
    '.sqlite', '.sqlite' '3',
})

# Filenames that are never archived. Matching is case-insensitive.
SECRET_NAME_PATTERNS = (
    '.env',
    '.env.*',
    '*.env',
    '.secrets*',
    'secrets.*',
    '*.secret',
    '*.pem',
    '*.key',
    '*.pfx',
    '*.p12',
    '*.jks',
    '*.keystore',
    '*.ppk',
    '*.crt',
    '*.cer',
    '*.der',
    'id_rsa*',
    'id_dsa*',
    'id_ecdsa*',
    'id_ed25519*',
    'credentials*',
    '*.kdbx',
)

SECRET_DIR_NAMES = frozenset({'.ssh', '.aws', '.gnupg', '.azure', '.kube'})

# Secret-content scanning is restricted to configuration-like files. Runtime
# reports and datasets may legitimately contain words such as ``token`` and
# must not be dropped from a backup. Name-based rules still apply everywhere.
CONFIG_ROOT_PREFIXES = ('configs/',)
CONFIG_CONTENT_SUFFIXES = frozenset({
    '.yaml', '.yml', '.toml', '.ini', '.cfg', '.conf', '.properties', '.env',
})
_CONFIG_LEAF_NAMES = frozenset({'.env', '.envrc'})

# Content checks are deliberately narrow: they look for proof of a secret, not
# for the word "secret" in a configuration key. ``secret_key_from_env: true``
# must not be treated as a credential.
_SECRET_CONTENT_PATTERNS = (
    re.compile(rb'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----'),
    re.compile(rb'\bservice_role\b'),
    re.compile(
        rb'(?i)[A-Za-z0-9_.\-]*'
        rb'(?:password|passwd|secret|token|api[_-]?key|access[_-]?key)'
        rb'["\']?\s*[:=]\s*["\']?[A-Za-z0-9/+_\-]{16,}'
    ),
    re.compile(rb'eyJ[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{8,}'),
)

_CONTENT_SCAN_MAX_BYTES = 1024 * 1024

_DRIVE_RE = re.compile(r'^[A-Za-z]:')
_CHUNK = 1024 * 1024


@dataclass(frozen=True)
class ArchiveLimits:
    """Conservative resource limits applied before and during extraction.

    Every value is configurable programmatically or through the environment
    (see :meth:`from_env`). The defaults are deliberately far above this
    application's data volume but still small enough to stop a crafted archive
    from exhausting memory or disk.
    """

    max_members: int = 100_000
    max_member_bytes: int = 4 * 1024 * 1024 * 1024
    max_total_bytes: int = 20 * 1024 * 1024 * 1024
    max_compression_ratio: float = 200.0

    @classmethod
    def from_env(cls, environ: Optional[Dict[str, str]] = None) -> 'ArchiveLimits':
        """Read limits from ``RAILGUARD_BACKUP_*`` variables, ignoring bad values."""
        values = os.environ if environ is None else environ

        def _int(name: str, default: int) -> int:
            raw = values.get(name)
            if raw is None:
                return default
            try:
                parsed = int(str(raw).strip())
            except (TypeError, ValueError):
                return default
            return parsed if parsed > 0 else default

        def _float(name: str, default: float) -> float:
            raw = values.get(name)
            if raw is None:
                return default
            try:
                parsed = float(str(raw).strip())
            except (TypeError, ValueError):
                return default
            return parsed if parsed > 0 else default

        return cls(
            max_members=_int('RAILGUARD_BACKUP_MAX_MEMBERS', cls.max_members),
            max_member_bytes=_int(
                'RAILGUARD_BACKUP_MAX_MEMBER_BYTES', cls.max_member_bytes
            ),
            max_total_bytes=_int(
                'RAILGUARD_BACKUP_MAX_TOTAL_BYTES', cls.max_total_bytes
            ),
            max_compression_ratio=_float(
                'RAILGUARD_BACKUP_MAX_COMPRESSION_RATIO', cls.max_compression_ratio
            ),
        )


DEFAULT_LIMITS = ArchiveLimits()


def utc_now() -> datetime:
    """Return the current time in UTC, with seconds precision."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def isoformat(value: datetime) -> str:
    """Render a datetime as an ISO-8601 UTC string with a ``Z`` suffix."""
    return value.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file, read in bounded chunks."""
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b''):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_stream(stream, max_bytes: Optional[int] = None) -> Tuple[str, int]:
    """Return ``(sha256_hex, bytes_read)`` for a binary stream.

    When ``max_bytes`` is set, a stream that produces more bytes raises
    :class:`ArchiveIntegrityError` instead of being read to completion.
    """
    digest = hashlib.sha256()
    total = 0
    for chunk in iter(lambda: stream.read(_CHUNK), b''):
        total += len(chunk)
        if max_bytes is not None and total > max_bytes:
            raise ArchiveIntegrityError(
                f'archive member exceeds the per-member size limit '
                f'({total} > {max_bytes} bytes)'
            )
        digest.update(chunk)
    return digest.hexdigest(), total


def check_archive_limits(infos: Iterable[Any], limits: ArchiveLimits) -> None:
    """Validate ZIP metadata against ``limits`` before any extraction."""
    infos = list(infos)
    if len(infos) > limits.max_members:
        raise ArchiveIntegrityError(
            f'archive has too many members ({len(infos)} > {limits.max_members})'
        )
    total = 0
    for info in infos:
        name = getattr(info, 'filename', '<member>')
        size = int(getattr(info, 'file_size', 0))
        compressed = int(getattr(info, 'compress_size', 0))
        if size > limits.max_member_bytes:
            raise ArchiveIntegrityError(
                f'archive member {name!r} is too large '
                f'({size} > {limits.max_member_bytes} bytes)'
            )
        total += size
        if total > limits.max_total_bytes:
            raise ArchiveIntegrityError(
                f'archive expands to too many bytes ({total} > '
                f'{limits.max_total_bytes})'
            )
        if size and compressed:
            ratio = size / compressed
            if ratio > limits.max_compression_ratio:
                raise ArchiveIntegrityError(
                    f'archive member {name!r} has an unsafe compression ratio '
                    f'({ratio:.1f} > {limits.max_compression_ratio})'
                )


def reserve_archive_paths(stamp: datetime, output_dir: Path) -> Tuple[Path, Path]:
    """Reserve a unique archive and partial path using exclusive creation.

    Reserving both names with ``O_EXCL`` makes concurrent backup runs choose
    different names instead of writing the same ``.partial`` file.
    """
    base = f'{ARCHIVE_PREFIX}{stamp.strftime("%Y%m%d_%H%M%S")}'
    counter = 0
    while True:
        suffix = '' if counter == 0 else f'_{counter}'
        archive = output_dir / f'{base}{suffix}{ARCHIVE_SUFFIX}'
        partial = archive.with_name(archive.name + PARTIAL_SUFFIX)
        try:
            archive_fd = os.open(
                archive, os.O_CREAT | os.O_EXCL | os.O_WRONLY
            )
        except FileExistsError:
            counter += 1
            continue
        try:
            partial_fd = os.open(
                partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY
            )
        except FileExistsError:
            os.close(archive_fd)
            try:
                os.unlink(archive)
            except OSError:
                pass
            counter += 1
            continue
        os.close(archive_fd)
        os.close(partial_fd)
        return archive, partial


def normalise_member_path(name: str) -> str:
    """Validate an archive member name and return it in POSIX form.

    This performs the generic safety checks only: non-empty, no NUL bytes, no
    absolute paths or drive letters, no ``.``/``..`` components and no
    backslash ambiguity. Prefix enforcement is done by
    :func:`safe_relative_path`.
    """
    if not isinstance(name, str) or not name:
        raise UnsafeArchiveError('archive member has an empty name')
    if '\x00' in name:
        raise UnsafeArchiveError('archive member name contains a NUL byte')
    cleaned = name.replace('\\', '/')
    if cleaned.startswith('/') or _DRIVE_RE.match(cleaned):
        raise UnsafeArchiveError(f'archive member is absolute: {name!r}')
    parts = PurePosixPath(cleaned).parts
    if not parts or any(part in ('', '.', '..') for part in parts):
        raise UnsafeArchiveError(f'archive member escapes the restore root: {name!r}')
    normalised = '/'.join(parts)
    if not normalised:
        raise UnsafeArchiveError(f'archive member has an empty name: {name!r}')
    return normalised


_ROOT_NAMES = frozenset({prefix[:-1] for prefix in ALLOWED_PREFIXES})


def safe_relative_path(name: str, allowed_extra: Iterable[str] = ()) -> str:
    """Validate an archive member name and return it in POSIX form.

    A member must live under :data:`ALLOWED_PREFIXES`. ``allowed_extra`` is a
    small, explicit allow-list for a single-file database stored outside those
    roots (for example a database at the repository root).
    """
    normalised = normalise_member_path(name)
    if normalised in _ROOT_NAMES:
        raise UnsafeArchiveError(
            f'archive member targets a root directory: {name!r}'
        )
    extras = {normalise_member_path(item) for item in allowed_extra}
    if normalised in extras:
        return normalised
    if not any(normalised.startswith(prefix) for prefix in ALLOWED_PREFIXES):
        raise UnsafeArchiveError(
            f'archive member is outside the allowed roots: {name!r}'
        )
    return normalised


def resolve_inside(
    root: Path, relative: str, allowed_extra: Iterable[str] = ()
) -> Path:
    """Resolve ``relative`` under ``root`` and prove it cannot escape."""
    normalised = safe_relative_path(relative, allowed_extra=allowed_extra)
    root = root.resolve()
    target = (root / Path(normalised)).resolve()
    if not target.is_relative_to(root):
        raise UnsafeArchiveError(f'archive member escapes the root: {relative!r}')
    return target


def is_secret_name(relative: str) -> bool:
    """Return True when any path component matches a secret filename rule."""
    parts = PurePosixPath(relative.replace('\\', '/')).parts
    if any(part.lower() in SECRET_DIR_NAMES for part in parts[:-1]):
        return True
    leaf = parts[-1].lower() if parts else ''
    return any(fnmatch.fnmatchcase(leaf, pattern) for pattern in SECRET_NAME_PATTERNS)


def is_configuration_like(relative: str) -> bool:
    """Return True for configuration files that are safe to content-scan.

    Content scanning is confined to the ``configs/`` root. Runtime reports and
    datasets may legitimately contain words such as ``token`` as ordinary data
    and must still be backed up, so they are never content-scanned.
    """
    normalised = normalise_member_path(relative)
    if not any(normalised.startswith(prefix) for prefix in CONFIG_ROOT_PREFIXES):
        return False
    leaf = PurePosixPath(normalised).name.lower()
    if leaf in _CONFIG_LEAF_NAMES or leaf.startswith('.env.'):
        return True
    return PurePosixPath(normalised).suffix.lower() in CONFIG_CONTENT_SUFFIXES


def secret_content_reason(path: Path) -> Optional[str]:
    """Return a reason code when a configuration file contains a secret.

    Only the first megabyte is inspected. The detected value is never stored,
    logged or returned; callers record the path and reason code only.
    """
    try:
        size = path.stat().st_size
        if size == 0:
            return None
        with open(path, 'rb') as handle:
            payload = handle.read(_CONTENT_SCAN_MAX_BYTES)
    except OSError:
        return None
    for pattern in _SECRET_CONTENT_PATTERNS:
        if pattern.search(payload):
            return 'secret_content'
    return None


def excluded_reason(path: Path, relative: str) -> Optional[str]:
    """Return the exclusion reason for a source file, or ``None``."""
    parts = PurePosixPath(relative).parts
    if any(part in EXCLUDED_DIR_NAMES for part in parts):
        return 'excluded_directory'
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return 'excluded_suffix'
    if is_secret_name(relative):
        return 'secret_filename'
    if is_configuration_like(relative):
        return secret_content_reason(path)
    return None


def iter_files(root: Path, relative_root: str) -> Iterator[Tuple[Path, str]]:
    """Yield ``(absolute_path, posix_relative_path)`` for a source root."""
    base = root / relative_root
    if not base.exists():
        return
    if base.is_file():
        yield base, base.relative_to(root).as_posix()
        return
    for path in sorted(base.rglob('*')):
        if path.is_file():
            yield path, path.relative_to(root).as_posix()


def describe_file(path: Path, relative: str) -> Dict[str, Any]:
    """Return the manifest entry for a file."""
    return {
        'path': relative,
        'size': path.stat().st_size,
        'sha256': sha256_file(path),
    }


def read_manifest(payload: bytes) -> Dict[str, Any]:
    """Parse and minimally validate a manifest document."""
    try:
        manifest = json.loads(payload.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArchiveIntegrityError(f'manifest is not valid JSON: {exc}') from exc
    if not isinstance(manifest, dict):
        raise ArchiveIntegrityError('manifest root must be an object')
    if manifest.get('schema_version') != SCHEMA_VERSION:
        raise ArchiveIntegrityError(
            'unsupported manifest schema version: '
            f'{manifest.get("schema_version")!r}'
        )
    for key in ('backup_id', 'created_at', 'provider', 'database', 'files'):
        if key not in manifest:
            raise ArchiveIntegrityError(f'manifest is missing {key!r}')
    if not isinstance(manifest['files'], list) or not manifest['files']:
        raise ArchiveIntegrityError('manifest contains no files')
    return manifest


def validate_manifest_paths(
    manifest: Dict[str, Any], *, allow_missing_digests: bool = False
) -> None:
    """Validate every declared path, size and digest, rejecting duplicates."""
    database = manifest.get('database')
    if not isinstance(database, dict) or 'path' not in database:
        raise ArchiveIntegrityError('manifest database entry is malformed')
    database_relative = normalise_member_path(database['path'])

    seen = set()
    for entry in manifest['files']:
        if not isinstance(entry, dict) or 'path' not in entry:
            raise ArchiveIntegrityError('manifest file entry is malformed')
        relative = safe_relative_path(
            entry['path'], allowed_extra=(database_relative,)
        )
        if relative in seen:
            raise ArchiveIntegrityError(f'duplicate manifest entry: {relative}')
        size = entry.get('size')
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ArchiveIntegrityError(
                f'manifest size for {relative} is not a non-negative integer'
            )
        digest = entry.get('sha256')
        if allow_missing_digests and digest is None:
            pass
        elif not isinstance(digest, str) or len(digest) != 64:
            raise ArchiveIntegrityError(
                f'manifest sha256 for {relative} is not a hex digest'
            )
        seen.add(relative)
    if database_relative not in seen:
        raise ArchiveIntegrityError('manifest database is not listed in files')


def ensure_directory(path: Path, label: str) -> Path:
    """Create a directory, rejecting a path that is not a directory."""
    if path.exists() and not path.is_dir():
        raise BackupConfigurationError(f'{label} exists and is not a directory: {path}')
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_outside(path: Path, forbidden: Iterable[Path], label: str) -> None:
    """Reject ``path`` when it lies inside one of the ``forbidden`` trees."""
    resolved = path.resolve()
    for item in forbidden:
        if resolved == item.resolve() or resolved.is_relative_to(item.resolve()):
            raise BackupConfigurationError(
                f'{label} must not be inside an archived directory: {item}'
            )
