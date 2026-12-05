"""API tests for dataset upload and management."""
import io
from pathlib import Path

from backend.services import dataset_service

SAMPLE = (
    "train_id,train_name,station,arrival_time,departure_time,platform,"
    "delay_minutes,passengers,status\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,,15,20,Delayed\n"
).encode('utf-8')


def test_upload_creates_dataset_with_real_metrics(client):
    response = client.post('/api/v1/uploads',
                           data={'file': (io.BytesIO(SAMPLE), 'trains.csv')},
                           content_type='multipart/form-data')
    assert response.status_code == 201
    dataset = response.get_json()['data']['dataset']
    assert dataset['row_count'] == 2
    assert dataset['column_count'] == 9
    assert dataset['status'] == 'uploaded'
    assert dataset['quality']['missing_values'] >= 1
    assert dataset['has_original'] is True
    assert 'raw_path' not in dataset
    stored = dataset_service.get_dataset(dataset['id'], include_quality=False)
    assert Path(stored['raw_path']).exists()


def test_upload_rejects_non_csv(client):
    response = client.post('/api/v1/uploads',
                           data={'file': (io.BytesIO(b'hello'), 'notes.txt')},
                           content_type='multipart/form-data')
    assert response.status_code == 400
    assert 'csv' in response.get_json()['error'].lower()


def test_upload_rejects_empty_file(client):
    response = client.post('/api/v1/uploads',
                           data={'file': (io.BytesIO(b''), 'empty.csv')},
                           content_type='multipart/form-data')
    assert response.status_code == 400


def test_list_get_and_preview(client, sample_dataset):
    listing = client.get('/api/v1/datasets').get_json()['data']
    assert listing['count'] == 1
    assert listing['datasets'][0]['id'] == sample_dataset['id']

    detail = client.get(f"/api/v1/datasets/{sample_dataset['id']}").get_json()['data']['dataset']
    assert detail['quality']['duplicate_records'] == 1

    preview = client.get(f"/api/v1/datasets/{sample_dataset['id']}/preview?limit=2").get_json()['data']
    assert preview['source'] == 'original'
    assert preview['preview_rows'] == 2
    assert preview['total_rows'] == 4
    assert len(preview['columns']) == 9


def test_download_original(client, sample_dataset):
    response = client.get(f"/api/v1/datasets/{sample_dataset['id']}/download/original")
    assert response.status_code == 200
    assert b'train_id' in response.data


def test_preview_cleaned_without_cleaning_returns_404(client, sample_dataset):
    response = client.get(f"/api/v1/datasets/{sample_dataset['id']}/preview?source=cleaned")
    assert response.status_code == 404


def test_missing_dataset_returns_404(client):
    assert client.get('/api/v1/datasets/does-not-exist').status_code == 404
    assert client.get('/api/v1/datasets/does-not-exist/preview').status_code == 404


def test_delete_dataset_removes_record_and_file(client, sample_dataset):
    raw_path = Path(dataset_service.get_dataset(
        sample_dataset['id'], include_quality=False)['raw_path'])
    response = client.delete(f"/api/v1/datasets/{sample_dataset['id']}")
    assert response.status_code == 200
    assert client.get(f"/api/v1/datasets/{sample_dataset['id']}").status_code == 404
    assert not raw_path.exists()


def test_search_filter(client, upload):
    upload('alpha.csv', SAMPLE)
    upload('beta.csv', b"train_id,station,status\n9,Goa,On Time\n")
    filtered = client.get('/api/v1/datasets?search=alpha').get_json()['data']
    assert filtered['count'] == 1
    assert filtered['datasets'][0]['name'] == 'alpha'
