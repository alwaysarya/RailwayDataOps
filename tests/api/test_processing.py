"""API tests for the job lifecycle."""
import uuid
from datetime import datetime

from backend.core import database


def _post_job(client, dataset_id, mode='local'):
    return client.post('/api/v1/jobs', json={'dataset_id': dataset_id, 'mode': mode})


def test_start_job_completes_and_output_downloads(client, sample_dataset, wait_for_job):
    response = _post_job(client, sample_dataset['id'])
    assert response.status_code == 201
    job = response.get_json()['data']['job']
    assert job['mode'] == 'local'

    finished = wait_for_job(job['id'])
    assert finished['status'] == 'completed', finished.get('error')
    assert finished['summary']['cleaned_records'] == 3
    assert finished['summary']['duplicates_removed'] == 1

    output = client.get(f"/api/v1/jobs/{job['id']}/output")
    assert output.status_code == 200
    assert b'train_id' in output.data

    dataset = client.get(f"/api/v1/datasets/{sample_dataset['id']}").get_json()['data']['dataset']
    assert dataset['status'] == 'completed'
    assert dataset['has_cleaned'] is True
    assert 'cleaned_path' not in dataset
    assert 'raw_path' not in dataset


def test_list_jobs_and_get_job(client, sample_dataset, wait_for_job):
    job = _post_job(client, sample_dataset['id']).get_json()['data']['job']
    wait_for_job(job['id'])

    listing = client.get('/api/v1/jobs').get_json()['data']
    assert listing['count'] == 1
    assert listing['jobs'][0]['id'] == job['id']

    detail = client.get(f"/api/v1/jobs/{job['id']}").get_json()['data']['job']
    assert detail['id'] == job['id']
    assert detail['status'] == 'completed'


def test_missing_job_returns_404(client):
    assert client.get('/api/v1/jobs/nope').status_code == 404


def test_invalid_mode_rejected(client, sample_dataset):
    response = _post_job(client, sample_dataset['id'], mode='spark')
    assert response.status_code == 400
    assert 'mode' in response.get_json()['error'].lower()


def test_duplicate_active_job_is_rejected(client, sample_dataset):
    database.insert_json_row('jobs', {
        'id': uuid.uuid4().hex,
        'dataset_id': sample_dataset['id'],
        'mode': 'local',
        'status': 'running',
        'created_at': datetime.utcnow().isoformat(),
    })
    response = _post_job(client, sample_dataset['id'])
    assert response.status_code == 409


def test_output_before_completion_returns_409(client, sample_dataset):
    job_id = uuid.uuid4().hex
    database.insert_json_row('jobs', {
        'id': job_id,
        'dataset_id': sample_dataset['id'],
        'mode': 'local',
        'status': 'queued',
        'created_at': datetime.utcnow().isoformat(),
    })
    assert client.get(f'/api/v1/jobs/{job_id}/output').status_code == 409


def test_cancel_queued_job(client, sample_dataset):
    job_id = uuid.uuid4().hex
    database.insert_json_row('jobs', {
        'id': job_id,
        'dataset_id': sample_dataset['id'],
        'mode': 'local',
        'status': 'queued',
        'created_at': datetime.utcnow().isoformat(),
    })
    response = client.post(f'/api/v1/jobs/{job_id}/cancel')
    assert response.status_code == 200
    assert response.get_json()['data']['job']['status'] == 'cancelled'
