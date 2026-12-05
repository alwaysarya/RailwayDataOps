"""End-to-end tests that exercise the HTTP surface the browser uses."""
import io
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures'

PAGES = ['/', '/dashboard', '/datasets', '/upload', '/cleaning',
         '/jobs', '/analytics', '/reports', '/settings', '/about']


def test_all_public_pages_render(client):
    for path in PAGES:
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.mimetype == 'text/html', path


def test_static_assets_are_served(client):
    css = client.get('/static/css/app.css')
    assert css.status_code == 200
    assert 'text/css' in css.headers['Content-Type']

    js = client.get('/static/js/app.js')
    assert js.status_code == 200
    assert 'javascript' in js.headers['Content-Type']
    assert b'RailGuard' in js.data


def test_upload_clean_analyse_and_report(client, wait_for_job):
    content = (FIXTURES / 'railway_defective.csv').read_bytes()
    upload = client.post(
        '/api/v1/uploads',
        data={'file': (io.BytesIO(content), 'defective.csv')},
        content_type='multipart/form-data',
    )
    assert upload.status_code == 201
    dataset = upload.get_json()['data']['dataset']
    assert dataset['row_count'] == 5
    assert dataset['duplicate_count'] == 1
    assert dataset['quality_score'] < 100
    assert dataset['has_original'] is True

    created = client.post(
        '/api/v1/jobs',
        json={'dataset_id': dataset['id'], 'mode': 'local'},
    )
    assert created.status_code == 201
    job_id = created.get_json()['data']['job']['id']
    job = wait_for_job(job_id)
    assert job['status'] == 'completed'
    assert job['summary']['duplicates_removed'] == 1
    assert job['summary']['cleaned_records'] == 5

    cleaned = client.get(f'/api/v1/datasets/{dataset["id"]}/download/cleaned')
    assert cleaned.status_code == 200
    assert cleaned.data.startswith(b'train_id')

    detail = client.get(f'/api/v1/datasets/{dataset["id"]}')
    assert detail.status_code == 200
    data = detail.get_json()['data']['dataset']
    assert data['name'] == 'defective'

    job_page = client.get(f'/jobs/{job_id}')
    assert job_page.status_code == 200

    overview = client.get('/api/v1/analytics/overview')
    assert overview.status_code == 200
    assert overview.get_json()['data']['total_datasets'] >= 1

    charts = client.get('/api/v1/analytics/charts',
                        query_string={'dataset_id': dataset['id']})
    assert charts.status_code == 200
    assert set(charts.get_json()['data']['charts'].keys()) >= {
        'delay_by_train', 'passengers_by_station',
        'train_status_distribution', 'platform_distribution',
    }

    report = client.post(
        '/api/v1/reports',
        json={'dataset_id': dataset['id'], 'job_id': job_id, 'format': 'json'},
    )
    assert report.status_code == 201
    report_data = report.get_json()['data']['report']
    download = client.get(f'/api/v1/reports/{report_data["id"]}/download')
    assert download.status_code == 200
    payload = json.loads(download.data.decode('utf-8'))
    assert payload['dataset']['id'] == dataset['id']


def test_pdf_report_is_a_real_pdf(client, sample_dataset):
    response = client.post(
        '/api/v1/reports',
        json={'dataset_id': sample_dataset['id'], 'format': 'pdf'},
    )
    assert response.status_code == 201
    report = response.get_json()['data']['report']
    download = client.get(f'/api/v1/reports/{report["id"]}/download')
    assert download.status_code == 200
    assert download.data.startswith(b'%PDF-')
