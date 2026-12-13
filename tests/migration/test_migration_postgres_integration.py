"""End-to-end PostgreSQL integration test for the Phase 2.3 M2 importer.

These tests are skipped unless ``TEST_POSTGRES_URL`` points at a disposable
database. Every run creates a randomly named schema, applies the real
PostgreSQL migrations to it and drops the schema afterwards, so a developer
database or a CI service container is never mutated outside the test schema.

CI runs this file with the ``postgres`` job in ``.github/workflows/ci.yml``.
"""
from __future__ import annotations

import os
import uuid
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import pytest

from backend.core.db.migrations import apply_migrations
from backend.core.db.sqlite_adapter import SQLiteAdapter
from backend.core.migration.importer import run_import, run_verify

psycopg = pytest.importorskip('psycopg')

pytestmark = pytest.mark.postgres

SOURCE_TABLES = (
    'datasets', 'jobs', 'dataset_profiles', 'quality_rules',
    'rule_evaluations', 'anomaly_runs', 'reports',
)


def _scoped_url(url: str, schema: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query['options'] = f'-c search_path={schema}'
    encoded = urlencode(query, quote_via=quote)
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, encoded, parts.fragment)
    )


def _connect(url: str):
    return psycopg.connect(
        url,
        autocommit=True,
        connect_timeout=10,
        application_name='railguard-migration-tests',
    )


def _new_schema(admin) -> str:
    schema = 'rg_migration_' + uuid.uuid4().hex[:12]
    admin.execute(f'CREATE SCHEMA {schema}')
    return schema


def _drop_schema(admin, schema: str) -> None:
    admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')


@pytest.fixture()
def pg_target():
    url = os.environ.get('TEST_POSTGRES_URL', '').strip()
    if not url:
        pytest.skip('TEST_POSTGRES_URL is not set')
    try:
        admin = _connect(url)
    except Exception as exc:  # noqa: BLE001 - absence of a server means skip
        pytest.skip(f'PostgreSQL is not reachable ({type(exc).__name__})')

    schema = _new_schema(admin)
    scoped = _scoped_url(url, schema)
    connection = _connect(scoped)
    try:
        applied = apply_migrations(connection)
    finally:
        connection.close()
    try:
        yield {
            'admin': admin,
            'schema': schema,
            'url': scoped,
            'applied': applied,
        }
    finally:
        try:
            _drop_schema(admin, schema)
        finally:
            admin.close()


@pytest.fixture()
def source(adapter, tmp_path):
    path = tmp_path / 'source.db'
    adapter.initialise(path)
    dataset_id = uuid.uuid4().hex
    job_id = uuid.uuid4().hex
    adapter.insert_row('datasets', {
        'id': dataset_id,
        'name': 'Sample',
        'original_filename': 'sample.csv',
        'stored_filename': 'stored.csv',
        'raw_path': 'raw/sample.csv',
        'file_size': 42,
        'row_count': 3,
        'column_count': 2,
        'quality_score': 0.75,
        'completeness': 1.0,
        'created_at': '2024-01-01T00:00:00+00:00',
        'updated_at': '2024-01-01T00:00:00+00:00',
    }, path)
    adapter.insert_row('jobs', {
        'id': job_id,
        'dataset_id': dataset_id,
        'created_at': '2024-01-01T00:00:00+00:00',
        'status': 'completed',
        'progress': 100.0,
        'duration_seconds': 2.5,
    }, path)
    adapter.insert_row('dataset_profiles', {
        'id': uuid.uuid4().hex,
        'dataset_id': dataset_id,
        'source_mtime': 1.5,
        'rows': 3,
        'columns': 2,
        'profile_json': '{"columns": ["a", "b"]}',
        'generated_at': '2024-01-01T00:00:00+00:00',
    }, path)
    adapter.insert_row('quality_rules', {
        'id': uuid.uuid4().hex,
        'rule_key': 'rule.min_rows',
        'name': 'Minimum rows',
        'dimension': 'completeness',
        'rule_type': 'row_count_min',
        'enabled': 1,
        'builtin': 0,
        'created_at': '2024-01-01T00:00:00+00:00',
        'updated_at': '2024-01-01T00:00:00+00:00',
    }, path)
    adapter.insert_row('rule_evaluations', {
        'id': uuid.uuid4().hex,
        'dataset_id': dataset_id,
        'source_mtime': 1.5,
        'rows': 3,
        'rules_total': 1,
        'rules_passed': 1,
        'overall_score': 100.0,
        'results_json': '[]',
        'created_at': '2024-01-01T00:00:00+00:00',
    }, path)
    adapter.insert_row('anomaly_runs', {
        'id': uuid.uuid4().hex,
        'dataset_id': dataset_id,
        'source_mtime': 1.5,
        'rows': 3,
        'columns': 2,
        'anomaly_count': 0,
        'results_json': '{}',
        'created_at': '2024-01-01T00:00:00+00:00',
    }, path)
    adapter.insert_row('reports', {
        'id': uuid.uuid4().hex,
        'dataset_id': dataset_id,
        'job_id': job_id,
        'path': 'reports/report.json',
        'summary_json': '{}',
        'created_at': '2024-01-01T00:00:00+00:00',
    }, path)
    return path


