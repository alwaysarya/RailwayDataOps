"""SQLite adapter tests for Phase 2.1.

Every assertion here describes behaviour that existed before the adapter seam:
schema shape, pragmas, connection policy, execute return semantics, the legacy
``execution_mode`` upgrade and startup recovery.
"""
import re
import sqlite3
import threading
from datetime import datetime

import pytest

from backend.core.db.sqlite_adapter import SQLiteAdapter

EXPECTED_TABLES = {
    'datasets',
    'jobs',
    'reports',
    'dataset_profiles',
    'quality_rules',
    'rule_evaluations',
    'anomaly_runs',
}

EXPECTED_INDEXES = {
    'idx_jobs_dataset',
    'idx_datasets_created',
    'idx_datasets_owner_id',
    'idx_profiles_dataset',
    'idx_rules_dimension',
    'idx_rule_evaluations_dataset',
    'idx_anomaly_runs_dataset',
}

DATASET_COLUMNS = {
    'id', 'name', 'original_filename', 'stored_filename', 'raw_path',
    'cleaned_path', 'file_size', 'encoding', 'delimiter', 'row_count',
    'column_count', 'columns_json', 'schema_json', 'missing_values',
    'duplicate_count', 'invalid_dates', 'invalid_numeric', 'quality_score',
    'completeness', 'status', 'quality_json', 'processing_mode', 'owner_id',
    'created_at', 'updated_at',
}

JOB_COLUMNS = {
    'id', 'dataset_id', 'job_type', 'mode', 'execution_mode', 'status',
    'progress', 'created_at', 'started_at', 'completed_at', 'duration_seconds',
    'hadoop_app_id', 'output_path', 'quarantine_path', 'summary_json',
    'config_json', 'logs', 'error',
}

DATASET_SQL = (
    'INSERT INTO datasets (id, name, original_filename, stored_filename, '
    'raw_path, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)'
)

JOB_SQL = (
    'INSERT INTO jobs (id, dataset_id, created_at, status, error, completed_at) '
    'VALUES (?, ?, ?, ?, ?, ?)'
)


def _dataset_values(dataset_id='ds-1', status='uploaded',
                    updated_at='2024-01-01T00:00:00+00:00'):
    return (dataset_id, 'Sample', 'sample.csv', 'stored.csv', 'raw/sample.csv',
            status, '2024-01-01T00:00:00+00:00', updated_at)


def _tables(adapter, db_path):
    rows = adapter.query_all(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'",
        (), db_path,
    )
    return {row['name'] for row in rows}


def _indexes(adapter, db_path):
    rows = adapter.query_all(
        "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'",
        (), db_path,
    )
    return {row['name'] for row in rows}


def _columns(adapter, db_path, table):
    return {row['name'] for row in adapter.query_all(f'PRAGMA table_info({table})', (), db_path)}


@pytest.fixture()
def adapter():
    return SQLiteAdapter()


@pytest.fixture()
def db_path(tmp_path, adapter):
    path = tmp_path / 'adapter.db'
    adapter.initialise(path)
    return path


# --------------------------------------------------------------------------
# Schema
# --------------------------------------------------------------------------
def test_schema_creates_the_seven_existing_tables(adapter, db_path):
    assert _tables(adapter, db_path) == EXPECTED_TABLES


def test_schema_creates_the_existing_indexes(adapter, db_path):
    assert _indexes(adapter, db_path) == EXPECTED_INDEXES


def test_schema_keeps_the_expected_columns(adapter, db_path):
    assert _columns(adapter, db_path, 'datasets') == DATASET_COLUMNS
    assert _columns(adapter, db_path, 'jobs') == JOB_COLUMNS
    assert 'execution_mode' in _columns(adapter, db_path, 'jobs')


def test_foreign_keys_are_declared(adapter, db_path):
    for table in ('jobs', 'dataset_profiles', 'rule_evaluations', 'anomaly_runs'):
        rows = adapter.query_all(f'PRAGMA foreign_key_list({table})', (), db_path)
        assert rows, f'{table} must declare a foreign key'
        assert {row['table'] for row in rows} == {'datasets'}

    # reports.dataset_id intentionally has no foreign key (deleted explicitly).
    assert adapter.query_all('PRAGMA foreign_key_list(reports)', (), db_path) == []


