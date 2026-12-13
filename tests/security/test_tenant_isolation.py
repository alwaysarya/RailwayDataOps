"""Cross-user tenant isolation for every dataset-scoped resource.

Each test authenticates as a real allow-listed identity by injecting a token
verifier, so the same code path as production runs (the testing bypass is
disabled for these tests).

Security contract:
* uploads store the verified user's immutable ID as ``owner_id``;
* every dataset-scoped resource is reachable only by its owner;
* cross-user access returns 404 and never reveals existence;
* legacy ``owner_id IS NULL`` rows are invisible to ordinary users;
* administrators may override, but the override is written to the audit log.
"""
import io
import logging

import pytest
from werkzeug.datastructures import FileStorage

from backend.core import database
from backend.services import dataset_service

SAMPLE = (
    "train_id,train_name,station,arrival_time,departure_time,platform,"
    "delay_minutes,passengers,status\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,,15,20,Delayed\n"
).encode('utf-8')

USER_A = 'user-a'
USER_B = 'user-b'
ADMIN = 'admin-1'


@pytest.fixture()
def tenant_app(app):
    """The shared app configured for real bearer-token authentication."""
    previous = {key: app.config.get(key) for key in (
        'TESTING', 'AUTH_TESTING_BYPASS', 'AUTH_REQUIRED', 'AUTH_ALLOWED_USER_IDS',
        'AUTH_ADMIN_USER_IDS', 'AUTH_VERIFIER',
    )}
    app.config.update(
        TESTING=True,
        AUTH_REQUIRED=True,
        AUTH_TESTING_BYPASS=False,
        AUTH_ALLOWED_USER_IDS=[USER_A, USER_B],
        AUTH_ADMIN_USER_IDS=[ADMIN],
        AUTH_VERIFIER=lambda token: {'sub': token, 'email': f'{token}@example.test'},
    )
    yield app
    app.config.update(previous)


def _client(app, user):
    client = app.test_client()
    client.environ_base['HTTP_AUTHORIZATION'] = f'Bearer {user}'
    return client


@pytest.fixture()
def as_a(tenant_app):
    return _client(tenant_app, USER_A)


@pytest.fixture()
def as_b(tenant_app):
    return _client(tenant_app, USER_B)


@pytest.fixture()
def as_admin(tenant_app):
    return _client(tenant_app, ADMIN)


