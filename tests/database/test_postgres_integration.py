"""PostgreSQL integration tests.

These tests require a real PostgreSQL server and are skipped unless
``TEST_POSTGRES_URL`` points at a disposable database. They never use a shared
schema: every run creates a randomly named schema and drops it afterwards, so a
developer database or a CI service container is never mutated outside it.

CI runs this file with the ``postgres`` job in ``.github/workflows/ci.yml``.
"""
from __future__ import annotations

import json
import os
import re
import uuid
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import pytest

from backend.core import database
from backend.core.config import BaseConfig
from backend.core.db import get_adapter, reset_adapter
from backend.core.db.errors import (
    DatabaseMigrationError,
    DatabaseUnavailableError,
)
from backend.core.db.migrations import apply_migrations, migration_status
from backend.core.db.rows import json_load

psycopg = pytest.importorskip('psycopg')

pytestmark = pytest.mark.postgres

_TIMESTAMP_RE = re.compile(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')


def _scoped_url(url: str, schema: str) -> str:
    """Return the DSN with ``search_path`` restricted to a test schema."""
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query['options'] = f'-c search_path={schema}'
    encoded = urlencode(query, quote_via=quote)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, encoded, parts.fragment))


def _configure(monkeypatch, url: str, auto_migrate: bool = False) -> None:
    monkeypatch.setattr(BaseConfig, 'DATABASE_URL', url)
    monkeypatch.setattr(BaseConfig, 'DATABASE_AUTO_MIGRATE', auto_migrate)
    monkeypatch.setattr(BaseConfig, 'ENV', 'development')
    monkeypatch.setattr(BaseConfig, 'DATABASE_POOL_MIN', 1)
    monkeypatch.setattr(BaseConfig, 'DATABASE_POOL_MAX', 2)
    monkeypatch.setattr(BaseConfig, 'DATABASE_POOL_TIMEOUT', 5)
    monkeypatch.setattr(BaseConfig, 'DATABASE_CONNECT_TIMEOUT', 5)
    monkeypatch.setattr(BaseConfig, 'DATABASE_STATEMENT_TIMEOUT_MS', 10000)
    monkeypatch.setattr(BaseConfig, 'DATABASE_IDLE_TRANSACTION_TIMEOUT_MS', 10000)
    monkeypatch.setattr(BaseConfig, 'DATABASE_MAX_LIFETIME', 300)
    monkeypatch.setattr(BaseConfig, 'DATABASE_MAX_IDLE', 60)
    monkeypatch.setattr(BaseConfig, 'DATABASE_SSL_MODE', '')
    monkeypatch.setattr(BaseConfig, 'DATABASE_DISABLE_PREPARED_STATEMENTS', False)


def _connect(url: str) -> 'psycopg.Connection':
    return psycopg.connect(
        url,
        autocommit=True,
        connect_timeout=10,
        application_name='railguard-tests',
    )


def _new_schema(admin) -> str:
    schema = 'rg_test_' + uuid.uuid4().hex[:12]
    admin.execute(f'CREATE SCHEMA {schema}')
    return schema


def _drop_schema(admin, schema: str) -> None:
    admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')


@pytest.fixture(scope='module')
def pg_database():
    url = os.environ.get('TEST_POSTGRES_URL', '').strip()
    if not url:
        pytest.skip('TEST_POSTGRES_URL is not set')
    try:
        admin = _connect(url)
    except Exception as exc:  # noqa: BLE001 - absence of a server means skip
        pytest.skip(f'PostgreSQL is not reachable ({type(exc).__name__})')

    schema = _new_schema(admin)
    try:
        yield {
            'admin': admin,
            'schema': schema,
            'url': _scoped_url(url, schema),
            'admin_url': url,
        }
    finally:
        try:
            _drop_schema(admin, schema)
        finally:
            admin.close()


@pytest.fixture(scope='module')
def migrated(pg_database):
    """Apply the real migration runner to the isolated test schema."""
    connection = _connect(pg_database['url'])
    try:
        return apply_migrations(connection)
    finally:
        connection.close()


@pytest.fixture()
def pg_adapter(pg_database, migrated, monkeypatch):
    _configure(monkeypatch, pg_database['url'], auto_migrate=False)
    reset_adapter()
    adapter = get_adapter()
    adapter.initialise()
    try:
        yield adapter
    finally:
        reset_adapter()


def _dataset(dataset_id: str, name: str, owner=None) -> dict:
    return {
        'id': dataset_id,
        'name': name,
        'original_filename': 'sample.csv',
        'stored_filename': 'sample.csv',
        'raw_path': '/tmp/sample.csv',
        'owner_id': owner,
        'created_at': '2026-01-01 00:00:00',
        'updated_at': '2026-01-01 00:00:00',
    }