def test_unique_constraint_on_dataset_profiles(adapter, db_path):
    with pytest.raises(sqlite3.IntegrityError):
        adapter.execute(DATASET_SQL, _dataset_values(), db_path)
        adapter.insert_row('dataset_profiles', {
            'id': 'p1', 'dataset_id': 'ds-1', 'source': 'original',
            'generated_at': '2024-01-01T00:00:00+00:00',
        }, db_path)
        adapter.insert_row('dataset_profiles', {
            'id': 'p2', 'dataset_id': 'ds-1', 'source': 'original',
            'generated_at': '2024-01-02T00:00:00+00:00',
        }, db_path)


# --------------------------------------------------------------------------
# Connection policy
# --------------------------------------------------------------------------
def test_connection_enables_wal_and_foreign_keys(adapter, db_path):
    conn = adapter.connect(db_path)
    try:
        assert str(conn.execute('PRAGMA journal_mode').fetchone()[0]).lower() == 'wal'
        assert conn.execute('PRAGMA foreign_keys').fetchone()[0] == 1
        assert conn.row_factory is sqlite3.Row
    finally:
        conn.close()


def test_connect_creates_parent_directories_and_custom_path(adapter, tmp_path):
    path = tmp_path / 'nested' / 'deeper' / 'custom.db'
    conn = adapter.connect(path)
    try:
        assert path.exists()
        assert path.parent.is_dir()
    finally:
        conn.close()


def test_foreign_keys_are_enforced(adapter, db_path):
    with pytest.raises(sqlite3.IntegrityError):
        adapter.execute(
            JOB_SQL, ('job-1', 'missing-dataset', 'now', 'queued', None, None), db_path,
        )


def test_committed_writes_are_visible_to_later_connections(adapter, db_path):
    adapter.execute(DATASET_SQL, _dataset_values(), db_path)
    row = adapter.query_one('SELECT id FROM datasets WHERE id = ?', ('ds-1',), db_path)
    assert row['id'] == 'ds-1'

    conn = adapter.connect(db_path)
    try:
        count = conn.execute('SELECT COUNT(*) FROM datasets').fetchone()[0]
        assert count == 1
    finally:
        conn.close()


def test_writes_use_separate_connections(adapter, db_path):
    first = adapter.connect(db_path)
    second = adapter.connect(db_path)
    try:
        assert first is not second
    finally:
        first.close()
        second.close()


# --------------------------------------------------------------------------
# execute return semantics
# --------------------------------------------------------------------------
def test_execute_return_values(adapter, db_path):
    adapter.execute('CREATE TABLE ret (id TEXT PRIMARY KEY, value TEXT)', (), db_path)

    assert adapter.execute('INSERT INTO ret (id, value) VALUES (?, ?)', ('a', 'x'), db_path) == 1
    assert adapter.execute('INSERT INTO ret (id, value) VALUES (?, ?)', ('b', 'y'), db_path) == 1

    assert adapter.execute(
        'UPDATE ret SET value = ? WHERE id = ?', ('new', 'a'), db_path) == 1
    assert adapter.execute(
        'UPDATE ret SET value = ? WHERE id IN (?, ?)', ('z', 'a', 'b'), db_path) == 2
    assert adapter.execute(
        'UPDATE ret SET value = ? WHERE id = ?', ('nope', 'missing'), db_path) == 0

    assert adapter.execute('DELETE FROM ret WHERE id = ?', ('a',), db_path) == 1
    assert adapter.execute('DELETE FROM ret WHERE id = ?', ('missing',), db_path) == 0
    assert adapter.execute('DELETE FROM ret WHERE id IN (?, ?)', ('a', 'b'), db_path) == 1
    assert adapter.execute('DELETE FROM ret', (), db_path) == 0


def test_insert_row_json_encodes_dicts_and_lists(adapter, db_path):
    adapter.execute(DATASET_SQL, _dataset_values(), db_path)
    adapter.insert_row('datasets', {
        'id': 'ds-2',
        'name': 'JSON',
        'original_filename': 'a.csv',
        'stored_filename': 'b.csv',
        'raw_path': 'raw/a.csv',
        'columns_json': ['a', 'b'],
        'schema_json': {'a': 'int'},
        'created_at': '2024-01-01T00:00:00+00:00',
        'updated_at': '2024-01-01T00:00:00+00:00',
    }, db_path)

    row = adapter.query_one('SELECT columns_json, schema_json FROM datasets WHERE id = ?',
                            ('ds-2',), db_path)
    assert row['columns_json'] == '["a", "b"]'
    assert row['schema_json'] == '{"a": "int"}'


