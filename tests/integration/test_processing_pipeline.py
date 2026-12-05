"""Integration: asynchronous job, analytics on cleaned data, reports, recovery."""
import uuid
from datetime import datetime

import pytest

from backend.core import database


def test_async_job_full_pipeline(client, sample_dataset, wait_for_job):
    response = client.post('/api/v1/jobs', json={
        'dataset_id': sample_dataset['id'], 'mode': 'local',
    })
    assert response.status_code == 201
    job_id = response.get_json()['data']['job']['id']

    job = wait_for_job(job_id)
    assert job['status'] == 'completed', job.get('error')
    assert job['progress'] == 100

    analytics = client.get(
        f"/api/v1/analytics/charts?dataset_id={sample_dataset['id']}&source=cleaned"
    ).get_json()['data']
    assert analytics['source'] == 'cleaned'
    assert analytics['summary']['total_records'] == 3

    report = client.post('/api/v1/reports', json={
        'dataset_id': sample_dataset['id'], 'job_id': job_id, 'format': 'json',
    }).get_json()['data']['report']
    report_data = client.get(f"/api/v1/reports/{report['id']}/download")
    import json
    payload = json.loads(report_data.data.decode('utf-8'))
    assert payload['processing']['cleaned_records'] == 3
    assert payload['processing']['duplicates_removed'] == 1


def test_interrupted_jobs_are_recovered_honestly(client, sample_dataset):
    job_id = uuid.uuid4().hex
    database.insert_json_row('jobs', {
        'id': job_id,
        'dataset_id': sample_dataset['id'],
        'mode': 'local',
        'status': 'running',
        'created_at': datetime.utcnow().isoformat(),
    })
    database.init_db()
    job = client.get(f'/api/v1/jobs/{job_id}').get_json()['data']['job']
    assert job['status'] == 'failed'
    assert 'restart' in (job['error'] or '').lower()


def test_job_data_survives_new_app_instance(sample_dataset, wait_for_job):
    from backend.app.factory import create_app
    from backend.services import job_service

    job = job_service.create_job(sample_dataset['id'], mode='local', background=False)
    assert job['status'] == 'completed'

    new_app = create_app('testing')
    new_client = new_app.test_client()
    listing = new_client.get('/api/v1/jobs').get_json()['data']
    assert any(j['id'] == job['id'] for j in listing['jobs'])
