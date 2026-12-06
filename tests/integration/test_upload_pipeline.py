"""Integration: upload -> quality -> cleaning -> previews."""
from pathlib import Path

from backend.services import dataset_service, job_service


def test_upload_quality_cleaning_pipeline(client, sample_dataset):
    dataset_id = sample_dataset['id']
    assert sample_dataset['quality']['duplicate_records'] == 1

    overview = client.get('/api/v1/analytics/overview').get_json()['data']
    assert overview['total_datasets'] == 1
    assert overview['total_records'] == 3

    preview = client.post('/api/v1/cleaning/preview', json={
        'dataset_id': dataset_id,
        'config': {'invalid_policy': 'mark'},
    })
    assert preview.status_code == 200
    preview_data = preview.get_json()['data']
    assert preview_data['summary']['duplicates_removed'] == 1
    assert preview_data['quarantine_count'] == 2

    job = job_service.create_job(dataset_id, mode='local', background=False)
    assert job['status'] == 'completed', job.get('error')
    assert job['summary']['cleaned_records'] == 3

    dataset = client.get(f'/api/v1/datasets/{dataset_id}').get_json()['data']['dataset']
    assert dataset['status'] == 'completed'
    assert dataset['has_cleaned'] is True
    assert 'cleaned_path' not in dataset
    stored = dataset_service.get_dataset(dataset_id, include_quality=False)
    assert Path(stored['cleaned_path']).exists()

    cleaned_preview = client.get(f'/api/v1/datasets/{dataset_id}/preview?source=cleaned').get_json()['data']
    assert cleaned_preview['source'] == 'cleaned'
    assert cleaned_preview['total_rows'] == 3

    cleaned_download = client.get(f'/api/v1/datasets/{dataset_id}/download/cleaned')
    assert cleaned_download.status_code == 200
    assert len(cleaned_download.data) > 0