def test_update_row_encodes_json_and_keeps_none(adapter, db_path):
    adapter.execute(DATASET_SQL, _dataset_values(), db_path)
    adapter.update_row('datasets', 'ds-1', {
        'columns_json': ['x'],
        'quality_score': None,
        'cleaned_path': 'clean.csv',
    }, db_path=db_path)

    row = adapter.query_one(
        'SELECT columns_json, quality_score, cleaned_path FROM datasets WHERE id = ?',
        ('ds-1',), db_path,
    )
    assert row['columns_json'] == '["x"]'
    assert row['quality_score'] is None
    assert row['cleaned_path'] == 'clean.csv'


def test_upsert_on_dataset_profiles(adapter, db_path):
    adapter.execute(DATASET_SQL, _dataset_values(), db_path)
    sql = """
        INSERT INTO dataset_profiles
            (id, dataset_id, source, source_path, source_mtime, rows, columns,
             profile_json, generated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(dataset_id, source) DO UPDATE SET
            source_path = excluded.source_path,
            source_mtime = excluded.source_mtime,
            rows = excluded.rows,
            columns = excluded.columns,
            profile_json = excluded.profile_json,
            generated_at = excluded.generated_at
    """
    adapter.execute(sql, ('p1', 'ds-1', 'original', 'a.csv', 1.0, 10, 2, '{}',
                          '2024-01-01T00:00:00+00:00'), db_path)
    adapter.execute(sql, ('p2', 'ds-1', 'original', 'b.csv', 2.0, 20, 3, '{"r": 1}',
                          '2024-01-02T00:00:00+00:00'), db_path)

    rows = adapter.query_all('SELECT * FROM dataset_profiles', (), db_path)
    assert len(rows) == 1
    assert rows[0]['source_path'] == 'b.csv'
    assert rows[0]['rows'] == 20
    assert rows[0]['profile_json'] == '{"r": 1}'


