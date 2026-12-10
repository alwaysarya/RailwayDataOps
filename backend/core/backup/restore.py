"""Safe, staged restore of a RailGuard backup archive.

Restore is deliberately conservative:

* the archive is fully verified (CRCs, manifest, member set, SHA-256, resource
  limits and SQLite integrity) *before* a single byte is written into the
  project tree;
* every archive member must resolve inside the project root and inside one of
  the allowed runtime roots - path traversal, absolute paths and symlinks are
  rejected;
* existing data is only overwritten when the caller passes ``force``, and type
  conflicts (file/directory mismatches, including bare-root targets) are
  reported before any mutation;
* writes are staged and then committed, and any failure rolls the affected
  files back. If the rollback itself fails, the error surfaces the original and
  rollback failures so the operator can recover from a known state.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.core.backup.archive import _provider_for_manifest, verify_archive
from backend.core.backup.errors import (
    ArchiveIntegrityError,
    LegacyArchiveError,
    RestoreConflictError,
    RestoreError,
    UnsafeArchiveError,
)
from backend.core.backup.manifest import (
    ArchiveLimits,
    MANIFEST_NAME,
    check_archive_limits,
    is_secret_name,
    normalise_member_path,
    resolve_inside,
    safe_relative_path,
    sha256_file,
    validate_manifest_paths,
)
from backend.core.backup.providers import SqliteBackupProvider

_SQLITE_SIDECARS = ('-wal', '-shm', '-journal')


@dataclass(frozen=True)
class RestoreResult:
    """Outcome of a verified restore."""

    archive: Path
    manifest: Dict[str, Any]
    restored: Tuple[str, ...] = ()
    conflicts: Tuple[str, ...] = ()
    type_conflicts: Tuple[str, ...] = ()
    database_restored: Optional[str] = None
    dry_run: bool = False
    legacy: bool = False
    removed_sidecars: Tuple[str, ...] = ()

    @property
    def file_count(self) -> int:
        return len(self.restored)


def _legacy_manifest(archive: Path, limits: ArchiveLimits) -> Dict[str, Any]:
    """Build a manifest for a pre-manifest (legacy) archive.

    A legacy archive has no recorded digests, so only CRCs, path safety, limits
    and the SQLite integrity check can be asserted. Callers must opt in
    explicitly and the archive must genuinely have no ``manifest.json``.
    """
    files: List[Dict[str, Any]] = []
    with zipfile.ZipFile(archive) as archive_file:
        infos = [info for info in archive_file.infolist() if not info.is_dir()]
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise ArchiveIntegrityError('archive contains duplicate member names')
        if any(
            normalise_member_path(name).lower() == MANIFEST_NAME for name in names
        ):
            raise ArchiveIntegrityError(
                'archive contains manifest.json and is not a legacy archive'
            )
        # Validate limits before decompressing anything: a legacy archive has
        # no trusted manifest, so only the ZIP metadata is available up front.
        check_archive_limits(infos, limits)
        normalised_names = []
        for info in infos:
            normalised_names.append(normalise_member_path(info.filename))
        if len(normalised_names) != len(set(normalised_names)):
            raise ArchiveIntegrityError(
                'archive contains duplicate members after path normalisation'
            )
        database_relative = None
        for info in infos:
            relative = normalise_member_path(info.filename)
            safe_relative_path(relative)
            if is_secret_name(relative):
                raise UnsafeArchiveError(
                    f'refusing to restore a secret-looking member: {relative}'
                )
            if relative.startswith('database/') and relative.endswith('.db'):
                if database_relative is not None:
                    raise ArchiveIntegrityError(
                        'legacy archive contains more than one database member'
                    )
                database_relative = relative
            files.append(
                {
                    'path': relative,
                    'size': info.file_size,
                    'sha256': None,
                    'legacy': True,
                }
            )
    if database_relative is None:
        raise ArchiveIntegrityError('legacy archive contains no SQLite database')
    return {
        'schema_version': 1,
        'backup_id': archive.stem,
        'created_at': '',
        'tool': {'name': 'railguard-backup', 'version': 0, 'legacy': True},
        'provider': {'backend': 'sqlite', 'mechanism': 'legacy-zip'},
        'source': {'database': database_relative, 'roots': []},
        'database': {
            'path': database_relative,
            'size': next(
                item['size'] for item in files if item['path'] == database_relative
            ),
            'sha256': None,
            'verification': {},
        },
        'files': files,
        'excluded': [],
        'missing_targets': [],
        'totals': {
            'files': len(files),
            'bytes': sum(int(item['size']) for item in files),
        },
        'legacy': True,
    }


def _plan(
    root: Path, manifest: Dict[str, Any]
) -> List[Tuple[str, Path]]:
    """Return ``(member, target)`` pairs with the database last."""
    database_relative = normalise_member_path(manifest['database']['path'])
    plan: List[Tuple[str, Path]] = []
    for entry in manifest['files']:
        relative = safe_relative_path(
            entry['path'], allowed_extra=(database_relative,)
        )
        if is_secret_name(relative):
            raise UnsafeArchiveError(
                f'refusing to restore a secret-looking member: {relative}'
            )
        if relative == database_relative:
            continue
        plan.append((relative, resolve_inside(
            root, relative, allowed_extra=(database_relative,)
        )))
    plan.sort(key=lambda item: item[0])
    plan.append(
        (
            database_relative,
            resolve_inside(root, database_relative, allowed_extra=(database_relative,)),
        )
    )
    return plan


def _type_conflicts(plan: Sequence[Tuple[str, Path]]) -> List[str]:
    """Return targets whose existing filesystem type cannot be restored."""
    conflicts: List[str] = []
    for relative, target in plan:
        # An ancestor that exists as a regular file would make the commit step
        # fail *after* other files were already moved. Detect it up front so the
        # whole restore is rejected before any mutation.
        parent = target.parent
        while parent != parent.parent:
            if parent.exists():
                if not parent.is_dir():
                    conflicts.append(
                        f'{relative} (parent is not a directory: {parent.name})'
                    )
                break
            parent = parent.parent
        if not target.exists() and not target.is_symlink():
            continue
        if target.is_dir() and not target.is_symlink():
            conflicts.append(f'{relative} (existing directory)')
            continue
        if not target.is_file() and not target.is_symlink():
            conflicts.append(f'{relative} (existing non-file target)')
            continue
        # A regular file can be replaced with --force, but that is an overwrite,
        # not a type conflict.
    return conflicts


def _preflight(
    plan: Sequence[Tuple[str, Path]], force: bool, dry_run: bool
) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """Validate the target tree before any write or staged extraction."""
    type_conflicts = tuple(_type_conflicts(plan))
    overwrites = tuple(
        relative
        for relative, target in plan
        if target.exists() and relative.split(' (')[0] not in {
            item.split(' (')[0] for item in type_conflicts
        }
    )
    if type_conflicts:
        listed = '\n'.join(f'  {name}' for name in type_conflicts[:20])
        raise RestoreConflictError(
            f'{len(type_conflicts)} restore target(s) conflict with existing '
            f'directories or non-file paths and cannot be overwritten safely:\n'
            f'{listed}'
        )
    if overwrites and not force and not dry_run:
        listed = '\n'.join(f'  {name}' for name in overwrites[:20])
        raise RestoreConflictError(
            f'{len(overwrites)} file(s) already exist; pass --force to overwrite:\n'
            f'{listed}'
        )
    return overwrites, type_conflicts


def _extract_staged(
    archive: Path,
    manifest: Dict[str, Any],
    staging: Path,
    limits: ArchiveLimits,
) -> Dict[str, Path]:
    """Extract every member into ``staging``, re-checking digests and sizes."""
    staged: Dict[str, Path] = {}
    database_relative = normalise_member_path(manifest['database']['path'])
    declared = {
        normalise_member_path(entry['path']): entry
        for entry in manifest['files']
    }
    with zipfile.ZipFile(archive) as archive_file:
        infos = [info for info in archive_file.infolist() if not info.is_dir()]
        raw_by_normalised: Dict[str, str] = {}
        for info in infos:
            if info.filename == MANIFEST_NAME:
                continue
            normalised = normalise_member_path(info.filename)
            safe_relative_path(normalised, allowed_extra=(database_relative,))
            if normalised in raw_by_normalised:
                raise ArchiveIntegrityError(
                    'archive contains duplicate members after path normalisation'
                )
            raw_by_normalised[normalised] = info.filename
        actual = set(raw_by_normalised)
        if actual != set(declared):
            raise ArchiveIntegrityError(
                'archive member set does not match the manifest'
            )
        check_archive_limits(
            [archive_file.getinfo(raw_by_normalised[name]) for name in declared],
            limits,
        )
        grand_total = 0
        for relative, entry in declared.items():
            raw = raw_by_normalised[relative]
            info = archive_file.getinfo(raw)
            if int(info.file_size) != int(entry['size']):
                raise ArchiveIntegrityError(f'size mismatch for {relative}')
            target = staging / Path(relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive_file.open(raw) as source, open(target, 'wb') as sink:
                total = 0
                for chunk in iter(lambda: source.read(1024 * 1024), b''):
                    total += len(chunk)
                    if total > limits.max_member_bytes:
                        raise ArchiveIntegrityError(
                            f'archive member {relative!r} exceeds the per-member '
                            f'size limit while extracting'
                        )
                    sink.write(chunk)
                sink.flush()
                os.fsync(sink.fileno())
            grand_total += total
            if grand_total > limits.max_total_bytes:
                raise ArchiveIntegrityError(
                    'archive expands to too many bytes while extracting '
                    f'({grand_total} > {limits.max_total_bytes})'
                )
            if total != int(entry['size']):
                raise ArchiveIntegrityError(f'size mismatch for {relative}')
            if target.stat().st_size != int(entry['size']):
                raise ArchiveIntegrityError(f'size mismatch for {relative}')
            expected = entry.get('sha256')
            if expected and sha256_file(target) != expected:
                raise ArchiveIntegrityError(f'checksum mismatch for {relative}')
            staged[relative] = target
    return staged


def _verify_staged_database(manifest: Dict[str, Any], staged: Path) -> None:
    provider = _provider_for_manifest(manifest)
    expected = manifest['database'].get('verification') or {}
    actual = provider.verify_database(staged)
    for key in (
        'integrity_check',
        'foreign_key_violations',
        'tables',
        'row_counts',
        'missing_tables',
    ):
        if key in expected and actual.get(key) != expected[key]:
            raise ArchiveIntegrityError(f'database verification mismatch for {key!r}')


def _commit(
    plan: Sequence[Tuple[str, Path]],
    staged: Dict[str, Path],
    root: Path,
    manifest: Dict[str, Any],
) -> Tuple[List[str], List[str]]:
    """Move staged files into place, rolling back on any failure."""
    rollback: List[Tuple[Path, Optional[Path], List[Tuple[Path, Path]]]] = []
    sidecars_removed: List[str] = []
    database_relative = normalise_member_path(manifest['database']['path'])
    rollback_dir = Path(tempfile.mkdtemp(prefix='railguard-rollback-'))

    def _restore_originals() -> List[str]:
        errors: List[str] = []
        for target, original, sidecars in reversed(rollback):
            try:
                if target.exists() or target.is_symlink():
                    if target.is_dir() and not target.is_symlink():
                        shutil.rmtree(target)
                    else:
                        target.unlink()
                if original is not None and original.exists():
                    original.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(original, target)
                for sidecar, archived in sidecars:
                    if archived.exists():
                        if sidecar.exists() or sidecar.is_symlink():
                            if sidecar.is_dir() and not sidecar.is_symlink():
                                shutil.rmtree(sidecar)
                            else:
                                sidecar.unlink()
                        os.replace(archived, sidecar)
            except OSError as exc:  # pragma: no cover - exercised in targeted test
                errors.append(f'{target}: {exc}')
        return errors

    committed: List[str] = []
    try:
        for relative, target in plan:
            source = staged[relative]
            if target.exists() and target.is_dir() and not target.is_symlink():
                raise RestoreConflictError(
                    f'refusing to replace an existing directory: {relative}'
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            # A unique slot per member avoids collisions between flattened
            # names such as ``storage/a__b`` and ``storage/a/b``.
            slot = rollback_dir / f'{len(rollback):06d}'
            slot.mkdir(parents=True, exist_ok=True)
            handle, temp_name = tempfile.mkstemp(
                prefix=f'.{target.name}.', suffix='.restore-tmp',
                dir=str(target.parent),
            )
            os.close(handle)
            temporary = Path(temp_name)
            original: Optional[Path] = None
            if target.exists() or target.is_symlink():
                original = slot / target.name
                os.replace(target, original)
            try:
                shutil.copyfile(source, temporary)
                with open(temporary, 'rb+') as handle:
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, target)
            except Exception:
                temporary.unlink(missing_ok=True)
                if original is not None and original.exists():
                    os.replace(original, target)
                raise

            moved_sidecars: List[Tuple[Path, Path]] = []
            if relative == database_relative:
                for suffix in _SQLITE_SIDECARS:
                    sidecar = target.with_name(target.name + suffix)
                    if sidecar.exists() or sidecar.is_symlink():
                        if sidecar.is_dir() and not sidecar.is_symlink():
                            raise RestoreConflictError(
                                f'refusing to replace a directory sidecar: {sidecar}'
                            )
                        archived = slot / (sidecar.name + '.archived')
                        os.replace(sidecar, archived)
                        moved_sidecars.append((sidecar, archived))
                        sidecars_removed.append(sidecar.name)
            rollback.append((target, original, moved_sidecars))
            committed.append(relative)

        SqliteBackupProvider(Path('unused')).verify_database(
            resolve_inside(root, database_relative, allowed_extra=(database_relative,))
        )
    except Exception as exc:
        rollback_errors = _restore_originals()
        if rollback_errors:
            detail = '; '.join(rollback_errors[:5])
            # Keep rollback_dir: it may contain the only remaining copy of
            # originals that could not be moved back into place.
            raise RestoreError(
                f'restore failed ({exc}); rollback also failed for '
                f'{len(rollback_errors)} path(s): {detail}. Originals may remain '
                f'in {rollback_dir}. Inspect the restored tree before retrying.'
            ) from exc
        for relative in committed:
            if relative == database_relative:
                target = resolve_inside(
                    root, relative, allowed_extra=(database_relative,)
                )
                for suffix in _SQLITE_SIDECARS:
                    stale = target.with_name(target.name + suffix)
                    if stale.exists() and stale.is_file():
                        stale.unlink(missing_ok=True)
        shutil.rmtree(rollback_dir, ignore_errors=True)
        if isinstance(exc, RestoreError):
            raise
        raise RestoreError(
            f'restore failed and the affected files were rolled back: {exc}'
        ) from exc

    shutil.rmtree(rollback_dir, ignore_errors=True)
    return committed, sidecars_removed


def restore_backup(
    root: Path,
    archive: Path,
    force: bool = False,
    dry_run: bool = False,
    allow_unverified_legacy: bool = False,
    limits: Optional[ArchiveLimits] = None,
) -> RestoreResult:
    """Restore ``archive`` into ``root`` after full verification.

    ``force`` is the explicit operator confirmation required to overwrite
    existing regular files. ``dry_run`` performs every validation and reports
    the plan and conflicts without writing anything.
    """
    root = Path(root).resolve()
    if not root.is_dir():
        raise RestoreError(f'project root does not exist: {root}')
    archive = Path(archive)
    if not archive.is_absolute():
        archive = (root / archive).resolve()
    if not archive.is_file():
        raise RestoreError(f'archive does not exist: {archive}')
    limits = limits or ArchiveLimits.from_env()

    legacy = False
    try:
        manifest = verify_archive(archive, limits=limits)
    except LegacyArchiveError:
        if not allow_unverified_legacy:
            raise
        legacy = True
        manifest = _legacy_manifest(archive, limits)
        validate_manifest_paths(manifest, allow_missing_digests=True)

    plan = _plan(root, manifest)
    if not plan:
        raise ArchiveIntegrityError('archive contains no restorable files')

    overwrites, type_conflicts = _preflight(plan, force=force, dry_run=dry_run)

    if dry_run:
        return RestoreResult(
            archive=archive,
            manifest=manifest,
            restored=tuple(relative for relative, _ in plan),
            conflicts=overwrites,
            type_conflicts=type_conflicts,
            database_restored=normalise_member_path(manifest['database']['path']),
            dry_run=True,
            legacy=legacy,
        )

    staging = Path(tempfile.mkdtemp(prefix='railguard-restore-'))
    try:
        staged = _extract_staged(archive, manifest, staging, limits)
        database_relative = normalise_member_path(manifest['database']['path'])
        _verify_staged_database(manifest, staged[database_relative])
        committed, sidecars = _commit(plan, staged, root, manifest)
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    database_relative = normalise_member_path(manifest['database']['path'])

    return RestoreResult(
        archive=archive,
        manifest=manifest,
        restored=tuple(committed),
        conflicts=overwrites,
        type_conflicts=type_conflicts,
        database_restored=database_relative,
        dry_run=False,
        legacy=legacy,
        removed_sidecars=tuple(sidecars),
    )


__all__ = ['RestoreResult', 'restore_backup']