def test_migrations_are_applied_and_verified(pg_adapter, migrated):
    assert migrated == ['0001']
    assert pg_adapter.applied_migrations() == ['0001']
    with pg_adapter.connect() as connection:
        status = migration_status(connection)
    assert status['latest'] == '0001'


def test_all_tables_exist_and_reports_has_no_foreign_key(pg_adapter):
    rows = pg_adapter.query_all(
        """
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """
    )
    tables = {row['table_name'] for row in rows}
    assert {
        'datasets', 'jobs', 'reports', 'dataset_profiles', 'quality_rules',
        'rule_evaluations', 'anomaly_runs', 'schema_migrations',
    } <= tables

    constraints = pg_adapter.query_all(
        """
        SELECT constraint_name FROM information_schema.table_constraints
        WHERE table_schema = current_schema()
          AND table_name = 'reports' AND constraint_type = 'FOREIGN KEY'
        """
    )
    assert constraints == []


def test_placeholders_like_and_literal_question_mark(pg_adapter):
    dataset_id = uuid.uuid4().hex
    database.insert_json_row('datasets', _dataset(dataset_id, 'Alpha Gamma'))

    rows = database.query_all(
        "SELECT id, name, '?' AS literal FROM datasets WHERE name LIKE ? AND id = ?",
        ('%ALP%', dataset_id),
    )
    assert len(rows) == 1
    assert rows[0]['literal'] == '?'
    assert rows[0]['name'] == 'Alpha Gamma'

    assert database.query_all(
        'SELECT id FROM datasets WHERE name LIKE ?', ('%missing%',)
    ) == []


def test_dataset_ownership_is_enforced_through_postgres_queries(pg_adapter):
    """The ownership predicates must translate to PostgreSQL exactly."""
    from backend.core import tenancy
    from backend.services import dataset_service, job_service, report_service
    from backend.services.dataset_service import DatasetError
    from backend.services.job_service import JobError
    from backend.services.report_service import ReportError

    owned = uuid.uuid4().hex
    foreign = uuid.uuid4().hex
    legacy = uuid.uuid4().hex
    database.insert_json_row('datasets', _dataset(owned, 'Owned', owner='user-a'))
    database.insert_json_row('datasets', _dataset(foreign, 'Foreign', owner='user-b'))
    database.insert_json_row('datasets', _dataset(legacy, 'Legacy', owner=None))

    job_id = uuid.uuid4().hex
    database.insert_json_row('jobs', {
        'id': job_id, 'dataset_id': foreign, 'job_type': 'cleaning',
        'mode': 'local', 'execution_mode': 'local', 'status': 'queued',
        'created_at': '2026-01-01 00:00:00', 'logs': '',
        'config_json': {}, 'summary_json': {},
    })
    report_id = uuid.uuid4().hex
    database.insert_json_row('reports', {
        'id': report_id, 'dataset_id': foreign, 'report_type': 'quality',
        'format': 'json', 'path': '/tmp/report.json', 'summary_json': {},
        'created_at': '2026-01-01 00:00:00',
    })

    token = tenancy.bind_identity(tenancy.Identity('user-a', 'user'))
    try:
        ids = {d['id'] for d in dataset_service.list_datasets()}
        assert owned in ids
        assert foreign not in ids and legacy not in ids

        assert dataset_service.get_dataset(owned)['id'] == owned
        with pytest.raises(DatasetError) as missing:
            dataset_service.get_dataset(foreign)
        assert missing.value.status_code == 404
        with pytest.raises(DatasetError):
            dataset_service.get_dataset(legacy)

        assert job_service.list_jobs() == []
        with pytest.raises(JobError) as job_missing:
            job_service.get_job(job_id)
        assert job_missing.value.status_code == 404

        assert report_service.list_reports() == []
        with pytest.raises(ReportError) as report_missing:
            report_service.get_report(report_id)
        assert report_missing.value.status_code == 404
    finally:
        tenancy.clear_identity()

    # A system caller (background worker) sees the same rows unrestricted.
    assert dataset_service.get_dataset(foreign)['id'] == foreign


def test_json_text_and_integer_booleans_round_trip(pg_adapter):
    rule_id = uuid.uuid4().hex
    params = {'threshold': 3, 'labels': ['a', 'b'], 'nested': {'z': 1, 'a': 2}}
    database.insert_json_row('quality_rules', {
        'id': rule_id,
        'rule_key': f'key_{rule_id}',
        'name': 'Range check',
        'dimension': 'validity',
        'rule_type': 'range',
        'params_json': params,
        'enabled': 1,
        'builtin': 0,
        'created_at': '2026-01-01 00:00:00',
        'updated_at': '2026-01-01 00:00:00',
    })

    row = database.query_one('SELECT * FROM quality_rules WHERE id = ?', (rule_id,))
    assert row is not None
    assert row['enabled'] == 1 and not isinstance(row['enabled'], bool)
    assert row['builtin'] == 0
    # TEXT keeps the exact serialised form, including key order.
    assert row['params_json'] == json.dumps(params)
    assert json_load(row['params_json']) == params


