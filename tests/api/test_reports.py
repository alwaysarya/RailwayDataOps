"""API tests for report generation and download."""
import json


def _generate(client, dataset_id, fmt='json', report_type='quality'):
    return client.post('/api/v1/reports', json={
        'dataset_id': dataset_id, 'format': fmt, 'report_type': report_type,
    })


def test_generate_json_report_and_download(client, sample_dataset):
    response = _generate(client, sample_dataset['id'], 'json')
    assert response.status_code == 201
    report = response.get_json()['data']['report']
    assert report['format'] == 'json'
    assert report['dataset_id'] == sample_dataset['id']

    download = client.get(f"/api/v1/reports/{report['id']}/download")
    assert download.status_code == 200
    payload = json.loads(download.data.decode('utf-8'))
    assert payload['dataset']['id'] == sample_dataset['id']
    assert 'quality' in payload


def test_generate_csv_report(client, sample_dataset):
    report = _generate(client, sample_dataset['id'], 'csv').get_json()['data']['report']
    download = client.get(f"/api/v1/reports/{report['id']}/download")
    assert download.status_code == 200
    assert b'Metric' in download.data


def test_generate_pdf_report(client, sample_dataset):
    report = _generate(client, sample_dataset['id'], 'pdf').get_json()['data']['report']
    download = client.get(f"/api/v1/reports/{report['id']}/download")
    assert download.status_code == 200
    assert download.data[:4] == b'%PDF'


def test_list_reports_and_filter(client, sample_dataset, upload):
    _generate(client, sample_dataset['id'], 'json')
    other = upload('other.csv', b"train_id,station,status\n9,Goa,On Time\n")
    _generate(client, other['id'], 'csv')

    all_reports = client.get('/api/v1/reports').get_json()['data']
    assert all_reports['count'] == 2

    filtered = client.get(f"/api/v1/reports?dataset_id={sample_dataset['id']}").get_json()['data']
    assert filtered['count'] == 1
    assert filtered['reports'][0]['dataset_id'] == sample_dataset['id']


def test_invalid_format_rejected(client, sample_dataset):
    response = _generate(client, sample_dataset['id'], 'xml')
    assert response.status_code == 400
    assert 'format' in response.get_json()['error'].lower()


def test_missing_dataset_rejected(client):
    assert _generate(client, 'nope', 'json').status_code == 404


def test_missing_report_download_404(client):
    assert client.get('/api/v1/reports/nope/download').status_code == 404
