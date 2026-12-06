"""Health, readiness and liveness contract tests.

The endpoints must reflect real dependency state, not return a constant.
"""
from backend.core import database
from backend.core.config import BaseConfig
from backend.core.version import VERSION, version_info


def test_version_metadata_is_consistent():
    info = version_info()
    assert info['version'] == VERSION
    assert info['name'] == 'railway-data-quality-system'
    assert info['build']


def test_health_reports_real_database_probe(client):
    response = client.get('/health')
    assert response.status_code == 200
    body = response.get_json()
    assert body['status'] == 'healthy'
    assert body['database'] == 'ok'
    assert body['checks']['database']['ok'] is True
    assert body['checks']['database']['latency_ms'] >= 0
    assert body['version'] == VERSION


def test_liveness_is_alive(client):
    response = client.get('/live')
    assert response.status_code == 200
    body = response.get_json()
    assert body['status'] == 'alive'
    assert body['version'] == VERSION


def test_readiness_checks_storage_and_database(client):
    response = client.get('/ready')
    assert response.status_code == 200
    body = response.get_json()
    assert body['status'] == 'ready'
    assert body['checks']['database']['ok'] is True
    assert body['checks']['storage']['ok'] is True


def test_health_returns_503_when_database_probe_fails(client, monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError('database unavailable at C:/secret/storage/railguard.db')

    monkeypatch.setattr(database, 'query_one', explode)
    response = client.get('/health')
    assert response.status_code == 503
    body = response.get_json()
    assert body['status'] == 'degraded'
    assert body['checks']['database']['ok'] is False
    # L1: a public health payload must never echo exception text or paths.
    assert body['checks']['database']['detail'] == 'probe failed'
    text = response.get_data(as_text=True)
    assert 'database unavailable' not in text
    assert 'railguard.db' not in text
    assert 'C:/secret' not in text


def test_readiness_returns_503_when_storage_is_missing(client, monkeypatch, tmp_path):
    monkeypatch.setattr(BaseConfig, 'UPLOAD_DIR', str(tmp_path / 'does-not-exist'))
    response = client.get('/ready')
    assert response.status_code == 503
    body = response.get_json()
    assert body['status'] == 'not_ready'
    assert body['checks']['storage']['ok'] is False
    assert 'uploads' in body['checks']['storage']['detail']


def test_health_is_not_blocked_by_request_id_middleware(client):
    response = client.get('/health', headers={'X-Request-Id': 'probe-123'})
    assert response.status_code == 200
    # Health responses are a stable machine contract; extra headers are optional.
    assert response.get_json()['status'] == 'healthy'
