"""Backup and restore tests.

Every test builds a throwaway project tree under ``tmp_path``; nothing here
touches the real database, storage folders or ``backups/`` directory.
"""
import hashlib
import importlib.util
import json
import sqlite3
import types
import zipfile
from pathlib import Path

import pytest

from backend.core.backup import (
    ArchiveIntegrityError,
    ArchiveLimits,
    BackupConfigurationError,
    BackupFailedError,
    DatabaseVerificationError,
    LegacyArchiveError,
    ProviderUnavailableError,
    RestoreConflictError,
    RestoreError,
    UnsafeArchiveError,
    create_backup,
    restore_backup,
    verify_archive,
)
from backend.core.backup import providers, restore as restore_module
from backend.core.db.schema import SCHEMA

ROOT = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
class Project:
    def __init__(self, root: Path):
        self.root = root
        self.database = root / 'database' / 'railguard.db'
        self.storage_file = root / 'storage' / 'raw' / 'railway.csv'
        self.report_file = root / 'artifacts' / 'reports' / 'report.json'
        self.output = root.parent / 'backups'


def _seed_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        connection.execute(
            "INSERT INTO datasets (id, name, original_filename, stored_filename,"
            " raw_path, created_at, updated_at)"
            " VALUES ('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'sample', 'sample.csv',"
            " 'sample.csv', 'storage/raw/sample.csv',"
            " '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
        )
        connection.execute(
            "INSERT INTO jobs (id, dataset_id, status, created_at)"
            " VALUES ('bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb',"
            " 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'completed',"
            " '2026-01-01T00:00:00+00:00')"
        )
        connection.commit()
    finally:
        connection.close()


@pytest.fixture()
def project(tmp_path: Path) -> Project:
    root = tmp_path / 'project'
    item = Project(root)
    for directory in (
        item.database.parent,
        item.storage_file.parent,
        item.report_file.parent,
        root / 'artifacts' / 'exports',
        root / 'configs',
    ):
        directory.mkdir(parents=True, exist_ok=True)

    _seed_database(item.database)
    item.storage_file.write_text('train_id,delay\n1,0\n', encoding='utf-8')
    item.report_file.write_text('{"report": true}\n', encoding='utf-8')
    (root / 'configs' / 'storage.yaml').write_text(
        'version: 1\ndirectories:\n  uploads: storage/raw\n', encoding='utf-8'
    )
    (root / 'configs' / 'settings.yaml').write_text(
        'secret_key_from_env: true\n', encoding='utf-8'
    )
    item.output.mkdir(parents=True, exist_ok=True)
    return item


def _backup(item: Project, **kwargs):
    options = {
        'database_url': '',
        'roots': ('storage', 'artifacts/reports', 'configs'),
    }
    options.update(kwargs)
    return create_backup(
        item.root, item.output, database_path=item.database, **options
    )


def _rewrite_member(archive: Path, member: str, payload: bytes) -> None:
    items = []
    with zipfile.ZipFile(archive) as source:
        for info in source.infolist():
            items.append((info, source.read(info.filename)))
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as target:
        for info, data in items:
            target.writestr(
                info.filename,
                payload if info.filename == member else data,
            )


