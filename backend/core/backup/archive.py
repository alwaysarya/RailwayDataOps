"""Create and verify timestamped RailGuard backup archives.

The writer never trusts the filesystem: every member is hashed while it is
added, then the finished archive is reopened and fully re-verified (CRCs,
sizes, SHA-256 digests, resource limits and SQLite integrity) before it is
renamed from ``*.partial`` to its final name. A failure leaves no success
artefact behind.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from backend.core.backup.errors import (
    ArchiveIntegrityError,
    BackupConfigurationError,
    BackupFailedError,
    LegacyArchiveError,
    ProviderUnavailableError,
    UnsafeArchiveError,
)
from backend.core.backup.manifest import (
    ArchiveLimits,
    DEFAULT_BACKUP_ROOTS,
    MANIFEST_NAME,
    PARTIAL_SUFFIX,
    SCHEMA_VERSION,
    check_archive_limits,
    describe_file,
    ensure_directory,
    ensure_outside,
    excluded_reason,
    isoformat,
    iter_files,
    normalise_member_path,
    read_manifest,
    reserve_archive_paths,
    safe_relative_path,
    sha256_stream,
    utc_now,
    validate_manifest_paths,
)
from backend.core.backup.providers import (
    BackupProvider,
    PostgresBackupProvider,
    SqliteBackupProvider,
    resolve_provider,
)

_CHUNK = 1024 * 1024
_SIDECAR_SUFFIXES = ('-wal', '-shm', '-journal')
_MAX_MANIFEST_BYTES = 16 * 1024 * 1024


def _read_member_bytes(
    archive_file: zipfile.ZipFile, name: str, max_bytes: int
) -> bytes:
    """Read a member with a hard byte cap, before trusting its metadata."""
    chunks: List[bytes] = []
    total = 0
    with archive_file.open(name) as stream:
        for chunk in iter(lambda: stream.read(_CHUNK), b''):
            total += len(chunk)
            if total > max_bytes:
                raise ArchiveIntegrityError(
                    f'archive member {name!r} exceeds its size limit '
                    f'({total} > {max_bytes} bytes)'
                )
            chunks.append(chunk)
    return b''.join(chunks)


def _copy_member_limited(
    archive_file: zipfile.ZipFile, name: str, destination: Path, max_bytes: int
) -> None:
    """Stream a member to ``destination`` while enforcing a hard byte cap."""
    total = 0
    with archive_file.open(name) as source, open(destination, 'wb') as sink:
        for chunk in iter(lambda: source.read(_CHUNK), b''):
            total += len(chunk)
            if total > max_bytes:
                raise ArchiveIntegrityError(
                    f'archive member {name!r} exceeds its size limit while '
                    f'extracting ({total} > {max_bytes} bytes)'
                )
            sink.write(chunk)


@dataclass(frozen=True)
class BackupResult:
    """Outcome of a successful, verified backup."""

    archive: Path
    manifest: Dict[str, Any]

    @property
    def file_count(self) -> int:
        return len(self.manifest.get('files', []))

    @property
    def total_bytes(self) -> int:
        return int((self.manifest.get('totals') or {}).get('bytes', 0))


def _is_sidecar(path: Path, database_path: Path) -> bool:
    name = path.name
    return any(name == database_path.name + suffix for suffix in _SIDECAR_SUFFIXES)


def _inside(path: Path, directory: Path) -> bool:
    try:
        return path.resolve() == directory.resolve() or path.resolve().is_relative_to(
            directory.resolve()
        )
    except OSError:  # pragma: no cover - defensive
        return False


def _is_link(path: Path) -> bool:
    """Return True for a symlink or (on Windows) a directory junction."""
    try:
        if path.is_symlink():
            return True
        is_junction = getattr(path, 'is_junction', None)
        return bool(is_junction and is_junction())
    except OSError:  # pragma: no cover - defensive
        return True


def _collect_sources(
    root: Path,
    roots: Sequence[str],
    database_path: Path,
    output_dir: Path,
) -> Tuple[List[Tuple[Path, str]], List[Dict[str, str]], List[str]]:
    """Return ``(files, excluded, missing_targets)`` for the configured roots."""
    files: List[Tuple[Path, str]] = []
    excluded: List[Dict[str, str]] = []
    missing: List[str] = []
    seen = set()

    for relative_root in roots:
        base = root / relative_root
        if not base.exists():
            missing.append(relative_root.replace('\\', '/'))
            continue
        # Never traverse a backup root that is itself a link: it could point
        # outside the project and silently archive unrelated data.
        if _is_link(base):
            excluded.append(
                {
                    'path': relative_root.replace('\\', '/'),
                    'reason': 'symlink_root',
                }
            )
            continue
        for path, relative in iter_files(root, relative_root):
            if relative in seen:
                continue
            seen.add(relative)
            if path.is_symlink():
                excluded.append({'path': relative, 'reason': 'symlink'})
                continue
            if _inside(path, output_dir):
                excluded.append({'path': relative, 'reason': 'backup_output'})
                continue
            if path.resolve() == database_path.resolve() or _is_sidecar(
                path, database_path
            ):
                excluded.append({'path': relative, 'reason': 'database_snapshot'})
                continue
            reason = excluded_reason(path, relative)
            if reason:
                excluded.append({'path': relative, 'reason': reason})
                continue
            safe_relative_path(relative)
            files.append((path, relative))
    return files, excluded, missing


def _add_file(
    archive: zipfile.ZipFile,
    source: Path,
    arcname: str,
    expected: Dict[str, Any],
) -> None:
    """Add a file while proving it did not change since it was hashed."""
    digest = hashlib.sha256()
    written = 0
    with open(source, 'rb') as handle, archive.open(
        arcname, 'w', force_zip64=True
    ) as out:
        for chunk in iter(lambda: handle.read(_CHUNK), b''):
            digest.update(chunk)
            out.write(chunk)
            written += len(chunk)
    if written != expected['size'] or digest.hexdigest() != expected['sha256']:
        raise BackupFailedError(
            f'source changed while the backup was running: {expected["path"]}'
        )


def _build_manifest(
    backup_id: str,
    stamp,
    provider: BackupProvider,
    database_relative: str,
    database_entry: Dict[str, Any],
    verification: Dict[str, Any],
    roots: Sequence[str],
    file_entries: List[Dict[str, Any]],
    excluded: List[Dict[str, str]],
    missing: List[str],
) -> Dict[str, Any]:
    files = sorted(file_entries + [database_entry], key=lambda item: item['path'])
    return {
        'schema_version': SCHEMA_VERSION,
        'backup_id': backup_id,
        'created_at': isoformat(stamp),
        'tool': {'name': 'railguard-backup', 'version': SCHEMA_VERSION},
        'provider': {
            'backend': provider.backend,
            'mechanism': provider.mechanism,
        },
        'source': {
            'database': database_relative,
            'roots': [item.replace('\\', '/') for item in roots],
        },
        'database': {
            'path': database_relative,
            'size': database_entry['size'],
            'sha256': database_entry['sha256'],
            'verification': verification,
        },
        'files': files,
        'excluded': sorted(excluded, key=lambda item: (item['path'], item['reason'])),
        'missing_targets': sorted(missing),
        'totals': {
            'files': len(files),
            'bytes': sum(int(item['size']) for item in files),
        },
    }


def _check_source_limits(
    entries: Sequence[Dict[str, Any]], limits: ArchiveLimits
) -> None:
    """Fail before writing when the requested backup exceeds the hard limits."""
    if len(entries) > limits.max_members:
        raise BackupConfigurationError(
            f'backup has too many files ({len(entries)} > {limits.max_members}); '
            'raise RAILGUARD_BACKUP_MAX_MEMBERS to allow it'
        )
    total = 0
    for entry in entries:
        size = int(entry['size'])
        if size > limits.max_member_bytes:
            raise BackupConfigurationError(
                f'file is too large to back up: {entry["path"]} '
                f'({size} > {limits.max_member_bytes} bytes); raise '
                'RAILGUARD_BACKUP_MAX_MEMBER_BYTES to allow it'
            )
        total += size
    if total > limits.max_total_bytes:
        raise BackupConfigurationError(
            f'backup would exceed the total size limit ({total} > '
            f'{limits.max_total_bytes} bytes); raise '
            'RAILGUARD_BACKUP_MAX_TOTAL_BYTES to allow it'
        )


def create_backup(
    root: Path,
    output_dir: Path,
    database_path: Optional[Path] = None,
    provider: Optional[BackupProvider] = None,
    roots: Optional[Iterable[str]] = None,
    database_url: str = '',
    now=None,
    limits: Optional[ArchiveLimits] = None,
) -> BackupResult:
    """Create and verify a timestamped archive of database and runtime data.

    ``output_dir`` is resolved relative to ``root`` when it is not absolute and
    must not lie inside any archived directory. A database stored outside the
    standard roots (for example at the repository root) is archived and
    restored at its own relative path.
    """
    root = Path(root).resolve()
    if not root.is_dir():
        raise BackupConfigurationError(f'project root does not exist: {root}')

    limits = limits or ArchiveLimits.from_env()
    roots = tuple(roots) if roots is not None else DEFAULT_BACKUP_ROOTS
    if database_path is None:
        from backend.core.config import BaseConfig

        database_path = BaseConfig.DATABASE_PATH
    database_path = Path(database_path)
    if not database_path.is_absolute():
        database_path = (root / database_path).resolve()
    else:
        database_path = database_path.resolve()

    if provider is None:
        provider = resolve_provider(
            database_url=database_url, database_path=database_path
        )
    if isinstance(provider, PostgresBackupProvider):  # pragma: no cover - raises
        raise ProviderUnavailableError('PostgreSQL backup is not implemented')

    output_dir = Path(output_dir)
    if not output_dir.is_absolute():
        output_dir = root / output_dir
    output_dir = output_dir.resolve()

    # Only archived roots may not contain the output; the database itself is
    # snapshotted separately, so its parent directory is not an archived tree.
    ensure_outside(
        output_dir,
        [root / item for item in roots],
        'backup output directory',
    )
    if output_dir == root or root.is_relative_to(output_dir):
        raise BackupConfigurationError(
            'backup output directory must not be the project root or one of '
            f'its parents: {output_dir}'
        )
    ensure_directory(output_dir, 'backup output directory')

    stamp = now or utc_now()
    backup_id = uuid.uuid4().hex

    files, excluded, missing = _collect_sources(
        root, roots, database_path, output_dir
    )
    if not files and not database_path.exists():
        raise BackupConfigurationError(
            'nothing to back up: no data files and no database'
        )

    snapshot_dir = Path(tempfile.mkdtemp(prefix='railguard-snapshot-'))
    try:
        snapshot = snapshot_dir / database_path.name
        verification = provider.snapshot_database(snapshot)
        if database_path.is_relative_to(root):
            raw_relative = database_path.relative_to(root).as_posix()
        else:  # pragma: no cover - non-standard layout
            raw_relative = f'database/{database_path.name}'
        database_relative = safe_relative_path(
            raw_relative, allowed_extra=(raw_relative,)
        )
        database_entry = describe_file(snapshot, database_relative)

        file_entries = [describe_file(path, relative) for path, relative in files]
        _check_source_limits(file_entries + [database_entry], limits)
        manifest = _build_manifest(
            backup_id=backup_id,
            stamp=stamp,
            provider=provider,
            database_relative=database_relative,
            database_entry=database_entry,
            verification=verification,
            roots=roots,
            file_entries=file_entries,
            excluded=excluded,
            missing=missing,
        )

        archive, partial = reserve_archive_paths(stamp, output_dir)
        try:
            with zipfile.ZipFile(
                partial, 'w', zipfile.ZIP_DEFLATED, compresslevel=6
            ) as archive_file:
                for entry in file_entries:
                    source = root / entry['path']
                    _add_file(archive_file, source, entry['path'], entry)
                _add_file(archive_file, snapshot, database_relative, database_entry)
                archive_file.writestr(
                    MANIFEST_NAME,
                    json.dumps(manifest, indent=2, sort_keys=True) + '\n',
                )
            with open(partial, 'r+b') as handle:
                handle.flush()
                os.fsync(handle.fileno())

            verify_archive(partial, provider=provider, limits=limits)
            os.replace(partial, archive)
        except Exception:
            for leftover in (partial, archive):
                try:
                    if leftover.exists():
                        leftover.unlink()
                except OSError:
                    pass
            raise
    finally:
        shutil.rmtree(snapshot_dir, ignore_errors=True)

    return BackupResult(archive=archive, manifest=manifest)


def _provider_for_manifest(manifest: Dict[str, Any]) -> BackupProvider:
    backend = (manifest.get('provider') or {}).get('backend')
    if backend == 'sqlite':
        return SqliteBackupProvider(Path('unused-for-verification'))
    if backend == 'postgresql':
        raise ProviderUnavailableError(
            'this archive was produced by a PostgreSQL provider, which is not '
            'implemented in this build'
        )
    raise ArchiveIntegrityError(f'unknown backup provider: {backend!r}')


def verify_archive(
    archive: Path,
    provider: Optional[BackupProvider] = None,
    limits: Optional[ArchiveLimits] = None,
) -> Dict[str, Any]:
    """Fully verify an archive and return its manifest.

    Checks performed: ZIP CRC for every member, duplicate names, path safety,
    resource limits, manifest schema, member set equality, per-member size and
    SHA-256, and an independent SQLite integrity/schema/row-count verification
    of the database member. Any mismatch raises :class:`ArchiveIntegrityError`.
    A genuinely manifest-less archive raises :class:`LegacyArchiveError`.
    """
    archive = Path(archive)
    if not archive.is_file():
        raise ArchiveIntegrityError(f'archive does not exist: {archive}')
    limits = limits or ArchiveLimits.from_env()

    try:
        with zipfile.ZipFile(archive) as archive_file:
            infos = [info for info in archive_file.infolist() if not info.is_dir()]
            raw_names = [info.filename for info in infos]
            if len(raw_names) != len(set(raw_names)):
                raise ArchiveIntegrityError(
                    'archive contains duplicate member names'
                )

            # Resource limits are validated from ZIP metadata *before* any
            # member is decompressed, so a crafted archive cannot exhaust CPU
            # or disk during verification.
            check_archive_limits(infos, limits)

            # A legacy archive is defined as one that genuinely has no
            # manifest. Any manifest member with an unexpected spelling is a
            # hard integrity failure, never a legacy downgrade.
            manifest_present = False
            for info in infos:
                if info.filename == MANIFEST_NAME:
                    manifest_present = True
                    continue
                try:
                    normalised = normalise_member_path(info.filename)
                except UnsafeArchiveError:
                    continue  # handled by the path checks below / legacy path
                if normalised.lower() == MANIFEST_NAME:
                    raise ArchiveIntegrityError(
                        'archive contains a manifest with an unsupported name: '
                        f'{info.filename!r}'
                    )

            # Generic path safety is checked before the manifest is trusted.
            raw_by_normalised: Dict[str, str] = {}
            for info in infos:
                if info.filename == MANIFEST_NAME:
                    continue
                normalised = normalise_member_path(info.filename)
                if normalised in raw_by_normalised:
                    raise ArchiveIntegrityError(
                        'archive contains duplicate members after path '
                        f'normalisation: {normalised}'
                    )
                raw_by_normalised[normalised] = info.filename

            if not manifest_present:
                raise LegacyArchiveError('archive has no manifest.json')

            manifest_info = archive_file.getinfo(MANIFEST_NAME)
            if manifest_info.file_size > _MAX_MANIFEST_BYTES:
                raise ArchiveIntegrityError('manifest is unreasonably large')
            manifest = read_manifest(
                _read_member_bytes(
                    archive_file, MANIFEST_NAME, _MAX_MANIFEST_BYTES
                )
            )
            validate_manifest_paths(manifest)

            database_relative = normalise_member_path(manifest['database']['path'])
            for normalised in raw_by_normalised:
                safe_relative_path(
                    normalised, allowed_extra=(database_relative,)
                )

            declared: Dict[str, Dict[str, Any]] = {}
            for entry in manifest['files']:
                relative = normalise_member_path(entry['path'])
                declared[relative] = entry
            actual = set(raw_by_normalised)
            if set(declared) != actual:
                missing = sorted(set(declared) - actual)
                extra = sorted(actual - set(declared))
                raise ArchiveIntegrityError(
                    f'archive member set does not match the manifest '
                    f'(missing={missing}, unexpected={extra})'
                )

            actual_total = 0
            for relative, entry in declared.items():
                raw = raw_by_normalised[relative]
                info = archive_file.getinfo(raw)
                if info.file_size != int(entry['size']):
                    raise ArchiveIntegrityError(
                        f'size mismatch for {relative}: '
                        f'{info.file_size} != {entry["size"]}'
                    )
                with archive_file.open(raw) as stream:
                    digest, total = sha256_stream(
                        stream, max_bytes=limits.max_member_bytes
                    )
                actual_total += total
                if actual_total > limits.max_total_bytes:
                    raise ArchiveIntegrityError(
                        'archive expands to too many bytes during verification '
                        f'({actual_total} > {limits.max_total_bytes})'
                    )
                if total != int(entry['size']) or digest != entry['sha256']:
                    raise ArchiveIntegrityError(f'checksum mismatch for {relative}')

            database = manifest['database']
            database_provider = provider or _provider_for_manifest(manifest)
            scratch = Path(tempfile.mkdtemp(prefix='railguard-verify-'))
            try:
                extracted = scratch / Path(database_relative).name
                _copy_member_limited(
                    archive_file,
                    raw_by_normalised[database_relative],
                    extracted,
                    limits.max_member_bytes,
                )
                actual_verification = database_provider.verify_database(extracted)
            finally:
                shutil.rmtree(scratch, ignore_errors=True)

            expected = database.get('verification') or {}
            for key in ('integrity_check', 'foreign_key_violations', 'tables',
                        'row_counts', 'missing_tables'):
                if key in expected and actual_verification.get(key) != expected[key]:
                    raise ArchiveIntegrityError(
                        f'database verification mismatch for {key!r}'
                    )
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError) as exc:
        raise ArchiveIntegrityError(
            f'archive is not a valid ZIP file: {exc}'
        ) from exc

    return manifest


__all__ = ['BackupResult', 'create_backup', 'verify_archive']
