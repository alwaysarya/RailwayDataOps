"""PostgreSQL-backed API authentication and tenant-isolation acceptance.

This is the repeatable two-user acceptance test: it runs the real Flask
application against a disposable PostgreSQL database, with real (non-bypassed)
authentication and two allow-listed identities plus one administrator. Tokens
are resolved by an injected verifier, so the production authorisation path
(allow-list, server-derived role, ownership predicates) runs without needing an
external identity provider.

Requires ``TEST_POSTGRES_URL`` pointing at a **disposable** database. Every run
creates a randomly named schema, applies the real migrations inside it and drops
the schema afterwards, so a shared developer database is never mutated.

CI runs this file in the ``postgres`` job; locally it is skipped when
``TEST_POSTGRES_URL`` is unset.
"""
from __future__ import annotations

import io
import logging
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import pytest

from backend.app.factory import create_app
from backend.core.config import BaseConfig
from backend.core.db import reset_adapter
from backend.core.db.migrations import apply_migrations

psycopg = pytest.importorskip('psycopg')

pytestmark = pytest.mark.postgres

USER_A = 'aaaaaaaa-1111-4111-8111-111111111111'
USER_B = 'bbbbbbbb-2222-4222-8222-222222222222'
ADMIN = 'cccccccc-3333-4333-8333-333333333333'
UNKNOWN = 'dddddddd-4444-4444-8444-444444444444'

TOKENS = {
    'tok-a': {'sub': USER_A, 'email': 'user-a@example.test'},
    'tok-b': {'sub': USER_B, 'email': 'user-b@example.test'},
    'tok-admin': {'sub': ADMIN, 'email': 'admin@example.test'},
    'tok-unknown': {'sub': UNKNOWN, 'email': 'stranger@example.test'},
}

CSV = (
    'train_id,train_name,station,arrival_time,departure_time,platform,'
    'delay_minutes,passengers,status\n'
    '1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n'
    '1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n'
    '2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,,15,notanumber,Delayed\n'
    '3,Express,Chennai,notadate,2024-01-01 12:10,2,,200,Weird\n'
).encode('utf-8')


def _scoped_url(url: str, schema: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query['options'] = f'-c search_path={schema}'
    encoded = urlencode(query, quote_via=quote)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, encoded, parts.fragment))


def _verifier(token: str):
    claims = TOKENS.get(token)
    if claims is None:
        raise ValueError('invalid local acceptance token')
    now = int(time.time())
    return {
        **claims,
        'aud': 'authenticated',
        'iss': 'https://example.supabase.co/auth/v1',
        'iat': now,
        'exp': now + 3600,
    }


def _headers(token: str) -> dict:
    return {'Authorization': f'Bearer {token}'}


