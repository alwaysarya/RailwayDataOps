"""Phase 2.3 M1 migration preflight and dry-run tests.

All source databases are throwaway files under ``tmp_path``. The PostgreSQL
target is a scripted fake connection unless ``TEST_POSTGRES_URL`` is set, so the
tests prove the read-only statement contract without touching a real server.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import uuid
from pathlib import Path

import pytest

from backend.core.db.schema import SCHEMA
from backend.core.db.sqlite_adapter import SQLiteAdapter, expected_schema
from backend.core.migration import cli as cli_module
from backend.core.migration.checks import timestamp_status
from backend.core.migration.findings import (
    ERROR,
    REPAIRABLE,
    WARNING,
    Finding,
    FindingCollector,
)
from backend.core.migration.preflight import PreflightReport, run_preflight
from backend.core.migration.target import (
    _EXPECTED_FOREIGN_KEYS,
    check_target,
    expected_postgres_types,
)

EXPECTED_TABLES = {
    'anomaly_runs',
    'dataset_profiles',
    'datasets',
    'jobs',
    'quality_rules',
    'reports',
    'rule_evaluations',
}


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture()
def adapter():
    return SQLiteAdapter()


def _new_id() -> str:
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


def _codes(report, severity=None):
    findings = report.findings
    if severity is not None:
        findings = tuple(f for f in findings if f.severity == severity)
    return {finding.code for finding in findings}


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# Fake PostgreSQL target
# --------------------------------------------------------------------------- #
class _FakeCursor:
    def __init__(self, rows):
        self._rows = list(rows)

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


def _catalog_rows(tables):
    schema = expected_schema()
    types = expected_postgres_types()
    columns = []
    constraints = []
    indexes = []
    for table in tables:
        detail = schema['tables_detail'].get(table)
        if not detail:
            continue
        for column in detail['columns']:
            columns.append({
                'table_name': table,
                'column_name': column['name'],
                'data_type': types[table][column['name']],
                'is_nullable': 'NO' if column['notnull'] else 'YES',
            })
        constraints.append({
            'table_name': table,
            'constraint_name': f'{table}_pkey',
            'constraint_type': 'p',
            'definition': 'PRIMARY KEY (id)',
        })
        for index in detail['indexes']:
            if index['origin'] == 'c':
                indexes.append({
                    'schemaname': 'public',
                    'tablename': table,
                    'indexname': index['name'],
                    'indexdef': f'CREATE INDEX {index["name"]}',
                })
    for table, columns_tuple in (
        ('dataset_profiles', ('dataset_id', 'source')),
        ('quality_rules', ('rule_key',)),
    ):
        constraints.append({
            'table_name': table,
            'constraint_name': f'{table}_unique',
            'constraint_type': 'u',
            'definition': f'UNIQUE ({", ".join(columns_tuple)})',
        })
    for table, source_column, target_table, target_column in (
        _EXPECTED_FOREIGN_KEYS
    ):
        constraints.append({
            'table_name': table,
            'constraint_name': f'{table}_fk',
            'constraint_type': 'f',
            'definition': (
                f'FOREIGN KEY ({source_column}) REFERENCES '
                f'{target_table}({target_column})'
            ),
        })
    return columns, constraints, indexes


class _FakeConnection:
    def __init__(
        self,
        *,
        tables=None,
        versions=('0001',),
        counts=None,
        read_only='on',
        fail=None,
    ):
        self.tables = list(tables if tables is not None else EXPECTED_TABLES)
        self.versions = tuple(versions)
        self.counts = dict(counts or {})
        self.read_only_value = read_only
        self.fail = fail
        self.read_only = None
        self.closed = False
        self.calls = []
        (
            self.column_rows,
            self.constraint_rows,
            self.index_rows,
        ) = _catalog_rows(self.tables)

    def execute(self, sql, params=None):
        normalized = ' '.join(sql.split())
        self.calls.append((normalized, params))
        if self.fail is not None:
            raise self.fail
        upper = normalized.upper()
        if upper.startswith('SHOW TRANSACTION_READ_ONLY'):
            return _FakeCursor([{'transaction_read_only': self.read_only_value}])
        if 'CURRENT_DATABASE()' in upper:
            return _FakeCursor([{
                'database': 'railguard',
                'schema': 'public',
                'version': 'PostgreSQL 16.15',
            }])
        if 'FROM SCHEMA_MIGRATIONS' in upper:
            return _FakeCursor(
                [{'version': version} for version in self.versions]
            )
        if 'INFORMATION_SCHEMA.TABLES' in upper:
            return _FakeCursor(
                [{'table_name': table} for table in sorted(self.tables)]
            )
        if 'INFORMATION_SCHEMA.COLUMNS' in upper:
            return _FakeCursor(self.column_rows)
        if 'PG_CONSTRAINT' in upper:
            return _FakeCursor(self.constraint_rows)
        if 'PG_INDEXES' in upper:
            return _FakeCursor(self.index_rows)
        if upper.startswith('SELECT COUNT(*) AS COUNT FROM'):
            match = re.search(r'FROM "([^"]+)"', sql)
            assert match, sql
            table = match.group(1)
            return _FakeCursor([{'count': self.counts.get(table, 0)}])
        raise AssertionError(f'unexpected SQL: {sql}')

    def close(self):
        self.closed = True


def _fake_factory(connection):
    return lambda url: connection


def _assert_read_only_statements(connection):
    for sql, _params in connection.calls:
        first = sql.split()[0].upper() if sql.split() else ''
        assert first in ('SELECT', 'SHOW'), sql


# --------------------------------------------------------------------------- #
# Source checks
# --------------------------------------------------------------------------- #
def test_clean_source_is_ready_and_unchanged(adapter, tmp_path):
    db_path = _clean_database(adapter, tmp_path)
    before = _hash(db_path)

    report = run_preflight(db_path, database_url='')

    assert _hash(db_path) == before
    assert report.source['sha256'] == before
    assert report.source['sha256_after'] == before
    assert report.source['unchanged'] is True
    assert report.errors == ()
    assert report.verdict == 'READY'
    assert _codes(report, WARNING) == {'TGT-NOT-CONFIGURED'}
    assert report.source['integrity_check'] == 'ok'
    assert report.source['foreign_key_violations'] == 0
    assert set(report.source['tables']) == EXPECTED_TABLES
    assert report.source['row_counts'] == {
        'datasets': 1,
        'jobs': 1,
        'dataset_profiles': 1,
        'quality_rules': 1,
        'rule_evaluations': 1,
        'anomaly_runs': 1,
        'reports': 1,
    }


def test_expected_schema_matches_the_audited_baseline():
    schema = expected_schema()
    assert set(schema['tables']) == EXPECTED_TABLES
    assert len(schema['tables']) == 7
    foreign_keys = [
        foreign_key
        for detail in schema['tables_detail'].values()
        for foreign_key in detail['foreign_keys']
    ]
    explicit_indexes = [
        index
        for detail in schema['tables_detail'].values()
        for index in detail['indexes']
        if index['origin'] == 'c'
    ]
    assert len(foreign_keys) == 4
    assert len(explicit_indexes) == 7
    assert 'idx_datasets_owner_id' in {
        index['name'] for index in explicit_indexes
    }
    assert all(
        foreign_key['table'] == 'datasets' for foreign_key in foreign_keys
    )
    assert schema['tables_detail']['reports']['foreign_keys'] == []


def test_report_is_deterministic(adapter, tmp_path):
    db_path = _clean_database(adapter, tmp_path)
    first = run_preflight(db_path, database_url='').to_dict()
    second = run_preflight(db_path, database_url='').to_dict()
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_orphan_report_references_are_aborting(adapter, tmp_path):
    path = tmp_path / 'source.db'
    adapter.initialise(path)
    dataset_id = _insert_dataset(adapter, path)
    report_id = _insert_report(
        adapter, path, _new_id(), job_id=_new_id()
    )

    report = run_preflight(path, database_url='')

    assert report.verdict == 'NOT READY'
    assert {
        'REF-REPORTS-DATASET-MISSING',
        'REF-REPORTS-JOB-MISSING',
    } <= _codes(report, ERROR)
    assert dataset_id not in {
        finding.row_id for finding in report.findings
        if finding.code.startswith('REF-REPORTS')
    }
    assert report_id in {
        finding.row_id for finding in report.findings
        if finding.code.startswith('REF-REPORTS')
    }


def test_orphan_child_rows_are_aborting(adapter, tmp_path):
    path = tmp_path / 'source.db'
    adapter.initialise(path)
    missing = _new_id()
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            'INSERT INTO jobs (id, dataset_id, created_at) VALUES (?, ?, ?)',
            (_new_id(), missing, '2024-01-01T00:00:00+00:00'),
        )
        connection.execute(
            'INSERT INTO dataset_profiles (id, dataset_id, generated_at) '
            'VALUES (?, ?, ?)',
            (_new_id(), missing, '2024-01-01T00:00:00+00:00'),
        )
        connection.execute(
            'INSERT INTO rule_evaluations (id, dataset_id, created_at) '
            'VALUES (?, ?, ?)',
            (_new_id(), missing, '2024-01-01T00:00:00+00:00'),
        )
        connection.execute(
            'INSERT INTO anomaly_runs (id, dataset_id, created_at) '
            'VALUES (?, ?, ?)',
            (_new_id(), missing, '2024-01-01T00:00:00+00:00'),
        )
        connection.commit()
    finally:
        connection.close()

    report = run_preflight(path, database_url='')

    assert report.verdict == 'NOT READY'
    assert 'SRC-FK-VIOLATION' in _codes(report, ERROR)
    assert 'REF-DATASET-MISSING' in _codes(report, ERROR)


def test_duplicate_active_jobs_profiles_and_rule_keys(adapter, tmp_path):
    path = tmp_path / 'source.db'
    schema = SCHEMA.replace(
        'rule_key TEXT NOT NULL UNIQUE', 'rule_key TEXT NOT NULL'
    ).replace('    UNIQUE(dataset_id, source),\n', '')
    connection = sqlite3.connect(path)
    try:
        connection.executescript(schema)
        connection.commit()
    finally:
        connection.close()

    dataset_id = _insert_dataset(adapter, path)
    _insert_job(adapter, path, dataset_id, status='queued')
    _insert_job(adapter, path, dataset_id, status='running')
    _insert_profile(adapter, path, dataset_id)
    _insert_profile(adapter, path, dataset_id)
    _insert_rule(adapter, path, rule_key='duplicate.rule')
    _insert_rule(adapter, path, rule_key='duplicate.rule')

    report = run_preflight(path, database_url='')

    assert report.verdict == 'NOT READY'
    assert {
        'JOB-DUPLICATE-ACTIVE',
        'PROFILE-DUPLICATE-KEY',
        'RULE-DUPLICATE-KEY',
    } <= _codes(report, ERROR)


def test_invalid_values_are_classified(adapter, tmp_path):
    path = tmp_path / 'source.db'
    adapter.initialise(path)
    dataset_id = _insert_dataset(
        adapter, path,
        columns_json='not json',
        created_at='not-a-timestamp',
        quality_score='not-a-number',
        file_size='not-a-number',
        cleaned_path='',
    )
    connection = sqlite3.connect(path)
    try:
        # SQLite TEXT affinity converts numbers to text, so a blob is the only
        # way to store a genuinely non-text value in a TEXT column.
        connection.execute(
            "UPDATE datasets SET status = X'00' WHERE id = ?", (dataset_id,)
        )
        connection.commit()
    finally:
        connection.close()
    _insert_job(adapter, path, dataset_id, execution_mode='')
    _insert_rule(adapter, path, enabled=2, builtin='1', params_json='[]')

    report = run_preflight(path, database_url='')

    assert report.verdict == 'NOT READY'
    assert {
        'VALUE-INVALID-JSON',
        'VALUE-INVALID-TIMESTAMP',
        'VALUE-NON-NUMERIC',
        'VALUE-TYPE-MISMATCH',
        'VALUE-INVALID-BOOLEAN',
    } <= _codes(report, ERROR)
    assert {
        'VALUE-EMPTY-PATH',
        'JOB-EXECUTION-MODE-MISSING',
    } <= _codes(report, REPAIRABLE)
    assert 'VALUE-JSON-SHAPE' in _codes(report, WARNING)


def test_boolean_and_numeric_text_are_repairable():
    from backend.core.migration.checks import _check_cell

    findings = FindingCollector()
    _check_cell(
        'quality_rules', {'name': 'enabled', 'type': 'INTEGER'},
        '1', findings, 'rule-1',
    )
    _check_cell(
        'datasets', {'name': 'row_count', 'type': 'INTEGER'},
        '12', findings, 'dataset-1',
    )
    # SQLite INTEGER affinity converts numeric text on write, so this path is
    # only reachable through a TEXT-affinity column or a repaired snapshot.
    assert {(finding.code, finding.severity) for finding in findings.findings()} == {
        ('VALUE-BOOLEAN-TEXT', REPAIRABLE),
        ('VALUE-NUMERIC-TEXT', REPAIRABLE),
    }


def test_schema_drift_is_detected(adapter, tmp_path):
    path = tmp_path / 'legacy.db'
    schema = SCHEMA.replace(
        "    execution_mode TEXT NOT NULL DEFAULT 'local',\n", ''
    )
    connection = sqlite3.connect(path)
    try:
        connection.executescript(schema)
        connection.commit()
    finally:
        connection.close()

    report = run_preflight(path, database_url='')

    assert report.verdict == 'NOT READY'
    missing_column = [
        finding for finding in report.errors
        if finding.code == 'SRC-SCHEMA-MISSING-COLUMN'
    ]
    assert missing_column
    assert missing_column[0].table == 'jobs'
    assert missing_column[0].column == 'execution_mode'


def test_missing_table_is_detected(adapter, tmp_path):
    path = tmp_path / 'source.db'
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        connection.execute('DROP TABLE reports')
        connection.commit()
    finally:
        connection.close()

    report = run_preflight(path, database_url='')

    assert report.verdict == 'NOT READY'
    missing = [
        finding for finding in report.errors
        if finding.code == 'SRC-SCHEMA-MISSING-TABLE'
    ]
    assert [finding.table for finding in missing] == ['reports']


def test_timestamp_status_accepts_live_shapes():
    assert timestamp_status('2026-12-04T05:00:22.683715') == (True, True)
    assert timestamp_status('2026-12-04 06:35:56') == (True, True)
    assert timestamp_status('2026-12-05T07:22:56.244542+00:00') == (True, True)
    assert timestamp_status('2026-12-05T07:22:56Z') == (True, True)
    assert timestamp_status('2026-12-05T07:22:56+02:00') == (True, False)
    assert timestamp_status('not-a-timestamp') == (False, False)
    assert timestamp_status(42) == (False, False)


# --------------------------------------------------------------------------- #
# Target checks
# --------------------------------------------------------------------------- #
def test_target_not_configured_is_a_warning():
    report, findings = check_target('')
    assert report['configured'] is False
    assert [finding.code for finding in findings] == ['TGT-NOT-CONFIGURED']
    assert findings[0].severity == WARNING


def test_clean_target_is_read_only_and_has_no_errors():
    connection = _FakeConnection()
    report, findings = check_target(
        'postgresql://user:secret@localhost:5432/railguard',  # pragma: allowlist secret
        connect=_fake_factory(connection),
    )

    assert report['configured'] is True
    assert report['reachable'] is True
    assert report['read_only'] is True
    assert report['migration']['up_to_date'] is True
    assert report['row_counts'] == {table: 0 for table in EXPECTED_TABLES}
    assert [finding for finding in findings if finding.severity == ERROR] == []
    assert connection.read_only is True
    assert connection.closed is True
    _assert_read_only_statements(connection)
    assert 'secret' not in json.dumps(
        [finding.to_dict() for finding in findings]
    )


def test_target_structure_drift_is_aborting():
    missing_table = _FakeConnection(
        tables=EXPECTED_TABLES - {'reports', 'datasets'}
    )
    report, findings = check_target(
        'postgresql://localhost/railguard',
        connect=_fake_factory(missing_table),
    )
    assert report['missing_tables'] == ['datasets', 'reports']
    assert {
        'TGT-TABLE-MISSING',
        'TGT-INDEX-MISSING',
    } <= {finding.code for finding in findings if finding.severity == ERROR}


def test_target_migration_state_is_checked():
    missing = _FakeConnection(versions=())
    _, findings = check_target(
        'postgresql://localhost/railguard',
        connect=_fake_factory(missing),
    )
    assert 'TGT-MIGRATION-MISSING' in {
        finding.code for finding in findings
    }

    pending = _FakeConnection(versions=('0001',))
    pending.versions = ('0001',)  # current source tree has exactly one migration
    _, findings = check_target(
        'postgresql://localhost/railguard',
        connect=_fake_factory(pending),
    )
    assert 'TGT-MIGRATION-PENDING' not in {
        finding.code for finding in findings
    }


def test_target_non_empty_is_repairable():
    connection = _FakeConnection(counts={'datasets': 3, 'jobs': 2})
    _, findings = check_target(
        'postgresql://localhost/railguard',
        connect=_fake_factory(connection),
    )
    non_empty = [f for f in findings if f.code == 'TGT-NOT-EMPTY']
    assert len(non_empty) == 1
    assert non_empty[0].severity == REPAIRABLE
    assert [f for f in findings if f.severity == ERROR] == []


def test_target_read_only_not_enforced_aborts():
    connection = _FakeConnection(read_only='off')
    report, findings = check_target(
        'postgresql://localhost/railguard',
        connect=_fake_factory(connection),
    )
    assert report['read_only'] is None
    assert [finding.code for finding in findings] == [
        'TGT-READ-ONLY-NOT-ENFORCED'
    ]
    assert connection.closed is True


def test_target_unreachable_does_not_leak_the_dsn():
    def fail_connect(url):
        raise RuntimeError(f'could not reach {url}')

    report, findings = check_target(
        'postgresql://user:secret@localhost:5432/railguard',  # pragma: allowlist secret
        connect=fail_connect,
    )
    assert report['reachable'] is False
    assert findings[0].code == 'TGT-UNREACHABLE'
    assert 'secret' not in findings[0].message
    assert 'secret' not in report['redacted_url']


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def test_cli_dry_run_writes_json_and_returns_zero(
    adapter, tmp_path, monkeypatch
):
    monkeypatch.delenv('DATABASE_URL', raising=False)
    db_path = _clean_database(adapter, tmp_path)
    before = _hash(db_path)
    report_path = tmp_path / 'reports' / 'preflight.json'

    out, err = io.StringIO(), io.StringIO()
    code = cli_module.main(
        [
            '--sqlite', str(db_path),
            '--dry-run',
            '--json', str(report_path),
        ],
        out=out,
        err=err,
    )

    assert code == cli_module.EXIT_READY
    assert err.getvalue() == ''
    payload = json.loads(report_path.read_text(encoding='utf-8'))
    assert payload['mode'] == 'dry-run'
    assert payload['summary'] == {
        'errors': 0,
        'repairable': 0,
        'warnings': 1,
        'findings': 1,
        'verdict': 'READY',
    }
    assert payload['source']['sha256'] == before
    assert payload['source']['sha256_after'] == before
    assert _hash(db_path) == before
    assert 'READY FOR M2' in out.getvalue()


def test_cli_returns_one_for_aborting_findings(adapter, tmp_path, monkeypatch):
    monkeypatch.delenv('DATABASE_URL', raising=False)
    path = tmp_path / 'source.db'
    adapter.initialise(path)
    _insert_dataset(adapter, path)
    _insert_report(adapter, path, _new_id())

    out, err = io.StringIO(), io.StringIO()
    code = cli_module.main(
        ['--sqlite', str(path), '--dry-run'],
        out=out,
        err=err,
    )

    assert code == cli_module.EXIT_NOT_READY
    assert 'NOT READY FOR M2' in out.getvalue()


def test_cli_requires_a_target_and_valid_mode_combinations(tmp_path):
    out, err = io.StringIO(), io.StringIO()
    code = cli_module.main(
        ['--sqlite', str(tmp_path / 'missing.db')], out=out, err=err
    )
    assert code == cli_module.EXIT_USAGE
    assert 'DATABASE_URL' in err.getvalue()

    out, err = io.StringIO(), io.StringIO()
    code = cli_module.main(
        [
            '--sqlite', str(tmp_path / 'missing.db'),
            '--dry-run',
            '--truncate-target',
        ],
        out=out,
        err=err,
    )
    assert code == cli_module.EXIT_USAGE
    assert '--truncate-target' in err.getvalue()

    # argparse enforces the mutually exclusive dry-run/verify-only pair.
    with pytest.raises(SystemExit):
        cli_module.main(
            [
                '--sqlite', str(tmp_path / 'missing.db'),
                '--dry-run',
                '--verify-only',
            ],
            out=io.StringIO(),
            err=io.StringIO(),
        )


def test_cli_does_not_print_the_database_url(monkeypatch, tmp_path):
    report = PreflightReport(
        source={
            'path': str(tmp_path / 'source.db'),
            'sha256': 'a' * 64,
            'sha256_after': 'a' * 64,
            'unchanged': True,
            'size_bytes': 1,
            'integrity_check': 'ok',
            'foreign_key_violations': 0,
            'sqlite_version': '3.49.1',
            'tables': [],
            'missing_tables': [],
            'extra_tables': [],
            'row_counts': {},
        },
        target={
            'configured': True,
            'reachable': False,
            'read_only': None,
            'redacted_url': 'postgresql://localhost/railguard',
            'database': None,
            'schema': None,
            'server_version': None,
            'migration': None,
            'row_counts': {},
            'tables': [],
            'missing_tables': [],
            'missing_indexes': [],
        },
        findings=(Finding('TGT-UNREACHABLE', ERROR, 'target unavailable'),),
        checks=('target',),
        migration={'import_order': [], 'postgres_migration_version': '0001'},
    )
    monkeypatch.setattr(cli_module, 'run_preflight', lambda *args, **kwargs: report)

    out, err = io.StringIO(), io.StringIO()
    code = cli_module.main(
        [
            '--sqlite', str(tmp_path / 'source.db'),
            '--database-url', 'postgresql://user:secret@localhost/railguard',  # pragma: allowlist secret
            '--dry-run',
        ],
        out=out,
        err=err,
    )

    assert code == cli_module.EXIT_NOT_READY
    combined = out.getvalue() + err.getvalue()
    assert 'secret' not in combined
    assert 'postgresql://localhost/railguard' in combined
