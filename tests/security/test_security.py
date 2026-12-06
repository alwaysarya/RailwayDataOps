"""Security-focused API and header tests."""
import io
import re


def test_pages_carry_security_headers(client):
    response = client.get('/')
    assert response.status_code == 200
    assert response.headers['X-Content-Type-Options'] == 'nosniff'
    assert response.headers['X-Frame-Options'] == 'SAMEORIGIN'
    assert response.headers['Referrer-Policy'] == 'strict-origin-when-cross-origin'
    assert 'geolocation=()' in response.headers['Permissions-Policy']
    csp = response.headers['Content-Security-Policy']
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'self'" in csp


def test_api_is_not_cacheable_and_not_wildcard_cors(client):
    response = client.get('/api/v1/datasets')
    assert response.status_code == 200
    assert response.headers['Cache-Control'] == 'no-store'
    assert response.headers['Access-Control-Allow-Origin'] != '*'
    assert 'X-Request-Id' in response.headers['Access-Control-Allow-Headers']


def test_unknown_api_endpoint_returns_json_error(client):
    response = client.get('/api/v1/does-not-exist')
    assert response.status_code == 404
    assert response.is_json
    assert response.get_json()['success'] is False


def test_method_not_allowed_returns_json(client):
    response = client.post('/api/v1/analytics/overview')
    assert response.status_code == 405
    assert response.is_json
    assert response.get_json()['success'] is False


def test_upload_rejects_non_csv(client):
    response = client.post(
        '/api/v1/uploads',
        data={'file': (io.BytesIO(b'a,b\n1,2\n'), 'notes.txt')},
        content_type='multipart/form-data',
    )
    assert response.status_code == 400
    body = response.get_json()
    assert body['success'] is False
    assert 'csv' in body['error'].lower()


def test_upload_rejects_empty_file(client):
    response = client.post(
        '/api/v1/uploads',
        data={'file': (io.BytesIO(b''), 'empty.csv')},
        content_type='multipart/form-data',
    )
    assert response.status_code == 400
    assert 'empty' in response.get_json()['error'].lower()


def test_oversized_upload_returns_413(client, app):
    original = app.config['MAX_CONTENT_LENGTH']
    app.config['MAX_CONTENT_LENGTH'] = 32
    try:
        response = client.post(
            '/api/v1/uploads',
            data={'file': (io.BytesIO(b'x' * 256), 'big.csv')},
            content_type='multipart/form-data',
        )
        assert response.status_code == 413
        assert response.is_json
        assert response.get_json()['success'] is False
    finally:
        app.config['MAX_CONTENT_LENGTH'] = original


def test_unknown_dataset_download_is_404(client):
    response = client.get('/api/v1/datasets/missing/download/original')
    assert response.status_code == 404
    assert response.get_json()['success'] is False


def test_search_parameter_is_parameterised(client):
    response = client.get('/api/v1/datasets', query_string={'search': "' OR 1=1--"})
    assert response.status_code == 200
    body = response.get_json()
    assert body['success'] is True
    assert body['data']['count'] == 0


def test_dataset_api_does_not_leak_filesystem_paths(client, sample_dataset):
    response = client.get('/api/v1/datasets')
    assert response.status_code == 200
    dataset = response.get_json()['data']['datasets'][0]
    for key in ('raw_path', 'stored_filename'):
        assert key not in dataset
    text = response.get_data(as_text=True)
    assert 'storage\\\\' not in text and 'storage/' not in text


def test_job_and_report_api_do_not_leak_paths(client, sample_dataset, wait_for_job):
    created = client.post(
        '/api/v1/jobs',
        json={'dataset_id': sample_dataset['id'], 'mode': 'local'},
    )
    assert created.status_code == 201
    job_id = created.get_json()['data']['job']['id']
    job = wait_for_job(job_id)
    assert job['status'] == 'completed'

    job_response = client.get(f'/api/v1/jobs/{job_id}')
    job_payload = job_response.get_json()['data']['job']
    assert 'output_path' not in job_payload
    assert 'quarantine_path' not in job_payload
    assert job_payload['has_output'] is True

    report_response = client.post(
        '/api/v1/reports',
        json={'dataset_id': sample_dataset['id'], 'job_id': job_id, 'format': 'json'},
    )
    assert report_response.status_code == 201
    report = report_response.get_json()['data']['report']
    assert 'path' not in report

    listed = client.get('/api/v1/reports').get_json()['data']['reports']
    assert all('path' not in item for item in listed)


def test_csp_has_no_unused_external_script_host(client):
    csp = client.get('/').headers['Content-Security-Policy']
    assert 'cdn.jsdelivr.net' not in csp
    assert "script-src 'self'" in csp
    assert "object-src 'none'" in csp


def test_valid_request_id_is_echoed(client):
    response = client.get('/api/v1/system/status', headers={'X-Request-Id': 'req-123.abc'})
    assert response.status_code == 200
    assert response.headers['X-Request-Id'] == 'req-123.abc'


def test_invalid_request_id_is_replaced(client):
    response = client.get(
        '/api/v1/system/status',
        headers={'X-Request-Id': 'bad value; drop table'},
    )
    assert response.status_code == 200
    assert response.headers['X-Request-Id'] != 'bad value; drop table'
    assert re.match(r'^[A-Za-z0-9._:-]{1,128}$', response.headers['X-Request-Id'])


def test_missing_request_id_is_generated(client):
    response = client.get('/api/v1/system/status')
    assert re.match(r'^[0-9a-f]{32}$', response.headers['X-Request-Id'])