def test_on_conflict_excluded_upsert(pg_adapter):
    dataset_id = uuid.uuid4().hex
    database.insert_json_row('datasets', _dataset(dataset_id, 'Upsert'))

    sql = """
        INSERT INTO dataset_profiles
            (id, dataset_id, source, source_mtime, rows, columns,
             profile_json, generated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(dataset_id, source) DO UPDATE SET
            source_mtime = excluded.source_mtime,
            rows = excluded.rows,
            columns = excluded.columns,
            profile_json = excluded.profile_json,
            generated_at = excluded.generated_at
    """
    first_id = uuid.uuid4().hex
    database.execute(sql, (
        first_id, dataset_id, 'original', 1.25, 10, 3,
        json.dumps({'profile': 1}), '2026-01-01 00:00:00',
    ))
    database.execute(sql, (
        uuid.uuid4().hex, dataset_id, 'original', 2.5, 42, 5,
        json.dumps({'profile': 2}), '2026-01-02 00:00:00',
    ))

    rows = database.query_all(
        'SELECT * FROM dataset_profiles WHERE dataset_id = ?', (dataset_id,)
    )
    assert len(rows) == 1
    assert rows[0]['id'] == first_id
    assert rows[0]['rows'] == 42
    assert rows[0]['columns'] == 5
    assert rows[0]['source_mtime'] == 2.5
    assert json_load(rows[0]['profile_json']) == {'profile': 2}


def test_execute_contract_rowcount_returning_and_ddl(pg_adapter):
    dataset_id = uuid.uuid4().hex
    assert database.execute(
        """
        INSERT INTO datasets
            (id, name, original_filename, stored_filename, raw_path,
             row_count, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING row_count
        """,
        (dataset_id, 'Returning', 'a.csv', 'a.csv', '/tmp/a.csv', 3,
         '2026-01-01 00:00:00', '2026-01-01 00:00:00'),
    ) == 3

    assert database.execute(
        'UPDATE datasets SET status = ? WHERE id = ?', ('cleaned', dataset_id)
    ) == 1
    assert database.execute(
        'UPDATE datasets SET status = ? WHERE id = ?', ('cleaned', 'missing')
    ) == 0

    scratch = 'scratch_' + uuid.uuid4().hex[:8]
    assert database.execute(f'CREATE TABLE {scratch} (id TEXT)') == 0
    assert database.execute(f'DROP TABLE {scratch}') == 0

    columns = pg_adapter.table_columns('datasets')
    assert 'quality_score' in columns and 'created_at' in columns


def test_failed_statement_rolls_back_and_returns_connection(pg_adapter):
    with pytest.raises(DatabaseUnavailableError):
        database.query_all('SELECT * FROM table_that_does_not_exist')

    stats = pg_adapter.pool_stats()
    assert stats['size'] - stats['available'] == 0
    assert database.query_one('SELECT 1 AS ok')['ok'] == 1


def test_startup_recovery_uses_sqlite_compatible_timestamp(pg_adapter):
    dataset_id = uuid.uuid4().hex
    job_id = uuid.uuid4().hex
    database.insert_json_row('datasets', _dataset(dataset_id, 'Recovery'))
    database.execute(
        """
        INSERT INTO jobs (id, dataset_id, status, created_at)
        VALUES (?, ?, 'running', ?)
        """,
        (job_id, dataset_id, '2026-01-01 00:00:00'),
    )

    pg_adapter.initialise()

    job = database.query_one('SELECT * FROM jobs WHERE id = ?', (job_id,))
    assert job['status'] == 'failed'
    assert job['error'] == 'Interrupted by application restart'
    assert _TIMESTAMP_RE.match(job['completed_at'])

    dataset = database.query_one('SELECT * FROM datasets WHERE id = ?', (dataset_id,))
    assert dataset['status'] == 'uploaded'


def test_initialise_fails_closed_when_schema_is_missing(pg_database, monkeypatch):
    admin = pg_database['admin']
    schema = _new_schema(admin)
    try:
        url = _scoped_url(pg_database['admin_url'], schema)
        _configure(monkeypatch, url, auto_migrate=False)
        reset_adapter()
        adapter = get_adapter()
        with pytest.raises(DatabaseMigrationError):
            adapter.initialise()
    finally:
        reset_adapter()
        _drop_schema(admin, schema)


def test_auto_migrate_is_an_explicit_non_production_convenience(pg_database, monkeypatch):
    admin = pg_database['admin']
    schema = _new_schema(admin)
    try:
        url = _scoped_url(pg_database['admin_url'], schema)
        _configure(monkeypatch, url, auto_migrate=True)
        reset_adapter()
        adapter = get_adapter()
        adapter.initialise()
        assert adapter.applied_migrations() == ['0001']
    finally:
        reset_adapter()
        _drop_schema(admin, schema)
