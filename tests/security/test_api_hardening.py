"""Regression tests for the Phase 1 hardening findings (M1, M2, L1, L4).

These tests describe the security contract of the JSON API:

* server filesystem paths never leave the process,
* unexpected failures are logged server-side but answered generically,
* the legacy client only attaches bearer tokens to same-origin ``/api`` URLs.
"""
from pathlib import Path

import pytest

from backend.api.v1.serializers import public_dataset, public_job, public_report

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_PATH_KEYS = {
    'path',
    'stored_filename',
    'cleaned_path',
    'quarantine_path',
    'output_path',
    'storage_path',
    'artifact_path',
    'raw_path',
}


def _walk(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from _walk(value)
    elif isinstance(node, (list, tuple)):
        for item in node:
            yield from _walk(item)


def _assert_no_server_paths(payload):
    sensitive = {
        key for key in _walk(payload)
        if key in FORBIDDEN_PATH_KEYS or key.endswith('_path')
    }
    assert not sensitive, f'server paths leaked: {sorted(sensitive)}'


# --------------------------------------------------------------------------
# M1 - serialisers must strip server filesystem locations
# --------------------------------------------------------------------------

def test_public_dataset_never_exposes_storage_paths():
    dataset = {
        'id': 'd1',
        'name': 'railway.csv',
        'raw_path': 'C:/secret/raw/railway.csv',
        'cleaned_path': 'C:/secret/processed/railway.csv',
        'stored_filename': 'railway-abc.csv',
        'status': 'completed',
    }
    out = public_dataset(dataset)
    _assert_no_server_paths(out)
    assert out['has_original'] is True
    assert out['has_cleaned'] is False
    assert out['status'] == 'completed'


def test_public_job_strips_paths_recursively_from_nested_summaries():
    job = {
        'id': 'j1',
        'status': 'completed',
        'output_path': 'C:/secret/processed/out.csv',
        'quarantine_path': 'C:/secret/quarantine/rejects.csv',
        'summary': {
            'kept_records': 10,
            'cleaned_path': 'C:/secret/processed/out.csv',
            'quarantine_path': 'C:/secret/quarantine/rejects.csv',
            'artifacts': [{'storage_path': 'C:/secret/processed/out.csv'}],
        },
    }
    out = public_job(job)
    _assert_no_server_paths(out)
    assert out['summary']['kept_records'] == 10
    assert out['has_output'] is True


def test_public_report_strips_its_generated_file_path():
    out = public_report({'id': 'r1', 'format': 'pdf', 'path': 'C:/secret/reports/r1.pdf'})
    _assert_no_server_paths(out)
    assert out['format'] == 'pdf'


def test_dataset_api_payload_has_no_server_paths(client, sample_dataset):
    listing = client.get('/api/v1/datasets').get_json()
    _assert_no_server_paths(listing)

    detail = client.get(f"/api/v1/datasets/{sample_dataset['id']}").get_json()
    _assert_no_server_paths(detail)


def test_job_api_payload_has_no_server_paths(client, sample_dataset, wait_for_job):
    created = client.post(
        '/api/v1/jobs',
        json={'dataset_id': sample_dataset['id'], 'mode': 'local'},
    )
    assert created.status_code == 201
    job_id = created.get_json()['data']['job']['id']
    finished = wait_for_job(job_id)
    assert finished['status'] == 'completed', finished.get('error')

    detail = client.get(f'/api/v1/jobs/{job_id}').get_json()
    _assert_no_server_paths(detail)
    assert detail['data']['job']['has_output'] is True


# --------------------------------------------------------------------------
# M2 - unexpected API failures are generic but correlate to a request ID
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    ('module_name', 'service_name', 'path'),
    [
        ('backend.api.v1.routes.datasets', 'dataset_service', '/api/v1/datasets'),
        ('backend.api.v1.routes.analytics', 'analytics_service', '/api/v1/analytics/overview'),
    ],
)
def test_unexpected_500_never_echoes_exception_details(
    client, monkeypatch, module_name, service_name, path
):
    import importlib

    module = importlib.import_module(module_name)
    service = getattr(module, service_name)

    def explode(*args, **kwargs):
        raise RuntimeError('SECRET token=abc at C:/secret/storage/railguard.db')

    target = {
        'dataset_service': 'list_datasets',
        'analytics_service': 'get_overview',
    }[service_name]
    monkeypatch.setattr(service, target, explode)

    response = client.get(path, headers={'X-Request-Id': 'req-hardening-1'})
    assert response.status_code == 500
    text = response.get_data(as_text=True)
    for leaked in ('SECRET', 'token=abc', 'railguard.db', 'C:/secret'):
        assert leaked not in text
    body = response.get_json()
    assert body['success'] is False
    assert 'request ID: req-hardening-1' in body['error']
    assert response.headers['X-Request-Id'] == 'req-hardening-1'


# --------------------------------------------------------------------------
# L4 - legacy auth helper must only attach tokens to same-origin /api URLs
# --------------------------------------------------------------------------

def test_legacy_auth_script_uses_strict_same_origin_api_detection():
    source = (PROJECT_ROOT / 'static' / 'js' / 'auth.js').read_text(encoding='utf-8')
    assert 'url.origin === window.location.origin' in source
    assert "url.pathname.indexOf('/api/') === 0" in source
    # A plain substring check would attach tokens to external URLs shaped like
    # https://attacker.example/api/steal.
    assert "target.indexOf('/api/')" not in source


@pytest.mark.parametrize(
    'template',
    ['datasets.html', 'dataset_detail.html', 'job_detail.html', 'reports.html'],
)
def test_legacy_download_links_use_the_authenticated_helper(template):
    source = (PROJECT_ROOT / 'templates' / template).read_text(encoding='utf-8')
    assert 'data-auth-download' in source


def test_legacy_upload_sends_the_bearer_token():
    source = (PROJECT_ROOT / 'templates' / 'upload.html').read_text(encoding='utf-8')
    assert "xhr.setRequestHeader('Authorization', 'Bearer ' + token)" in source
    assert 'RailGuardAuth.getAccessToken' in source