def _load_script(name: str):
    path = ROOT / 'scripts' / f'{name}.py'
    spec = importlib.util.spec_from_file_location(f'test_script_{name}', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- #
# Backup
# --------------------------------------------------------------------------- #
def test_backup_creates_verified_archive_with_manifest(project):
    result = _backup(project)

    assert result.archive.exists()
    assert result.archive.name.startswith('railguard_backup_')
    assert result.archive.name.endswith('.zip')

    with zipfile.ZipFile(result.archive) as archive:
        names = set(archive.namelist())
    assert 'manifest.json' in names
    assert 'database/railguard.db' in names
    assert 'storage/raw/railway.csv' in names
    assert 'artifacts/reports/report.json' in names
    assert 'configs/storage.yaml' in names

    manifest = result.manifest
    assert manifest['provider'] == {
        'backend': 'sqlite', 'mechanism': 'sqlite-backup-api'
    }
    assert manifest['database']['verification']['integrity_check'] == 'ok'
    assert manifest['database']['verification']['row_counts']['datasets'] == 1
    assert manifest['database']['verification']['row_counts']['jobs'] == 1
    assert len(manifest['database']['sha256']) == 64
    assert manifest['database']['sha256'] == next(
        entry['sha256'] for entry in manifest['files']
        if entry['path'] == 'database/railguard.db'
    )

    with zipfile.ZipFile(result.archive) as archive:
        assert archive.testzip() is None


def test_manifest_hashes_match_archive_members(project):
    result = _backup(project)

    with zipfile.ZipFile(result.archive) as archive:
        for entry in result.manifest['files']:
            payload = archive.read(entry['path'])
            assert len(payload) == entry['size']
            assert hashlib.sha256(payload).hexdigest() == entry['sha256']


def test_backup_snapshot_includes_wal_committed_rows(project):
    connection = sqlite3.connect(project.database)
    try:
        assert connection.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        connection.execute(
            "INSERT INTO datasets (id, name, original_filename, stored_filename,"
            " raw_path, created_at, updated_at)"
            " VALUES ('cccccccccccccccccccccccccccccccc', 'second', 'second.csv',"
            " 'second.csv', 'storage/raw/second.csv',"
            " '2026-01-02T00:00:00+00:00', '2026-01-02T00:00:00+00:00')"
        )
        connection.commit()

        assert (project.database.parent / 'railguard.db-wal').exists()
        result = _backup(project)
    finally:
        connection.close()

    counts = result.manifest['database']['verification']['row_counts']
    assert counts['datasets'] == 2

    with zipfile.ZipFile(result.archive) as archive:
        names = archive.namelist()
    assert not any(name.endswith(('-wal', '-shm')) for name in names)


def test_backup_excludes_secrets_and_caches(project):
    configs = project.root / 'configs'
    (configs / '.env').write_text('DATABASE_URL=postgres://user:pw@host/db\n')  # pragma: allowlist secret
    (configs / 'credentials.json').write_text('{"token": "abc"}\n')
    (configs / 'private.key').write_text('-----BEGIN PRIVATE KEY-----\n')  # pragma: allowlist secret
    (configs / 'app.yaml').write_text(
        'database_password: supersecretvalue12345678\n'  # pragma: allowlist secret
    )
    cache = project.root / 'storage' / 'raw' / '__pycache__'
    cache.mkdir()
    (cache / 'x.pyc').write_bytes(b'\x00\x01')
    (project.root / '.env').write_text('SECRET=value\n')

    result = _backup(project)

    with zipfile.ZipFile(result.archive) as archive:
        names = set(archive.namelist())
    for forbidden in (
        'configs/.env', 'configs/credentials.json', 'configs/private.key',
        'configs/app.yaml', '.env',
    ):
        assert forbidden not in names
    assert not any('__pycache__' in name for name in names)

    reasons = {item['path']: item['reason'] for item in result.manifest['excluded']}
    assert reasons['configs/.env'] == 'secret_filename'
    assert reasons['configs/credentials.json'] == 'secret_filename'
    assert reasons['configs/private.key'] == 'secret_filename'
    assert reasons['configs/app.yaml'] == 'secret_content'

    # A configuration key mentioning "secret" is not itself a credential.
    assert 'configs/settings.yaml' in names


def test_backup_skips_a_symlinked_backup_root(project):
    outside = project.root / 'outside-storage'
    outside.mkdir()
    (outside / 'unrelated.csv').write_text('secret,data\n1,2\n', encoding='utf-8')
    link = project.root / 'storage-link'
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks are not permitted on this host')

    result = create_backup(
        project.root,
        project.output,
        database_path=project.database,
        database_url='',
        roots=('storage-link', 'configs'),
    )
    with zipfile.ZipFile(result.archive) as archive:
        names = set(archive.namelist())
    assert not any(name.startswith('storage-link') for name in names)
    reasons = {item['path']: item['reason'] for item in result.manifest['excluded']}
    assert reasons['storage-link'] == 'symlink_root'


def test_backup_never_zips_a_database_found_under_storage(project):
    stray = project.root / 'storage' / 'raw' / 'railguard.db'
    stray.write_bytes(b'not really a database')

    result = _backup(project)

    with zipfile.ZipFile(result.archive) as archive:
        assert 'storage/raw/railguard.db' not in archive.namelist()
    reasons = {item['path']: item['reason'] for item in result.manifest['excluded']}
    assert reasons['storage/raw/railguard.db'] == 'excluded_suffix'


def test_backup_output_may_not_live_inside_an_archived_root(project):
    for forbidden in ('storage', 'configs', 'artifacts/reports'):
        with pytest.raises(BackupConfigurationError):
            create_backup(
                project.root,
                project.root / forbidden / 'backups',
                database_path=project.database,
                database_url='',
            )


def test_backup_output_inside_database_directory_is_allowed(project):
    # The database is snapshotted separately, so its parent is not an archived
    # tree and must not block an output directory there.
    output = project.database.parent / 'backups'
    result = create_backup(
        project.root, output, database_path=project.database, database_url=''
    )
    assert result.archive.exists()


def test_backup_refuses_output_that_contains_the_project(project):
    for output in (project.root, project.root.parent):
        with pytest.raises(BackupConfigurationError, match='must not be the project root'):
            create_backup(
                project.root,
                output,
                database_path=project.database,
                database_url='',
            )


def test_backup_names_are_unique_for_the_same_timestamp(project):
    from datetime import datetime, timezone

    stamp = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    first = _backup(project, now=stamp)
    second = _backup(project, now=stamp)

    assert first.archive != second.archive
    assert first.archive.exists() and second.archive.exists()
    assert second.archive.name.endswith('_1.zip')


def test_backup_missing_database_fails_and_leaves_no_archive(project, tmp_path):
    missing = tmp_path / 'nope' / 'railguard.db'
    with pytest.raises(DatabaseVerificationError):
        create_backup(
            project.root, project.output, database_path=missing, database_url=''
        )
    assert list(project.output.iterdir()) == []


def test_backup_records_missing_targets(project):
    result = _backup(
        project, roots=('storage', 'configs', 'does-not-exist')
    )
    assert result.manifest['missing_targets'] == ['does-not-exist']


def test_backup_never_reports_success_after_a_write_failure(project, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError('disk full')

    monkeypatch.setattr('backend.core.backup.archive.zipfile.ZipFile', boom)

    with pytest.raises(OSError):
        _backup(project)
    assert list(project.output.iterdir()) == []


def test_postgres_provider_is_refused(project):
    with pytest.raises(ProviderUnavailableError):
        providers.resolve_provider(database_url='postgresql://user@host/db')
    with pytest.raises(ProviderUnavailableError):
        providers.PostgresBackupProvider()
    with pytest.raises(ProviderUnavailableError):
        create_backup(
            project.root,
            project.output,
            database_path=project.database,
            database_url='postgresql://user@host/db',
        )


# --------------------------------------------------------------------------- #
# Verification
# --------------------------------------------------------------------------- #
def test_verify_archive_accepts_a_fresh_backup(project):
    result = _backup(project)
    manifest = verify_archive(result.archive)
    assert manifest['backup_id'] == result.manifest['backup_id']


def test_verify_archive_detects_corrupt_zip(project):
    result = _backup(project)
    result.archive.write_bytes(b'this is not a zip file')

    with pytest.raises(ArchiveIntegrityError):
        verify_archive(result.archive)


def test_verify_archive_detects_checksum_mismatch(project):
    result = _backup(project)
    member = 'storage/raw/railway.csv'
    original = (project.root / member).read_bytes()
    _rewrite_member(result.archive, member, original[:-1] + b'X')

    with pytest.raises(ArchiveIntegrityError, match='checksum mismatch'):
        verify_archive(result.archive)


def test_verify_archive_detects_unexpected_member(project):
    result = _backup(project)
    with zipfile.ZipFile(result.archive, 'a') as archive:
        archive.writestr('storage/raw/extra.csv', b'extra')

    with pytest.raises(ArchiveIntegrityError, match='member set'):
        verify_archive(result.archive)


def test_verify_archive_rejects_path_traversal(tmp_path):
    archive = tmp_path / 'evil.zip'
    with zipfile.ZipFile(archive, 'w') as handle:
        handle.writestr('manifest.json', '{}')
        handle.writestr('../escape.txt', b'nope')

    with pytest.raises(UnsafeArchiveError):
        verify_archive(archive)


def test_verify_archive_rejects_absolute_member(tmp_path):
    archive = tmp_path / 'evil.zip'
    with zipfile.ZipFile(archive, 'w') as handle:
        handle.writestr('C:/Users/evil.txt', b'nope')

    with pytest.raises(UnsafeArchiveError):
        verify_archive(archive)


def test_manifest_rejects_traversal_in_declared_path(project):
    result = _backup(project)
    manifest = dict(result.manifest)
    forged = json.loads(json.dumps(manifest))
    forged['files'][0]['path'] = '../escape.txt'
    _rewrite_member(
        result.archive, 'manifest.json',
        (json.dumps(forged, sort_keys=True) + '\n').encode(),
    )

    with pytest.raises((UnsafeArchiveError, ArchiveIntegrityError)):
        verify_archive(result.archive)


def test_manifest_rejects_malformed_digest(project):
    result = _backup(project)
    forged = json.loads(json.dumps(result.manifest))
    forged['files'][0]['sha256'] = None
    _rewrite_member(
        result.archive, 'manifest.json',
        (json.dumps(forged, sort_keys=True) + '\n').encode(),
    )

    with pytest.raises(ArchiveIntegrityError):
        verify_archive(result.archive)


# --------------------------------------------------------------------------- #
# Restore
# --------------------------------------------------------------------------- #
def test_restore_round_trip(project):
    result = _backup(project)

    project.storage_file.unlink()
    project.report_file.unlink()
    project.database.unlink()

    restored = restore_backup(project.root, result.archive, force=True)

    assert project.storage_file.read_text() == 'train_id,delay\n1,0\n'
    assert project.report_file.read_text() == '{"report": true}\n'
    assert restored.database_restored == 'database/railguard.db'
    connection = sqlite3.connect(project.database)
    try:
        assert connection.execute('SELECT COUNT(*) FROM datasets').fetchone()[0] == 1
        assert connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally:
        connection.close()
    assert restored.conflicts


def test_restore_conflict_requires_explicit_confirmation(project):
    result = _backup(project)
    project.storage_file.write_text('operator edited this\n', encoding='utf-8')

    with pytest.raises(RestoreConflictError):
        restore_backup(project.root, result.archive)

    assert project.storage_file.read_text() == 'operator edited this\n'


def test_restore_dry_run_writes_nothing(project):
    result = _backup(project)
    project.storage_file.write_text('keep me\n', encoding='utf-8')

    outcome = restore_backup(project.root, result.archive, dry_run=True)

    assert outcome.dry_run is True
    assert 'storage/raw/railway.csv' in outcome.conflicts
    assert project.storage_file.read_text() == 'keep me\n'


def test_restore_rejects_tampered_archive_without_writing(project):
    result = _backup(project)
    project.storage_file.write_text('keep me\n', encoding='utf-8')
    _rewrite_member(
        result.archive, 'storage/raw/railway.csv', b'tampered payload'
    )

    with pytest.raises(ArchiveIntegrityError):
        restore_backup(project.root, result.archive, force=True)
    assert project.storage_file.read_text() == 'keep me\n'


def test_restore_rolls_back_when_a_commit_step_fails(project, monkeypatch):
    result = _backup(project)
    project.storage_file.unlink()
    project.report_file.unlink()
    project.database.unlink()

    real = restore_module.shutil
    calls = {'count': 0}

    def flaky_copyfile(source, target):
        calls['count'] += 1
        if calls['count'] >= 2:
            raise OSError('simulated disk failure')
        return real.copyfile(source, target)

    monkeypatch.setattr(
        restore_module,
        'shutil',
        types.SimpleNamespace(
            copyfile=flaky_copyfile,
            copyfileobj=real.copyfileobj,
            rmtree=real.rmtree,
        ),
    )

    with pytest.raises(RestoreError):
        restore_backup(project.root, result.archive, force=True)

    assert not project.storage_file.exists()
    assert not project.report_file.exists()
    assert not project.database.exists()


def test_failed_restore_restores_original_files(project, monkeypatch):
    result = _backup(project)
    original_report = project.report_file.read_text()
    original_storage = project.storage_file.read_text()

    real = restore_module.shutil
    calls = {'count': 0}

    def flaky_copyfile(source, target):
        calls['count'] += 1
        if calls['count'] >= 2:
            raise OSError('simulated disk failure')
        return real.copyfile(source, target)

    monkeypatch.setattr(
        restore_module,
        'shutil',
        types.SimpleNamespace(
            copyfile=flaky_copyfile,
            copyfileobj=real.copyfileobj,
            rmtree=real.rmtree,
        ),
    )

    with pytest.raises(RestoreError):
        restore_backup(project.root, result.archive, force=True)

    assert project.report_file.read_text() == original_report
    assert project.storage_file.read_text() == original_storage



def test_restore_rejects_bare_root_member_name(project):
    result = _backup(project)
    manifest = json.loads(json.dumps(result.manifest))
    payload = b'PWNED\n'
    # Drop a real file entry and replace with bare-root "configs".
    manifest['files'] = [f for f in manifest['files'] if f['path'] != 'configs/storage.yaml']
    manifest['files'].append({
        'path': 'configs',
        'size': len(payload),
        'sha256': hashlib.sha256(payload).hexdigest(),
    })
    manifest['files'].sort(key=lambda item: item['path'])
    manifest['totals'] = {
        'files': len(manifest['files']),
        'bytes': sum(item['size'] for item in manifest['files']),
    }
    with zipfile.ZipFile(result.archive) as source:
        members = {i.filename: source.read(i.filename) for i in source.infolist() if not i.is_dir()}
    with zipfile.ZipFile(result.archive, 'w', zipfile.ZIP_DEFLATED) as target:
        for name, data in members.items():
            if name in ('configs/storage.yaml', 'manifest.json'):
                continue
            target.writestr(name, data)
        target.writestr('configs', payload)
        target.writestr('manifest.json', json.dumps(manifest, sort_keys=True) + '\n')

    before = {p.name for p in (project.root / 'configs').iterdir()}
    with pytest.raises(UnsafeArchiveError):
        restore_backup(project.root, result.archive, force=True)
    configs = project.root / 'configs'
    assert configs.is_dir()
    assert {p.name for p in configs.iterdir()} == before



def test_safe_relative_path_rejects_all_bare_roots():
    from backend.core.backup.manifest import safe_relative_path
    for name in ('database', 'storage', 'artifacts', 'configs'):
        with pytest.raises(UnsafeArchiveError):
            safe_relative_path(name)

def test_restore_rejects_file_over_existing_directory(project):
    result = _backup(project)
    target = project.root / 'storage' / 'raw' / 'railway.csv'
    target.unlink()
    target.mkdir()  # type conflict: archive has a file here

    with pytest.raises(RestoreConflictError, match='directory'):
        restore_backup(project.root, result.archive, force=True)
    assert target.is_dir()
    assert list(target.iterdir()) == []


@pytest.mark.parametrize('bare', ['configs', 'storage', 'artifacts', 'database'])
def test_restore_rejects_every_bare_root_without_touching_directories(project, bare):
    result = _backup(project)
    manifest = json.loads(json.dumps(result.manifest))
    payload = b'PWNED\n'
    manifest['files'].append({
        'path': bare,
        'size': len(payload),
        'sha256': hashlib.sha256(payload).hexdigest(),
    })
    manifest['files'].sort(key=lambda item: item['path'])
    manifest['totals'] = {
        'files': len(manifest['files']),
        'bytes': sum(item['size'] for item in manifest['files']),
    }
    with zipfile.ZipFile(result.archive) as source:
        members = [
            (info.filename, source.read(info.filename))
            for info in source.infolist()
            if not info.is_dir()
        ]
    with zipfile.ZipFile(result.archive, 'w', zipfile.ZIP_DEFLATED) as target:
        for name, data in members:
            if name == 'manifest.json':
                continue
            target.writestr(name, data)
        target.writestr(bare, payload)
        target.writestr('manifest.json', json.dumps(manifest, sort_keys=True) + '\n')

    root = project.root / bare
    before = sorted(
        (path.relative_to(root).as_posix(), path.is_dir())
        for path in root.rglob('*')
    )
    with pytest.raises(UnsafeArchiveError):
        restore_backup(project.root, result.archive, force=True)
    assert root.is_dir()
    after = sorted(
        (path.relative_to(root).as_posix(), path.is_dir())
        for path in root.rglob('*')
    )
    assert after == before


def test_restore_rejects_parent_that_is_not_a_directory(project):
    nested = project.root / 'artifacts' / 'reports' / 'nested'
    nested.mkdir()
    (nested / 'data.json').write_text('{"ok": true}\n', encoding='utf-8')
    result = _backup(project)

    for child in nested.iterdir():
        child.unlink()
    nested.rmdir()
    nested.write_text('not a directory\n', encoding='utf-8')

    with pytest.raises(RestoreConflictError, match='parent is not a directory'):
        restore_backup(project.root, result.archive, force=True)
    assert nested.is_file()
    assert nested.read_text(encoding='utf-8') == 'not a directory\n'


def test_verify_archive_rejects_per_member_size_limit(project):
    result = _backup(project)
    defaults = ArchiveLimits()
    tight = ArchiveLimits(
        max_members=defaults.max_members,
        max_member_bytes=10,
        max_total_bytes=defaults.max_total_bytes,
        max_compression_ratio=defaults.max_compression_ratio,
    )
    with pytest.raises(ArchiveIntegrityError, match='too large'):
        verify_archive(result.archive, limits=tight)


def test_check_archive_limits_rejects_compression_bomb(tmp_path):
    from backend.core.backup.manifest import check_archive_limits

    bomb = tmp_path / 'bomb.zip'
    with zipfile.ZipFile(bomb, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('storage/blob.bin', b'\x00' * (1024 * 1024))
    with zipfile.ZipFile(bomb) as archive:
        infos = archive.infolist()
    with pytest.raises(ArchiveIntegrityError, match='compression ratio'):
        check_archive_limits(infos, ArchiveLimits())


def test_reserve_archive_paths_uses_distinct_names_for_same_timestamp(tmp_path):
    from backend.core.backup.manifest import reserve_archive_paths, utc_now

    stamp = utc_now()
    first_archive, first_partial = reserve_archive_paths(stamp, tmp_path)
    second_archive, second_partial = reserve_archive_paths(stamp, tmp_path)

    assert first_archive != second_archive
    assert first_partial != second_partial
    for path in (first_archive, first_partial, second_archive, second_partial):
        assert path.exists()



def test_restore_rejects_bare_root_database_name(tmp_path):
    root = tmp_path / 'project'
    (root / 'database').mkdir(parents=True)
    (root / 'storage').mkdir(parents=True)
    db = root / 'database' / 'railguard.db'
    _seed_database(db)
    archive = tmp_path / 'bare-db.zip'
    payload = db.read_bytes()
    manifest = {
        'schema_version': 1,
        'backup_id': 'x',
        'created_at': '2026-01-01T00:00:00Z',
        'tool': {'name': 'railguard-backup', 'version': 1},
        'provider': {'backend': 'sqlite', 'mechanism': 'sqlite-backup-api'},
        'source': {'database': 'database', 'roots': []},
        'database': {
            'path': 'database',
            'size': len(payload),
            'sha256': hashlib.sha256(payload).hexdigest(),
            'verification': {},
        },
        'files': [{
            'path': 'database',
            'size': len(payload),
            'sha256': hashlib.sha256(payload).hexdigest(),
        }],
        'excluded': [],
        'missing_targets': [],
        'totals': {'files': 1, 'bytes': len(payload)},
    }
    with zipfile.ZipFile(archive, 'w') as handle:
        handle.writestr('database', payload)
        handle.writestr('manifest.json', json.dumps(manifest, sort_keys=True))
    with pytest.raises((UnsafeArchiveError, ArchiveIntegrityError)):
        restore_backup(root, archive, force=True)
    assert (root / 'database').is_dir()


def test_verify_archive_rejects_member_count_limit(project):
    result = _backup(project)
    limits = ArchiveLimits.from_env()
    tight = ArchiveLimits(
        max_members=2,
        max_member_bytes=limits.max_member_bytes,
        max_total_bytes=limits.max_total_bytes,
        max_compression_ratio=limits.max_compression_ratio,
    )
    with pytest.raises(ArchiveIntegrityError, match='too many members'):
        verify_archive(result.archive, limits=tight)


def test_verify_archive_rejects_total_size_limit(project):
    result = _backup(project)
    limits = ArchiveLimits.from_env()
    tight = ArchiveLimits(
        max_members=limits.max_members,
        max_member_bytes=limits.max_member_bytes,
        max_total_bytes=10,
        max_compression_ratio=limits.max_compression_ratio,
    )
    with pytest.raises(ArchiveIntegrityError, match='too many bytes|too large'):
        verify_archive(result.archive, limits=tight)


def test_restore_rejects_oversized_member_during_extraction(project):
    # Build a valid-looking archive whose manifest lies about size, then ensure
    # extraction rejects it before writing to the project tree.
    result = _backup(project)
    forged = json.loads(json.dumps(result.manifest))
    target_entry = next(e for e in forged['files'] if e['path'] == 'storage/raw/railway.csv')
    target_entry['size'] = 999999
    target_entry['sha256'] = '0' * 64
    forged['totals']['bytes'] = sum(e['size'] for e in forged['files'])
    _rewrite_member(result.archive, 'manifest.json', (json.dumps(forged, sort_keys=True) + '\n').encode())
    original = project.storage_file.read_text()
    with pytest.raises(ArchiveIntegrityError):
        restore_backup(project.root, result.archive, force=True)
    assert project.storage_file.read_text() == original


def _replace_manifest_member_name(archive: Path, replacement: str) -> None:
    with zipfile.ZipFile(archive) as source:
        members = [
            (info.filename, source.read(info.filename))
            for info in source.infolist()
            if not info.is_dir()
        ]
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as target:
        for name, data in members:
            target.writestr(replacement if name == 'manifest.json' else name, data)


def test_verify_archive_does_not_treat_misnamed_manifest_as_legacy(project):
    result = _backup(project)
    _replace_manifest_member_name(result.archive, './manifest.json')
    with pytest.raises(ArchiveIntegrityError) as info:
        verify_archive(result.archive)
    assert not isinstance(info.value, LegacyArchiveError)


def test_legacy_downgrade_not_triggered_for_misnamed_manifest(project):
    result = _backup(project)
    _replace_manifest_member_name(result.archive, './manifest.json')
    original = project.storage_file.read_text(encoding='utf-8')
    with pytest.raises(ArchiveIntegrityError) as info:
        restore_backup(
            project.root, result.archive, force=True, allow_unverified_legacy=True
        )
    assert not isinstance(info.value, LegacyArchiveError)
    assert project.storage_file.read_text(encoding='utf-8') == original


def test_legacy_downgrade_not_triggered_for_malformed_modern_manifest(project):
    result = _backup(project)
    _rewrite_member(result.archive, 'manifest.json', b'{not json')
    with pytest.raises(ArchiveIntegrityError):
        restore_backup(project.root, result.archive, force=True, allow_unverified_legacy=True)


def test_legacy_downgrade_not_triggered_for_tampered_modern_manifest(project):
    result = _backup(project)
    forged = json.loads(json.dumps(result.manifest))
    forged['files'][0]['sha256'] = '0' * 64
    _rewrite_member(result.archive, 'manifest.json', (json.dumps(forged, sort_keys=True) + '\n').encode())
    with pytest.raises(ArchiveIntegrityError):
        restore_backup(project.root, result.archive, force=True, allow_unverified_legacy=True)


def test_legacy_archive_with_backslash_paths_is_restored(project, tmp_path):
    legacy = tmp_path / 'legacy.zip'
    with zipfile.ZipFile(legacy, 'w') as handle:
        handle.write(project.database, 'database/railguard.db')
        handle.writestr('storage\\raw\\railway.csv', b'train_id,delay\n1,0\n')
    restored = restore_backup(project.root, legacy, force=True, allow_unverified_legacy=True)
    assert restored.legacy is True
    assert project.storage_file.read_text() == 'train_id,delay\n1,0\n'


def test_secret_content_scan_does_not_exclude_runtime_report(project):
    report = project.root / 'artifacts' / 'reports' / 'report.json'
    report.write_text('{"token":"this looks like token: abcdefghijklmnopqrst"}\n')
    result = _backup(project)
    with zipfile.ZipFile(result.archive) as archive:
        names = set(archive.namelist())
    assert 'artifacts/reports/report.json' in names


def test_secret_content_scan_does_not_exclude_runtime_yaml_dataset(project):
    dataset = project.root / 'storage' / 'raw' / 'dataset.yaml'
    dataset.write_text('metadata:\n  token: abcdefghijklmnopqrstuvwx\n')
    result = _backup(project)
    with zipfile.ZipFile(result.archive) as archive:
        names = set(archive.namelist())
    assert 'storage/raw/dataset.yaml' in names
    reasons = {item['path']: item['reason'] for item in result.manifest['excluded']}
    assert 'storage/raw/dataset.yaml' not in reasons


def test_backup_cli_reports_excluded_paths(project, monkeypatch, capsys):
    (project.root / 'configs' / '.env').write_text('DATABASE_URL=postgres://u:p@h/db\n')
    module = _load_script('backup_storage')
    monkeypatch.setattr(module, 'ROOT', project.root)
    code = module.main([
        '--database', str(project.database), '--database-url', '',
        '--output-dir', str(project.output),
    ])
    captured = capsys.readouterr()
    assert code == 0
    # .env is inside an archived root (configs) so the exclusion is reported.
    assert 'configs/.env [secret_filename]' in captured.out
    assert 'postgres://u:p@h/db' not in (captured.out + captured.err)


def test_restore_reports_rollback_failure(project, monkeypatch):
    result = _backup(project)
    real_shutil = restore_module.shutil
    real_os = restore_module.os
    calls = {'count': 0}

    def flaky_copyfile(source, target):
        calls['count'] += 1
        if calls['count'] >= 2:
            raise OSError('simulated disk failure')
        return real_shutil.copyfile(source, target)

    def flaky_replace(src, dst):
        # Moving originals *into* the rollback dir is fine; moving them *back*
        # fails, so the rollback cannot complete.
        if 'railguard-rollback-' in str(src):
            raise OSError('rollback replace failed')
        return real_os.replace(src, dst)

    monkeypatch.setattr(
        restore_module,
        'shutil',
        types.SimpleNamespace(
            copyfile=flaky_copyfile,
            copyfileobj=real_shutil.copyfileobj,
            rmtree=real_shutil.rmtree,
        ),
    )
    monkeypatch.setattr(
        restore_module,
        'os',
        types.SimpleNamespace(
            replace=flaky_replace,
            fsync=real_os.fsync,
            unlink=real_os.unlink,
            close=real_os.close,
        ),
    )
    with pytest.raises(RestoreError, match='rollback also failed'):
        restore_backup(project.root, result.archive, force=True)


def test_backup_output_allowed_when_database_is_at_repo_root(project):
    # database outside archived roots must not block an output dir in the repo root
    root_db = project.root / 'railguard.db'
    _seed_database(root_db)
    output = project.root / 'backups-local'
    result = create_backup(project.root, output, database_path=root_db, database_url='',
                           roots=('storage', 'configs'))
    assert result.archive.exists()
    with zipfile.ZipFile(result.archive) as archive:
        assert 'railguard.db' in archive.namelist()


def test_restore_removes_stale_sqlite_sidecars(project):
    result = _backup(project)
    project.database.unlink()
    stale_wal = project.database.with_name(project.database.name + '-wal')
    stale_shm = project.database.with_name(project.database.name + '-shm')
    stale_wal.write_bytes(b'stale wal')
    stale_shm.write_bytes(b'stale shm')

    restored = restore_backup(project.root, result.archive, force=True)

    assert not stale_wal.exists()
    assert not stale_shm.exists()
    assert set(restored.removed_sidecars) == {
        project.database.name + '-wal', project.database.name + '-shm'
    }
    connection = sqlite3.connect(project.database)
    try:
        assert connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally:
        connection.close()


def test_restore_refuses_legacy_archive_without_opt_in(project, tmp_path):
    legacy = tmp_path / 'legacy.zip'
    with zipfile.ZipFile(legacy, 'w') as handle:
        handle.write(project.database, 'database/railguard.db')
        handle.write(project.storage_file, 'storage/raw/railway.csv')

    with pytest.raises(ArchiveIntegrityError):
        restore_backup(project.root, legacy, force=True)

    restored = restore_backup(
        project.root, legacy, force=True, allow_unverified_legacy=True
    )
    assert restored.legacy is True
    assert restored.file_count == 2


def test_restore_missing_archive_is_rejected(project, tmp_path):
    with pytest.raises(RestoreError):
        restore_backup(project.root, tmp_path / 'absent.zip', force=True)


# --------------------------------------------------------------------------- #
# CLI wrappers
# --------------------------------------------------------------------------- #
def test_backup_cli_refuses_postgres_url(project, capsys):
    module = _load_script('backup_storage')
    code = module.main([
        '--database', str(project.database),
        '--database-url', 'postgresql://user:secret@host/db',  # pragma: allowlist secret
        '--output-dir', str(project.output),
    ])
    captured = capsys.readouterr()

    assert code == 1
    assert 'Backup failed' in captured.err
    assert 'secret' not in (captured.out + captured.err)
    assert list(project.output.iterdir()) == []


def test_backup_cli_reports_success_and_returns_zero(project, capsys):
    module = _load_script('backup_storage')
    code = module.main([
        '--database', str(project.database), '--database-url', '',
        '--output-dir', str(project.output),
    ])
    captured = capsys.readouterr()

    assert code == 0
    assert 'Backup complete' in captured.out
    assert 'Archive verified' in captured.out
    assert 'DATABASE_URL' not in captured.out + captured.err
    assert len(list(project.output.glob('railguard_backup_*.zip'))) == 1


def test_backup_cli_fails_without_a_database(project, tmp_path, capsys):
    module = _load_script('backup_storage')
    code = module.main([
        '--database', str(tmp_path / 'missing.db'), '--database-url', '',
        '--output-dir', str(project.output),
    ])
    captured = capsys.readouterr()

    assert code == 1
    assert 'Backup failed' in captured.err
    assert 'Backup complete' not in captured.out


def test_restore_cli_restores_and_returns_zero(project, monkeypatch, capsys):
    result = _backup(project)
    project.storage_file.unlink()

    module = _load_script('restore_storage')
    monkeypatch.setattr(module, 'ROOT', project.root)
    code = module.main([str(result.archive), '--force'])
    captured = capsys.readouterr()

    assert code == 0
    assert 'Restored' in captured.out
    assert project.storage_file.exists()


def test_restore_cli_dry_run_reports_conflicts(project, monkeypatch, capsys):
    result = _backup(project)

    module = _load_script('restore_storage')
    monkeypatch.setattr(module, 'ROOT', project.root)
    code = module.main([str(result.archive), '--dry-run'])
    captured = capsys.readouterr()

    assert code == 0
    assert 'Dry run' in captured.out
    assert 'Would overwrite' in captured.out


def test_restore_cli_refuses_conflict_without_force(project, monkeypatch, capsys):
    result = _backup(project)

    module = _load_script('restore_storage')
    monkeypatch.setattr(module, 'ROOT', project.root)
    code = module.main([str(result.archive)])
    captured = capsys.readouterr()

    assert code == 1
    assert 'Restore failed' in captured.err


def test_backup_is_deterministic_for_unchanged_sources(project):
    first = _backup(project)
    second = _backup(project)

    first_hashes = {item['path']: item['sha256'] for item in first.manifest['files']}
    second_hashes = {item['path']: item['sha256'] for item in second.manifest['files']}
    assert first_hashes == second_hashes
