"""Phase 2.3 M2 transactional import and ``--verify-only`` tests.

The source side is a real throwaway SQLite database created with the project
schema. The PostgreSQL target is an in-memory fake that implements exactly the
SQL the importer and verifier issue (counts, truncate, insert, ordered select),
so these tests prove the transaction, rollback, idempotency and read-only
contract without a server. The preflight is stubbed with a deterministic report
whose source SHA-256 is the real file hash; M1 already tests the preflight in
depth. The real end-to-end path is covered by the optional integration test.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest

from backend.core.db.sqlite_adapter import SQLiteAdapter
from backend.core.migration import cli as cli_module
from backend.core.migration import importer as importer_module
from backend.core.migration.contract import IMPORT_ORDER
from backend.core.migration.findings import (
    ERROR,
    REPAIRABLE,
    WARNING,
    Finding,
)
from backend.core.migration.importer import run_import, run_verify
from backend.core.migration.preflight import CHECK_NAMES, PreflightReport

SAFE_URL = 'postgresql://railguard:secret@127.0.0.1:5432/railguard_test'  # pragma: allowlist secret
SOURCE_TABLES = set(IMPORT_ORDER)


# --------------------------------------------------------------------------- #
# Source fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture()
def adapter():
    return SQLiteAdapter()


def _new_id() -> str:
    # 32-hex ids keep the comparison order identical between SQLite and
    # PostgreSQL text ordering.
    return uuid.uuid4().hex


def _insert_dataset(adapter, db_path, **overrides):
    data = {
        'id': _new_id(),
        'name': 'Sample',
        'original_filename': 'sample.csv',
        'stored_filename': 'stored.csv',
        'raw_path': 'raw/sample.csv',
        'created_at': '2024-01-01T00:00:00+00:00',
        'updated_at': '2024-01-01T00:00:00+00:00',
    }
    data.update(overrides)
    adapter.insert_row('datasets', data, db_path)
    return data['id']


def _insert_job(adapter, db_path, dataset_id, **overrides):
    data = {
        'id': _new_id(),
        'dataset_id': dataset_id,
        'created_at': '2024-01-01T00:00:00+00:00',
        'status': 'completed',
    }
    data.update(overrides)
    adapter.insert_row('jobs', data, db_path)
    return data['id']


def _insert_profile(adapter, db_path, dataset_id, **overrides):
    data = {
        'id': _new_id(),
        'dataset_id': dataset_id,
        'generated_at': '2024-01-01T00:00:00+00:00',
    }
    data.update(overrides)
    adapter.insert_row('dataset_profiles', data, db_path)
    return data['id']


def _insert_rule(adapter, db_path, **overrides):
    data = {
        'id': _new_id(),
        'rule_key': f'rule.{_new_id()}',
        'name': 'Rule',
        'dimension': 'completeness',
        'rule_type': 'row_count_min',
        'created_at': '2024-01-01T00:00:00+00:00',
        'updated_at': '2024-01-01T00:00:00+00:00',
    }
    data.update(overrides)
    adapter.insert_row('quality_rules', data, db_path)
    return data['id']


def _insert_evaluation(adapter, db_path, dataset_id, **overrides):
    data = {
        'id': _new_id(),
        'dataset_id': dataset_id,
        'created_at': '2024-01-01T00:00:00+00:00',
    }
    data.update(overrides)
    adapter.insert_row('rule_evaluations', data, db_path)
    return data['id']


def _insert_anomaly(adapter, db_path, dataset_id, **overrides):
    data = {
        'id': _new_id(),
        'dataset_id': dataset_id,
        'created_at': '2024-01-01T00:00:00+00:00',
    }
    data.update(overrides)
    adapter.insert_row('anomaly_runs', data, db_path)
    return data['id']


def _insert_report(adapter, db_path, dataset_id, **overrides):
    data = {
        'id': _new_id(),
        'dataset_id': dataset_id,
        'path': 'reports/report.json',
        'created_at': '2024-01-01T00:00:00+00:00',
    }
    data.update(overrides)
    adapter.insert_row('reports', data, db_path)
    return data['id']


def _clean_database(adapter, tmp_path):
    path = tmp_path / 'source.db'
    adapter.initialise(path)
    dataset_id = _insert_dataset(adapter, path)
    job_id = _insert_job(adapter, path, dataset_id)
    _insert_profile(adapter, path, dataset_id)
    _insert_rule(adapter, path)
    _insert_evaluation(adapter, path, dataset_id)
    _insert_anomaly(adapter, path, dataset_id)
    _insert_report(adapter, path, dataset_id, job_id=job_id)
    return path


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# Fake PostgreSQL target with a shared in-memory store
# --------------------------------------------------------------------------- #
class _Cursor:
    def __init__(self, rows):
        self._rows = list(rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class _Store:
    def __init__(self):
        self.tables = {table: [] for table in IMPORT_ORDER}
        self.fail_on = None
        self.transactions_committed = 0

    def snapshot(self):
        return {
            table: [dict(row) for row in rows]
            for table, rows in self.tables.items()
        }

    def restore(self, snapshot):
        self.tables = snapshot

    def connect(self, *, read_only=False):
        return _FakeConnection(self, read_only=read_only)


class _InsertCursor:
    """The cursor half of the psycopg 3 ``executemany`` contract."""

    def __init__(self, connection):
        self._connection = connection

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def executemany(self, sql, rows):
        self._connection.executemany(sql, rows)


class _FakeConnection:
    def __init__(self, store, *, read_only=False):
        self.store = store
        self.read_only = read_only
        self.closed = False
        self.commits = 0
        self.commits_after_rollback = 0
        self.statements = []

    # -- helpers -------------------------------------------------------- #
    def cursor(self):
        return _InsertCursor(self)

    @staticmethod
    def _table_columns(sql):
        match = re.match(
            r'INSERT INTO "([^"]+)" \((.+?)\) VALUES', sql, re.IGNORECASE
        )
        assert match, sql
        columns = [
            column.strip().strip('"')
            for column in match.group(2).split(',')
        ]
        return match.group(1), columns

    def _select(self, sql):
        match = re.match(
            r'SELECT (.+?) FROM "([^"]+)" ORDER BY "id"$',
            sql,
            re.IGNORECASE,
        )
        if not match:
            return None
        columns = [
            column.strip().strip('"')
            for column in match.group(1).split(',')
        ]
        table = match.group(2)
        rows = sorted(
            self.store.tables[table], key=lambda row: row.get('id') or ''
        )
        return _Cursor([{column: row.get(column) for column in columns}
                        for row in rows])

    # -- connection contract ------------------------------------------- #
    def execute(self, sql, params=None):
        normalized = ' '.join(sql.split())
        self.statements.append(normalized)
        upper = normalized.upper()
        if upper.startswith('SHOW TRANSACTION_READ_ONLY'):
            mode = 'on' if self.read_only else 'off'
            return _Cursor([{'transaction_read_only': mode}])
        if 'PG_ADVISORY_XACT_LOCK' in upper:
            return _Cursor([])
        if upper.startswith('TRUNCATE TABLE'):
            for table in IMPORT_ORDER:
                self.store.tables[table] = []
            return _Cursor([])
        if upper.startswith('SELECT COUNT(*) AS COUNT FROM'):
            match = re.search(r'FROM "([^"]+)"', normalized)
            assert match, sql
            table = match.group(1)
            return _Cursor([{'count': len(self.store.tables[table])}])
        selected = self._select(normalized)
        if selected is not None:
            return selected
        raise AssertionError(f'unexpected SQL: {sql}')

    def executemany(self, sql, rows):
        normalized = ' '.join(sql.split())
        self.statements.append(normalized)
        table, columns = self._table_columns(normalized)
        if self.store.fail_on == table:
            raise RuntimeError('simulated insert failure')
        for row in rows:
            self.store.tables[table].append(dict(zip(columns, row)))

    @contextmanager
    def transaction(self):
        snapshot = self.store.snapshot()
        try:
            yield
        except BaseException:
            self.store.restore(snapshot)
            raise
        else:
            self.commits += 1
            self.store.transactions_committed += 1

    def rollback(self):
        # Called by the importer to close the implicit inspection transaction.
        self.commits_after_rollback += 1

    def close(self):
        self.closed = True


def _install_preflight(monkeypatch, source_path, findings=()):
    """Replace the preflight with a report anchored to the real source hash."""
    digest = _hash(source_path)
    row_counts = {table: 1 for table in IMPORT_ORDER}
    report = PreflightReport(
        source={
            'path': str(source_path),
            'sha256': digest,
            'sha256_after': digest,
            'unchanged': True,
            'size_bytes': Path(source_path).stat().st_size,
            'integrity_check': 'ok',
            'foreign_key_violations': 0,
            'sqlite_version': '3.49.1',
            'tables': sorted(SOURCE_TABLES),
            'missing_tables': [],
            'extra_tables': [],
            'row_counts': row_counts,
        },
        target={
            'configured': True,
            'reachable': True,
            'read_only': True,
            'redacted_url': 'postgresql://127.0.0.1:5432/railguard_test',
            'database': 'railguard_test',
            'migration': {'applied': ['0001'], 'current': '0001'},
            'row_counts': {},
        },
        findings=tuple(findings),
        checks=CHECK_NAMES,
        migration={
            'import_order': list(IMPORT_ORDER),
            'postgres_migration_version': '0001',
        },
    )

    def fake_preflight(source, database_url='', workspace=None,
                       connect_target=None):
        assert Path(source) == Path(source_path)
        return report

    monkeypatch.setattr(importer_module, 'run_preflight', fake_preflight)
    return report


def _codes(report, severity=None):
    findings = report.findings
    if severity is not None:
        findings = tuple(f for f in findings if f.severity == severity)
    return {finding.code for finding in findings}


# --------------------------------------------------------------------------- #
# Import
# --------------------------------------------------------------------------- #
def test_import_commits_and_verifies(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    before = _hash(source)
    _install_preflight(monkeypatch, source)
    store = _Store()
    write = store.connect()

    report = run_import(
        source, SAFE_URL, connect=lambda url: write
    )

    assert report.verdict == 'PASS'
    assert report.errors == ()
    assert report.operation['status'] == 'committed'
    assert report.operation['committed'] is True
    assert report.operation['rolled_back'] is False
    assert report.operation['post_commit_verified'] is True
    assert report.verification['matched'] is True
    assert report.verification['summary']['matched'] == len(IMPORT_ORDER)
    assert report.operation['rows_inserted'] == {t: 1 for t in IMPORT_ORDER}
    assert report.operation['rows_inserted_total'] == len(IMPORT_ORDER)
    assert write.commits == 1
    assert write.closed is True
    # The source snapshot path never mutates the original file.
    assert _hash(source) == before
    assert report.source['sha256'] == before
    assert report.source['unchanged'] is True
    # The import runs in a top-level transaction, not a nested savepoint.
    assert write.commits_after_rollback == 1


def test_reimport_is_an_idempotent_noop(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()

    first = run_import(source, SAFE_URL, connect=lambda url: store.connect())
    assert first.operation['status'] == 'committed'
    snapshot = store.snapshot()

    second = run_import(source, SAFE_URL, connect=lambda url: store.connect())

    assert second.verdict == 'PASS'
    assert second.operation['status'] == 'already-current'
    assert second.operation['already_current'] is True
    assert second.operation['committed'] is False
    assert second.operation['rows_inserted'] == {}
    assert 'IMP-ALREADY-CURRENT' in _codes(second, WARNING)
    assert store.snapshot() == snapshot


def test_reimport_refuses_drifted_target(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()
    run_import(source, SAFE_URL, connect=lambda url: store.connect())

    store.tables['datasets'][0]['name'] = 'drifted'
    commits_before = store.transactions_committed

    report = run_import(source, SAFE_URL, connect=lambda url: store.connect())

    assert report.verdict == 'FAIL'
    assert report.operation['status'] == 'not-attempted'
    assert report.operation['committed'] is False
    assert 'IMP-TARGET-CONFLICT' in _codes(report, ERROR)
    assert store.transactions_committed == commits_before


def test_truncate_target_replaces_drifted_data(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()
    run_import(source, SAFE_URL, connect=lambda url: store.connect())
    source_dataset_id = store.tables['datasets'][0]['id']
    source_report_id = store.tables['reports'][0]['id']
    store.tables['datasets'][0]['name'] = 'drifted'
    store.tables['reports'].append({'id': 'f' * 32})

    report = run_import(
        source, SAFE_URL, truncate_target=True,
        connect=lambda url: store.connect(),
    )

    assert report.verdict == 'PASS'
    assert report.operation['status'] == 'committed'
    assert report.operation['truncated'] is True
    assert report.verification['matched'] is True
    assert [row['id'] for row in store.tables['datasets']] == [
        source_dataset_id
    ]
    assert store.tables['datasets'][0]['name'] == 'Sample'
    assert [row['id'] for row in store.tables['reports']] == [
        source_report_id
    ]


def test_import_rolls_back_the_whole_transaction(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()
    store.fail_on = 'quality_rules'
    write = store.connect()

    report = run_import(source, SAFE_URL, connect=lambda url: write)

    assert report.verdict == 'FAIL'
    assert report.operation['status'] == 'failed'
    assert report.operation['committed'] is False
    assert report.operation['rolled_back'] is True
    assert 'IMP-FAILED' in _codes(report, ERROR)
    assert store.snapshot() == {table: [] for table in IMPORT_ORDER}
    assert write.commits == 0


def test_import_requires_explicit_repair(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    adapter.execute(
        'UPDATE datasets SET cleaned_path = ?', ('',), source
    )
    finding = Finding(
        'VALUE-EMPTY-PATH',
        REPAIRABLE,
        'datasets.cleaned_path is an empty string',
        table='datasets',
        column='cleaned_path',
    )
    _install_preflight(monkeypatch, source, findings=[finding])

    refused = run_import(
        source, SAFE_URL, connect=lambda url: _Store().connect()
    )
    assert refused.verdict == 'FAIL'
    assert refused.operation['status'] == 'not-attempted'
    assert 'IMP-REPAIR-FLAG-REQUIRED' in _codes(refused, ERROR)
    assert refused.operation['repairs_accepted'] == 0

    store = _Store()
    repaired = run_import(
        source, SAFE_URL, repair=True,
        connect=lambda url: store.connect(),
    )
    assert repaired.verdict == 'PASS'
    assert repaired.operation['status'] == 'committed'
    assert repaired.operation['repairs_accepted'] == 1
    assert store.tables['datasets'][0]['cleaned_path'] is None


# --------------------------------------------------------------------------- #
# Verify-only
# --------------------------------------------------------------------------- #
def test_verify_only_matches_an_imported_target(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()
    run_import(source, SAFE_URL, connect=lambda url: store.connect())
    read = store.connect(read_only=True)

    report = run_verify(source, SAFE_URL, connect=lambda url: read)

    assert report.verdict == 'PASS'
    assert report.operation['status'] == 'verified'
    assert report.verification['matched'] is True
    assert read.closed is True
    assert read.read_only is True
    created = {
        statement.split()[0].upper() for statement in read.statements
    }
    assert created <= {'SELECT', 'SHOW'}
    assert not any(
        statement.upper().startswith(('INSERT', 'TRUNCATE', 'UPDATE',
                                       'DELETE'))
        for statement in read.statements
    )


def test_verify_only_reports_a_drifted_target(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()
    run_import(source, SAFE_URL, connect=lambda url: store.connect())
    store.tables['jobs'][0]['status'] = 'failed'

    report = run_verify(
        source, SAFE_URL, connect=lambda url: store.connect(read_only=True)
    )

    assert report.verdict == 'FAIL'
    assert report.operation['status'] == 'mismatch'
    assert report.verification['matched'] is False
    assert 'VER-TABLE-MISMATCH' in _codes(report, ERROR)
    assert 'VER-MISMATCH' in _codes(report, ERROR)
    jobs = report.verification['tables']['jobs']
    assert jobs['match'] is False
    assert 'status' in jobs['mismatch']


# --------------------------------------------------------------------------- #
# Safety and CLI
# --------------------------------------------------------------------------- #
def test_import_refuses_unsafe_target_without_leaking_dsn(monkeypatch, adapter,
                                                           tmp_path):
    source = _clean_database(adapter, tmp_path)
    unsafe = 'postgresql://postgres:supersecret@db.example.supabase.co:5432/postgres'  # pragma: allowlist secret

    report = run_import(
        source, unsafe, connect=lambda url: pytest.fail('must not connect')
    )

    assert report.verdict == 'FAIL'
    assert report.operation['status'] == 'not-attempted'
    assert 'IMP-TARGET-UNSAFE' in _codes(report, ERROR)
    dumped = json.dumps(report.to_dict())
    assert 'supersecret' not in dumped  # pragma: allowlist secret
    assert 'postgres:supersecret' not in dumped  # pragma: allowlist secret
    assert unsafe not in dumped


def test_import_requires_an_explicit_target(adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    report = run_import(source, '')
    assert report.verdict == 'FAIL'
    assert 'IMP-TARGET-MISSING' in _codes(report, ERROR)


def test_verify_of_an_empty_target_reports_a_mismatch(monkeypatch, adapter,
                                                     tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()

    report = run_verify(
        source, SAFE_URL, connect=lambda url: store.connect(read_only=True)
    )

    assert report.verdict == 'FAIL'
    assert report.operation['status'] == 'mismatch'
    assert report.verification['summary']['matched'] == 0
    assert 'VER-MISMATCH' in _codes(report, ERROR)


def test_truncate_on_an_empty_target_is_just_a_warning(monkeypatch, adapter,
                                                       tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()

    report = run_import(
        source, SAFE_URL, truncate_target=True,
        connect=lambda url: store.connect(),
    )

    assert report.verdict == 'PASS'
    assert report.operation['truncated'] is False
    assert 'IMP-TRUNCATE-UNNECESSARY' in _codes(report, WARNING)


def test_safety_guard_refuses_poolers_and_unacknowledged_remotes():
    from backend.core.migration.safety import (
        MigrationSafetyError,
        assert_safe_target,
    )

    pooler = 'postgresql://u:p@127.0.0.1:6543/db'
    remote = 'postgresql://u:p@db.internal.example:5432/db'
    supabase = 'postgresql://u:p@project.supabase.co:5432/postgres'

    with pytest.raises(MigrationSafetyError):
        assert_safe_target(pooler)
    with pytest.raises(MigrationSafetyError):
        assert_safe_target(remote)
    with pytest.raises(MigrationSafetyError):
        assert_safe_target(supabase)
    # The same remote target is accepted only with an explicit acknowledgement,
    # and the error/success text never includes the credentials.
    assert assert_safe_target(remote, allow_remote=True) == (
        'postgresql://db.internal.example:5432/db'
    )
    assert assert_safe_target(SAFE_URL) == (
        'postgresql://127.0.0.1:5432/railguard_test'
    )


def test_cli_import_and_verify_modes_are_wired(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()
    seen = {}

    def fake_import(source_path, database_url='', **kwargs):
        seen['import'] = (Path(source_path), database_url, kwargs)
        return run_import(source, database_url,
                          connect=lambda url: store.connect(),
                          **{k: v for k, v in kwargs.items()
                             if k in ('repair', 'truncate_target',
                                      'allow_remote_target')})

    monkeypatch.setattr(cli_module, 'run_import', fake_import)
    out, err = io.StringIO(), io.StringIO()
    json_path = tmp_path / 'import.json'
    code = cli_module.main(
        [
            '--sqlite', str(source),
            '--database-url', SAFE_URL,
            '--json', str(json_path),
        ],
        out=out,
        err=err,
    )

    assert code == cli_module.EXIT_READY
    assert seen['import'][0] == source
    assert seen['import'][1] == SAFE_URL
    assert 'RailGuard SQLite -> PostgreSQL data import' in out.getvalue()
    assert 'COMMITTED' in out.getvalue()
    payload = json.loads(json_path.read_text(encoding='utf-8'))
    assert payload['mode'] == 'import'
    assert payload['summary']['verdict'] == 'PASS'


def test_cli_rejects_truncate_with_verify_only(tmp_path):
    out, err = io.StringIO(), io.StringIO()
    code = cli_module.main(
        [
            '--sqlite', str(tmp_path / 'missing.db'),
            '--database-url', SAFE_URL,
            '--verify-only', '--truncate-target',
        ],
        out=out,
        err=err,
    )
    assert code == cli_module.EXIT_USAGE
    assert '--truncate-target' in err.getvalue()


def test_cli_does_not_print_the_target_dsn(monkeypatch, adapter, tmp_path):
    source = _clean_database(adapter, tmp_path)
    _install_preflight(monkeypatch, source)
    store = _Store()
    run_import(source, SAFE_URL, connect=lambda url: store.connect())

    read = store.connect(read_only=True)
    monkeypatch.setattr(
        importer_module, '_default_read_connect', lambda url: read
    )
    out, err = io.StringIO(), io.StringIO()
    code = cli_module.main(
        [
            '--sqlite', str(source),
            '--database-url', SAFE_URL,
            '--verify-only',
        ],
        out=out,
        err=err,
    )
    combined = out.getvalue() + err.getvalue()
    assert 'secret' not in combined
    assert SAFE_URL not in combined
    assert code == cli_module.EXIT_READY
    assert 'VERIFIED' in out.getvalue()