def _upload(client, token: str, filename: str) -> dict:
    response = client.post(
        '/api/v1/uploads',
        data={'file': (io.BytesIO(CSV), filename)},
        content_type='multipart/form-data',
        headers=_headers(token),
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    return response.get_json()['data']['dataset']


@pytest.fixture(scope='module')
def pg_api():
    url = os.environ.get('TEST_POSTGRES_URL', '').strip()
    if not url:
        pytest.skip('TEST_POSTGRES_URL is not set')

    try:
        admin = psycopg.connect(url, autocommit=True, connect_timeout=10,
                                application_name='railguard-api-acceptance')
    except Exception as exc:  # noqa: BLE001 - absence of a server means skip
        pytest.skip(f'PostgreSQL is not reachable ({type(exc).__name__})')

    schema = 'rg_api_' + uuid.uuid4().hex[:12]
    admin.execute(f'CREATE SCHEMA {schema}')

    storage = Path(tempfile.mkdtemp(prefix='railguard-api-acceptance-'))
    saved = {
        name: getattr(BaseConfig, name)
        for name in (
            'DATABASE_URL', 'DATABASE_PATH', 'DATABASE_AUTO_MIGRATE', 'ENV',
            'DATABASE_POOL_MIN', 'DATABASE_POOL_MAX', 'DATABASE_POOL_TIMEOUT',
            'DATABASE_CONNECT_TIMEOUT', 'DATABASE_STATEMENT_TIMEOUT_MS',
            'DATABASE_IDLE_TRANSACTION_TIMEOUT_MS', 'DATABASE_MAX_LIFETIME',
            'DATABASE_MAX_IDLE', 'DATABASE_SSL_MODE',
            'DATABASE_DISABLE_PREPARED_STATEMENTS',
            'UPLOAD_DIR', 'PROCESSED_DIR', 'QUARANTINE_DIR', 'INTERIM_DIR',
            'OUTPUT_DIR', 'EXPORT_DIR',
        )
    }

    scoped = _scoped_url(url, schema)
    reset_adapter()
    with psycopg.connect(scoped, autocommit=True, connect_timeout=10) as connection:
        assert apply_migrations(connection) == ['0001']

    BaseConfig.DATABASE_URL = scoped
    BaseConfig.DATABASE_PATH = storage / 'never.sqlite3'
    BaseConfig.DATABASE_AUTO_MIGRATE = False
    BaseConfig.ENV = 'testing'
    BaseConfig.DATABASE_POOL_MIN = 1
    BaseConfig.DATABASE_POOL_MAX = 3
    BaseConfig.DATABASE_POOL_TIMEOUT = 5
    BaseConfig.DATABASE_CONNECT_TIMEOUT = 5
    BaseConfig.DATABASE_STATEMENT_TIMEOUT_MS = 15000
    BaseConfig.DATABASE_IDLE_TRANSACTION_TIMEOUT_MS = 15000
    BaseConfig.DATABASE_MAX_LIFETIME = 300
    BaseConfig.DATABASE_MAX_IDLE = 60
    BaseConfig.DATABASE_SSL_MODE = ''
    BaseConfig.DATABASE_DISABLE_PREPARED_STATEMENTS = False
    BaseConfig.UPLOAD_DIR = storage / 'raw'
    BaseConfig.PROCESSED_DIR = storage / 'processed'
    BaseConfig.QUARANTINE_DIR = storage / 'quarantine'
    BaseConfig.INTERIM_DIR = storage / 'interim'
    BaseConfig.OUTPUT_DIR = storage / 'reports'
    BaseConfig.EXPORT_DIR = storage / 'exports'
    BaseConfig.ensure_dirs()

    app = create_app('testing')
    # Keep TESTING for Flask's convenience, but turn the auth bypass off so the
    # real guard, allow-list and role derivation run for every request.
    app.config.update(
        AUTH_REQUIRED=True,
        AUTH_TESTING_BYPASS=False,
        AUTH_ALLOWED_USER_IDS=[USER_A, USER_B],
        AUTH_ADMIN_USER_IDS=[ADMIN],
        AUTH_VERIFIER=_verifier,
    )

    try:
        yield app
    finally:
        reset_adapter()
        try:
            admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
        finally:
            admin.close()
            for name, value in saved.items():
                setattr(BaseConfig, name, value)
            reset_adapter()
            shutil.rmtree(storage, ignore_errors=True)


@pytest.fixture()
def client(pg_api):
    return pg_api.test_client()


def test_unauthenticated_and_malformed_requests_are_rejected(client):
    assert client.get('/api/v1/datasets').status_code == 401
    assert client.get('/api/v1/datasets', headers={'Authorization': 'Token abc'}).status_code == 401
    assert client.get('/api/v1/datasets', headers=_headers('not-a-token')).status_code == 401
    denied = client.get('/api/v1/datasets', headers=_headers('tok-unknown'))
    assert denied.status_code == 403
    assert denied.headers.get('X-RailGuard-Access') == 'denied'


def test_health_reports_postgresql(client):
    payload = client.get('/health').get_json()
    assert payload['database_backend'] == 'postgresql'
    assert payload['database'] == 'ok'
    assert client.get('/ready').status_code == 200


def test_two_users_cannot_read_or_delete_each_others_resources(client):
    dataset_a = _upload(client, 'tok-a', 'acceptance_a.csv')
    dataset_b = _upload(client, 'tok-b', 'acceptance_b.csv')

    list_a = client.get('/api/v1/datasets', headers=_headers('tok-a')).get_json()['data']
    list_b = client.get('/api/v1/datasets', headers=_headers('tok-b')).get_json()['data']
    assert dataset_a['id'] in [d['id'] for d in list_a['datasets']]
    assert dataset_b['id'] not in [d['id'] for d in list_a['datasets']]
    assert dataset_b['id'] in [d['id'] for d in list_b['datasets']]
    assert dataset_a['id'] not in [d['id'] for d in list_b['datasets']]

    for path in (
        f"/api/v1/datasets/{dataset_a['id']}",
        f"/api/v1/datasets/{dataset_a['id']}/quality",
        f"/api/v1/datasets/{dataset_a['id']}/preview",
        f"/api/v1/datasets/{dataset_a['id']}/profile",
        f"/api/v1/datasets/{dataset_a['id']}/download/original",
    ):
        assert client.get(path, headers=_headers('tok-b')).status_code == 404
        assert client.get(path, headers=_headers('tok-a')).status_code == 200

    assert client.delete(
        f"/api/v1/datasets/{dataset_a['id']}", headers=_headers('tok-b')
    ).status_code == 404
    assert client.get(
        f"/api/v1/datasets/{dataset_a['id']}", headers=_headers('tok-a')
    ).status_code == 200


def test_cross_user_processing_and_reports_return_404(client):
    dataset_a = _upload(client, 'tok-a', 'acceptance_jobs.csv')
    assert client.post(
        '/api/v1/jobs',
        json={'dataset_id': dataset_a['id'], 'mode': 'local'},
        headers=_headers('tok-b'),
    ).status_code == 404

    started = client.post(
        '/api/v1/jobs',
        json={'dataset_id': dataset_a['id'], 'mode': 'local'},
        headers=_headers('tok-a'),
    )
    assert started.status_code == 201, started.get_data(as_text=True)
    job_id = started.get_json()['data']['job']['id']

    deadline = time.time() + 90
    while time.time() < deadline:
        job = client.get(
            f'/api/v1/jobs/{job_id}', headers=_headers('tok-a')
        ).get_json()['data']['job']
        if job['status'] in ('completed', 'failed', 'cancelled'):
            break
        time.sleep(0.25)
    assert job['status'] == 'completed', job
    assert client.get(f'/api/v1/jobs/{job_id}', headers=_headers('tok-b')).status_code == 404
    assert client.get(
        f'/api/v1/jobs/{job_id}/output', headers=_headers('tok-b')
    ).status_code == 404
    assert client.get(
        f'/api/v1/jobs/{job_id}/output', headers=_headers('tok-a')
    ).status_code == 200

    assert client.post(
        '/api/v1/reports',
        json={'dataset_id': dataset_a['id'], 'format': 'json'},
        headers=_headers('tok-b'),
    ).status_code == 404
    created = client.post(
        '/api/v1/reports',
        json={'dataset_id': dataset_a['id'], 'format': 'json'},
        headers=_headers('tok-a'),
    )
    assert created.status_code == 201, created.get_data(as_text=True)
    report_id = created.get_json()['data']['report']['id']
    assert client.get(f'/api/v1/reports/{report_id}', headers=_headers('tok-b')).status_code == 404
    assert client.get(
        f'/api/v1/reports/{report_id}/download', headers=_headers('tok-b')
    ).status_code == 404


def test_admin_override_is_explicit_and_audited(client, caplog):
    dataset_a = _upload(client, 'tok-a', 'acceptance_admin.csv')
    caplog.set_level(logging.INFO, logger='railguard.audit')

    response = client.get(
        f"/api/v1/datasets/{dataset_a['id']}", headers=_headers('tok-admin')
    )
    assert response.status_code == 200
    messages = [record.getMessage() for record in caplog.records]
    assert any(
        'admin_override' in message
        and f'actor={ADMIN}' in message
        and dataset_a['id'] in message
        for message in messages
    ), messages

    assert client.get(
        '/api/v1/system/status', headers=_headers('tok-a')
    ).status_code == 403


def test_dataset_pagination_stays_inside_the_tenant(client):
    for index in range(4):
        _upload(client, 'tok-a', f'acceptance_page_{index}.csv')

    page1 = client.get(
        '/api/v1/datasets?limit=2&offset=0', headers=_headers('tok-a')
    ).get_json()['data']
    page2 = client.get(
        '/api/v1/datasets?limit=2&offset=2', headers=_headers('tok-a')
    ).get_json()['data']
    page3 = client.get(
        '/api/v1/datasets?limit=2&offset=4', headers=_headers('tok-a')
    ).get_json()['data']

    ids1 = [d['id'] for d in page1['datasets']]
    ids2 = [d['id'] for d in page2['datasets']]
    assert len(ids1) == 2 and len(ids2) == 2
    assert not set(ids1) & set(ids2)
    assert len(set(ids1) | set(ids2)) == 4
    assert page3['count'] == 0
