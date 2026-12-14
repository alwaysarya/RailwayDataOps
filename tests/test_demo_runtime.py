import io

from backend.core import database
from backend.core.config import BaseConfig
from backend.services import job_service


def _upload_bytes(client, content=b"a,b\n1,2\n", name="small.csv"):
    return client.post('/api/v1/uploads', data={'file': (io.BytesIO(content), name)}, content_type='multipart/form-data')


def test_demo_upload_limit_rejects_over_5mb(app, client, monkeypatch):
    # App was created earlier in session; enforce limit at both config layers.
    monkeypatch.setitem(app.config, 'MAX_CONTENT_LENGTH', 5 * 1024 * 1024)
    monkeypatch.setattr(BaseConfig, 'MAX_CONTENT_LENGTH', 5 * 1024 * 1024)
    big = b"a,b\n" + (b"1,2\n" * (2 * 1024 * 1024))  # ~8MB, exceeds 5MB demo cap
    resp = _upload_bytes(client, content=big, name="big.csv")
    assert resp.status_code == 413
    body = resp.get_json()
    assert body['success'] is False


def test_max_concurrent_jobs_limit_rejects_second_job(monkeypatch, tmp_path):
    monkeypatch.setattr(BaseConfig, 'MAX_CONCURRENT_JOBS', 1)
    monkeypatch.setattr(BaseConfig, 'ENABLE_HADOOP_INTEGRATION', False)
    now = '2026-01-01T00:00:00+00:00'
    # Two datasets; first has an active job occupying the only slot.
    for ds_id in ('ds1', 'ds2'):
        raw = tmp_path / f'{ds_id}.csv'
        raw.write_text('a,b\n1,2\n', encoding='utf-8')
        database.insert_json_row('datasets', {
            'id': ds_id, 'name': ds_id, 'original_filename': f'{ds_id}.csv', 'stored_filename': f'{ds_id}.csv',
            'raw_path': str(raw), 'cleaned_path': None, 'file_size': raw.stat().st_size,
            'encoding': 'utf-8', 'delimiter': ',', 'row_count': 1, 'column_count': 2,
            'columns_json': ['a', 'b'], 'schema_json': {}, 'missing_values': 0, 'duplicate_count': 0,
            'invalid_dates': 0, 'invalid_numeric': 0, 'quality_score': 100.0, 'completeness': 100.0,
            'status': 'uploaded', 'quality_json': {}, 'owner_id': None, 'created_at': now, 'updated_at': now,
        })
    database.insert_json_row('jobs', {
        'id': 'job-running', 'dataset_id': 'ds1', 'job_type': 'cleaning', 'mode': 'local',
        'execution_mode': 'local', 'status': 'running', 'progress': None, 'created_at': now,
        'logs': '', 'config_json': {}, 'summary_json': {}
    })
    try:
        job_service.create_job('ds2', mode='local', config={}, background=False)
        assert False, 'expected JobError'
    except job_service.JobError as exc:
        assert exc.status_code == 409
        assert 'limited to 1' in exc.message


def test_recover_interrupted_jobs_marks_failed_never_success(tmp_path):
    now = '2026-01-01T00:00:00+00:00'
    raw = tmp_path / 'd.csv'
    raw.write_text('a,b\n1,2\n', encoding='utf-8')
    database.insert_json_row('datasets', {
        'id': 'ds-int', 'name': 'd', 'original_filename': 'd.csv', 'stored_filename': 'd.csv',
        'raw_path': str(raw), 'cleaned_path': None, 'file_size': raw.stat().st_size,
        'encoding': 'utf-8', 'delimiter': ',', 'row_count': 1, 'column_count': 2,
        'columns_json': ['a', 'b'], 'schema_json': {}, 'missing_values': 0, 'duplicate_count': 0,
        'invalid_dates': 0, 'invalid_numeric': 0, 'quality_score': 100.0, 'completeness': 100.0,
        'status': 'uploaded', 'quality_json': {}, 'owner_id': None, 'created_at': now, 'updated_at': now,
    })
    database.insert_json_row('jobs', {
        'id': 'job-interrupted', 'dataset_id': 'ds-int', 'job_type': 'cleaning', 'mode': 'local',
        'execution_mode': 'local', 'status': 'running', 'progress': None, 'created_at': now,
        'started_at': now, 'completed_at': None, 'logs': '', 'config_json': {}, 'summary_json': {},
        'error': None
    })
    changed = job_service.recover_interrupted_jobs()
    assert changed >= 1
    row = database.query_one('SELECT * FROM jobs WHERE id = ?', ('job-interrupted',))
    assert row['status'] == 'failed'
    assert row['status'] != 'completed'
    assert 'Interrupted' in (row.get('error') or '')
    assert row['completed_at'] is not None


def test_demo_profile_validation_requires_safe_limits():
    from backend.core.config_validation import validate_security_config

    class Cfg:
        SECRET_KEY = 'x' * 40
        DEBUG = False
        TESTING = False
        AUTH_REQUIRED = True
        AUTH_TESTING_BYPASS = False
        SUPABASE_URL = 'https://example.supabase.co'
        SUPABASE_ANON_KEY = 'anon'
        SUPABASE_JWKS_URL = 'https://example.supabase.co/auth/v1/.well-known/jwks.json'
        SUPABASE_JWT_ISSUER = 'https://example.supabase.co/auth/v1'
        SUPABASE_JWT_AUDIENCE = 'authenticated'
        AUTH_ALLOWED_USER_IDS = ['u1']
        AUTH_ADMIN_USER_IDS = []
        AUTH_JWT_ALGORITHMS = ['RS256']
        RATE_LIMIT_PER_MINUTE = 30
        TRUST_PROXY_HEADERS = True
        TRUSTED_HOSTS = ['demo.example.com']
        CORS_ORIGINS = ['https://demo.example.com']
        MAX_CONTENT_LENGTH = 6 * 1024 * 1024
        MAX_CONCURRENT_JOBS = 2
        ENABLE_HADOOP_INTEGRATION = True
        DATABASE_URL = 'postgresql://u:p@localhost:5432/db?sslmode=require'
        DATABASE_MIGRATION_URL = 'postgresql://m:p@localhost:5432/db?sslmode=require'
        DATABASE_SSL_MODE = 'require'
        DATABASE_MIGRATIONS_REQUIRED = True
        DATABASE_AUTO_MIGRATE = False

    issues = validate_security_config(Cfg, 'demo')
    keys = {(i.key, i.level) for i in issues}
    assert ('MAX_CONTENT_LENGTH', 'error') in keys
    assert ('MAX_CONCURRENT_JOBS', 'error') in keys
    assert ('ENABLE_HADOOP_INTEGRATION', 'error') in keys