def _upload(client, name='owned.csv'):
    response = client.post(
        '/api/v1/uploads',
        data={'file': (io.BytesIO(SAMPLE), name)},
        content_type='multipart/form-data',
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    return response.get_json()['data']['dataset']


def _legacy_dataset():
    """Create an owner-less dataset through the trusted in-process path."""
    return dataset_service.create_dataset(
        FileStorage(stream=io.BytesIO(SAMPLE), filename='legacy.csv')
    )


def test_upload_records_verified_owner_and_hides_it(as_a):
    dataset = _upload(as_a)
    row = database.query_one('SELECT owner_id FROM datasets WHERE id = ?', (dataset['id'],))
    assert row['owner_id'] == USER_A
    assert 'owner_id' not in dataset


def test_listing_is_owner_scoped(as_a, as_b):
    mine = _upload(as_a, 'a.csv')
    theirs = _upload(as_b, 'b.csv')

    a_listing = as_a.get('/api/v1/datasets').get_json()['data']
    b_listing = as_b.get('/api/v1/datasets').get_json()['data']
    assert [d['id'] for d in a_listing['datasets']] == [mine['id']]
    assert [d['id'] for d in b_listing['datasets']] == [theirs['id']]


@pytest.mark.parametrize('path', [
    '/api/v1/datasets/{id}',
    '/api/v1/datasets/{id}/quality',
    '/api/v1/datasets/{id}/preview',
    '/api/v1/datasets/{id}/download/original',
    '/api/v1/datasets/{id}/download/cleaned',
    '/api/v1/datasets/{id}/profile',
    '/api/v1/datasets/{id}/rules/evaluation',
    '/api/v1/datasets/{id}/rules/history',
    '/api/v1/datasets/{id}/anomalies',
    '/api/v1/datasets/{id}/anomalies/history',
    '/api/v1/datasets/{id}/comparison',
    '/api/v1/datasets/{id}/comparison/runs',
    '/api/v1/datasets/{id}/lineage',
    '/api/v1/datasets/{id}/lineage/history',
    '/api/v1/datasets/{id}/lineage/export',
    '/api/v1/analytics/charts?dataset_id={id}',
    '/api/v1/distributed/readiness?dataset_id={id}',
    '/api/v1/distributed/runs?dataset_id={id}',
])
def test_cross_user_dataset_resources_return_404(as_a, as_b, path):
    dataset = _upload(as_a)
    response = as_b.get(path.format(id=dataset['id']))
    assert response.status_code == 404, response.get_data(as_text=True)
    assert dataset['id'] not in response.get_data(as_text=True)


def test_cross_user_cleaning_preview_returns_404(as_a, as_b):
    dataset = _upload(as_a)
    response = as_b.post('/api/v1/cleaning/preview', json={'dataset_id': dataset['id']})
    assert response.status_code == 404


def test_owner_can_use_own_resources(as_a):
    dataset = _upload(as_a)
    assert as_a.get(f"/api/v1/datasets/{dataset['id']}").status_code == 200
    assert as_a.get(f"/api/v1/datasets/{dataset['id']}/profile").status_code == 200
    assert as_a.get(f"/api/v1/datasets/{dataset['id']}/preview").status_code == 200


def test_jobs_are_owner_scoped(tenant_app, as_a, as_b, wait_for_job):
    dataset = _upload(as_a)
    response = as_a.post('/api/v1/jobs', json={'dataset_id': dataset['id'], 'mode': 'local'})
    assert response.status_code == 201, response.get_data(as_text=True)
    job = response.get_json()['data']['job']
    wait_for_job(job['id'])

    assert as_b.get(f"/api/v1/jobs/{job['id']}").status_code == 404
    assert as_b.get(f"/api/v1/jobs/{job['id']}/output").status_code == 404
    assert as_b.post(f"/api/v1/jobs/{job['id']}/cancel").status_code == 404
    assert as_b.get(f"/api/v1/jobs/{job['id']}/distributed").status_code == 404
    assert as_b.get('/api/v1/jobs').get_json()['data']['count'] == 0
    assert as_b.get(
        f"/api/v1/jobs?dataset_id={dataset['id']}"
    ).status_code == 404
    assert as_b.post('/api/v1/jobs', json={'dataset_id': dataset['id']}).status_code == 404

    assert as_a.get(f"/api/v1/jobs/{job['id']}").status_code == 200


def test_reports_are_owner_scoped(as_a, as_b):
    dataset = _upload(as_a)
    response = as_a.post('/api/v1/reports', json={'dataset_id': dataset['id']})
    assert response.status_code == 201, response.get_data(as_text=True)
    report = response.get_json()['data']['report']

    assert as_b.get(f"/api/v1/reports/{report['id']}").status_code == 404
    assert as_b.get(f"/api/v1/reports/{report['id']}/download").status_code == 404
    assert as_b.get('/api/v1/reports').get_json()['data']['count'] == 0
    assert as_b.get('/api/v1/reports?dataset_id=' + dataset['id']).status_code == 404
    assert as_b.post('/api/v1/reports', json={'dataset_id': dataset['id']}).status_code == 404

    assert as_a.get(f"/api/v1/reports/{report['id']}").status_code == 200


def test_global_lineage_history_is_owner_scoped(as_a, as_b):
    dataset = _upload(as_a)
    history = as_b.get('/api/v1/lineage/history').get_json()['data']
    assert history['count'] == 0
    assert as_b.get('/api/v1/lineage/history?dataset_id=' + dataset['id']).status_code == 404


def test_delete_is_owner_scoped(as_a, as_b):
    dataset = _upload(as_a)
    assert as_b.delete(f"/api/v1/datasets/{dataset['id']}").status_code == 404
    assert database.query_one('SELECT id FROM datasets WHERE id = ?', (dataset['id'],))
    assert as_a.delete(f"/api/v1/datasets/{dataset['id']}").status_code == 200


def test_legacy_unowned_dataset_is_invisible_to_users(as_a, as_b):
    legacy = _legacy_dataset()
    assert database.query_one(
        'SELECT owner_id FROM datasets WHERE id = ?', (legacy['id'],))['owner_id'] is None

    assert as_b.get(f"/api/v1/datasets/{legacy['id']}").status_code == 404
    assert as_a.get(f"/api/v1/datasets/{legacy['id']}").status_code == 404
    assert as_a.get('/api/v1/datasets').get_json()['data']['count'] == 0


def test_admin_override_is_explicit_and_audited(tenant_app, as_a, as_admin, caplog):
    dataset = _upload(as_a)
    caplog.set_level(logging.INFO, logger='railguard.audit')

    response = as_admin.get(f"/api/v1/datasets/{dataset['id']}")
    assert response.status_code == 200
    assert any(
        'admin_override' in record.getMessage() and dataset['id'] in record.getMessage()
        for record in caplog.records
    ), [record.getMessage() for record in caplog.records]


def test_admin_legacy_access_is_audited(as_admin, caplog):
    legacy = _legacy_dataset()
    caplog.set_level(logging.INFO, logger='railguard.audit')
    assert as_admin.get(f"/api/v1/datasets/{legacy['id']}").status_code == 200
    assert any('legacy-unowned' in record.getMessage() for record in caplog.records)