@pytest.fixture()
def adapter():
    return SQLiteAdapter()


def test_import_verify_and_idempotent_rerun(pg_target, source):
    assert pg_target['applied'] == ['0001']

    imported = run_import(
        source, pg_target['url'], allow_remote_target=True
    )
    assert imported.verdict == 'PASS', imported.to_dict()
    assert imported.operation['status'] == 'committed'
    assert imported.operation['rows_inserted'] == {
        table: 1 for table in SOURCE_TABLES
    }
    assert imported.verification['matched'] is True

    verified = run_verify(
        source, pg_target['url'], allow_remote_target=True
    )
    assert verified.verdict == 'PASS', verified.to_dict()
    assert verified.operation['status'] == 'verified'

    rerun = run_import(
        source, pg_target['url'], allow_remote_target=True
    )
    assert rerun.verdict == 'PASS'
    assert rerun.operation['status'] == 'already-current'
    assert rerun.operation['rows_inserted'] == {}

    # Representation-preserving: ids stay 32-hex text, JSON stays text and
    # booleans stay SMALLINT 0/1.
    with _connect(pg_target['url']) as connection:
        row = connection.execute(
            'SELECT id, params_json, enabled, builtin FROM quality_rules'
        ).fetchone()
        assert isinstance(row[0], str) and len(row[0]) == 32
        assert isinstance(row[1], str)
        assert row[2] == 1 and not isinstance(row[2], bool)
        assert row[3] == 0


def test_verify_only_reports_drift_and_never_writes(pg_target, source):
    imported = run_import(
        source, pg_target['url'], allow_remote_target=True
    )
    assert imported.verdict == 'PASS'

    with _connect(pg_target['url']) as connection:
        connection.execute(
            "UPDATE jobs SET status = 'failed' WHERE id = "
            "(SELECT id FROM jobs LIMIT 1)"
        )

    verify = run_verify(source, pg_target['url'], allow_remote_target=True)
    assert verify.verdict == 'FAIL'
    assert verify.operation['status'] == 'mismatch'
    assert verify.verification['tables']['jobs']['match'] is False

    # The import refuses a drifted, non-empty target unless truncation is
    # explicitly requested.
    refused = run_import(source, pg_target['url'], allow_remote_target=True)
    assert refused.verdict == 'FAIL'
    assert refused.operation['status'] == 'not-attempted'
    assert 'IMP-TARGET-CONFLICT' in {
        finding.code for finding in refused.findings
    }

    replaced = run_import(
        source, pg_target['url'], allow_remote_target=True,
        truncate_target=True,
    )
    assert replaced.verdict == 'PASS'
    assert replaced.operation['status'] == 'committed'
    assert replaced.verification['matched'] is True


def _counts(url: str) -> dict:
    with _connect(url) as connection:
        return {
            table: connection.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]
            for table in SOURCE_TABLES
        }


def _install_failing_trigger(url: str) -> None:
    with _connect(url) as connection:
        connection.execute(
            """
            CREATE FUNCTION reject_reports() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'simulated report insert failure';
            END;
            $$ LANGUAGE plpgsql
            """
        )
        connection.execute(
            'CREATE TRIGGER reject_reports BEFORE INSERT ON reports '
            'FOR EACH ROW EXECUTE FUNCTION reject_reports()'
        )


def _remove_failing_trigger(url: str) -> None:
    with _connect(url) as connection:
        connection.execute('DROP TRIGGER reject_reports ON reports')
        connection.execute('DROP FUNCTION reject_reports()')


def test_failed_import_rolls_back_the_whole_postgres_transaction(
    pg_target, source
):
    first = run_import(source, pg_target['url'], allow_remote_target=True)
    assert first.verdict == 'PASS'
    committed = _counts(pg_target['url'])
    assert committed == {table: 1 for table in SOURCE_TABLES}

    _install_failing_trigger(pg_target['url'])
    failed = run_import(
        source, pg_target['url'], allow_remote_target=True,
        truncate_target=True,
    )

    assert failed.verdict == 'FAIL'
    assert failed.operation['status'] == 'failed'
    assert failed.operation['committed'] is False
    assert failed.operation['rolled_back'] is True
    assert 'IMP-FAILED' in {finding.code for finding in failed.findings}

    # Neither the TRUNCATE nor any of the six earlier table inserts may leak:
    # the target still has exactly the previously committed snapshot.
    assert _counts(pg_target['url']) == committed
    unchanged = run_verify(
        source, pg_target['url'], allow_remote_target=True
    )
    assert unchanged.verdict == 'PASS'

    # The failed transaction also released the advisory lock; a clean import
    # succeeds once the simulated failure is removed.
    _remove_failing_trigger(pg_target['url'])
    recovered = run_import(
        source, pg_target['url'], allow_remote_target=True,
    )
    assert recovered.verdict == 'PASS'
    assert recovered.operation['status'] == 'already-current'
    assert _counts(pg_target['url']) == committed