# --------------------------------------------------------------------------
# Legacy upgrade
# --------------------------------------------------------------------------
def test_legacy_database_gains_execution_mode_column_and_backfill(adapter, tmp_path):
    db_path = tmp_path / 'legacy.db'
    conn = adapter.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE datasets (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'uploaded',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'local',
                status TEXT NOT NULL DEFAULT 'queued',
                created_at TEXT NOT NULL,
                completed_at TEXT,
                error TEXT
            );
            """
        )
        conn.execute(
            'INSERT INTO jobs (id, dataset_id, mode, status, created_at) '
            "VALUES ('job-hadoop', 'ds-1', 'hadoop', 'completed', '2024-01-01T00:00:00+00:00')"
        )
        conn.execute(
            'INSERT INTO jobs (id, dataset_id, mode, status, created_at) '
            "VALUES ('job-local', 'ds-1', 'local', 'failed', '2024-01-01T00:00:00+00:00')"
        )
        conn.commit()
    finally:
        conn.close()

    adapter.initialise(db_path)

    assert 'execution_mode' in _columns(adapter, db_path, 'jobs')
    rows = {row['id']: row for row in adapter.query_all('SELECT * FROM jobs', (), db_path)}
    assert rows['job-hadoop']['execution_mode'] == 'hadoop'
    assert rows['job-local']['execution_mode'] == 'local'
    # Finished jobs are not resurrected by the upgrade.
    assert rows['job-local']['status'] == 'failed'

    # The upgrade is idempotent.
    adapter.initialise(db_path)
    assert {row['id'] for row in adapter.query_all('SELECT * FROM jobs', (), db_path)} == {
        'job-hadoop', 'job-local',
    }


# --------------------------------------------------------------------------
# Startup recovery
# --------------------------------------------------------------------------
def test_recovery_marks_interrupted_jobs_failed(adapter, db_path):
    adapter.execute(DATASET_SQL, _dataset_values(), db_path)
    adapter.execute(JOB_SQL, ('job-queued', 'ds-1', '2024-01-01T00:00:00+00:00',
                              'queued', None, None), db_path)
    adapter.execute(JOB_SQL, ('job-running', 'ds-1', '2024-01-01T00:00:00+00:00',
                              'running', None, None), db_path)

    adapter.initialise(db_path)

    for job_id in ('job-queued', 'job-running'):
        row = adapter.query_one('SELECT * FROM jobs WHERE id = ?', (job_id,), db_path)
        assert row['status'] == 'failed'
        assert row['error'] == 'Interrupted by application restart'
        assert row['completed_at'] is not None
        datetime.strptime(row['completed_at'], '%Y-%m-%d %H:%M:%S')


def test_recovery_preserves_existing_error_and_completed_at(adapter, db_path):
    adapter.execute(DATASET_SQL, _dataset_values(), db_path)
    adapter.execute(JOB_SQL, ('job-running', 'ds-1', '2024-01-01T00:00:00+00:00',
                              'running', 'worker crashed', '2024-02-02T02:02:02+00:00'),
                    db_path)

    adapter.initialise(db_path)

    row = adapter.query_one('SELECT * FROM jobs WHERE id = ?', ('job-running',), db_path)
    assert row['status'] == 'failed'
    assert row['error'] == 'worker crashed'
    assert row['completed_at'] == '2024-02-02T02:02:02+00:00'


@pytest.mark.parametrize('status', ['completed', 'failed', 'cancelled'])
def test_recovery_leaves_terminal_jobs_untouched(adapter, db_path, status):
    adapter.execute(DATASET_SQL, _dataset_values(), db_path)
    adapter.execute(JOB_SQL, ('job-done', 'ds-1', '2024-01-01T00:00:00+00:00',
                              status, 'original error', '2024-01-02T00:00:00+00:00'),
                    db_path)

    adapter.initialise(db_path)

    row = adapter.query_one('SELECT * FROM jobs WHERE id = ?', ('job-done',), db_path)
    assert row['status'] == status
    assert row['error'] == 'original error'
    assert row['completed_at'] == '2024-01-02T00:00:00+00:00'


def test_recovery_marks_processing_datasets_failed(adapter, db_path):
    adapter.execute(DATASET_SQL, _dataset_values('ds-processing', 'processing',
                                                 '2024-01-01T00:00:00+00:00'), db_path)
    adapter.execute(DATASET_SQL, _dataset_values('ds-uploaded', 'uploaded',
                                                 '2024-01-01T00:00:00+00:00'), db_path)

    adapter.initialise(db_path)

    processing = adapter.query_one('SELECT * FROM datasets WHERE id = ?',
                                   ('ds-processing',), db_path)
    assert processing['status'] == 'failed'
    assert re.match(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$', processing['updated_at'])

    uploaded = adapter.query_one('SELECT * FROM datasets WHERE id = ?',
                                 ('ds-uploaded',), db_path)
    assert uploaded['status'] == 'uploaded'
    assert uploaded['updated_at'] == '2024-01-01T00:00:00+00:00'


def test_initialise_is_idempotent_and_does_not_deadlock(adapter, db_path):
    adapter.initialise(db_path)
    adapter.initialise(db_path)
    assert _tables(adapter, db_path) == EXPECTED_TABLES


# --------------------------------------------------------------------------
# Concurrency
# --------------------------------------------------------------------------
def test_concurrent_writes_are_serialised(adapter, db_path):
    adapter.execute('CREATE TABLE counter (id INTEGER PRIMARY KEY, value TEXT)', (), db_path)
    errors = []
    threads = []

    def worker(worker_id):
        try:
            for index in range(10):
                adapter.execute(
                    'INSERT INTO counter (value) VALUES (?)',
                    (f'{worker_id}-{index}',),
                    db_path,
                )
        except Exception as exc:  # noqa: BLE001 - reported to the assertion below
            errors.append(exc)

    for worker_id in range(8):
        thread = threading.Thread(target=worker, args=(worker_id,))
        threads.append(thread)
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive(), 'writer thread deadlocked'

    assert errors == []
    row = adapter.query_one('SELECT COUNT(*) AS total FROM counter', (), db_path)
    assert row['total'] == 80
