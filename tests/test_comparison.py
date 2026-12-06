"""Feature 05 — before vs after quality comparison tests.

Assertions compare the API payload against the quality snapshots the engine
persisted on the dataset and job rows, so the feature fails if it ever reports
invented metrics or drifts from the real cleaning result.
"""
import json
from datetime import datetime, UTC
from pathlib import Path

from backend.core import database
from backend.services import dataset_service, job_service


def _run_cleaning(client, dataset_id, wait_for_job):
    response = client.post('/api/v1/jobs', json={'dataset_id': dataset_id, 'mode': 'local'})
    assert response.status_code == 201, response.get_data(as_text=True)
    job = response.get_json()['data']['job']
    finished = wait_for_job(job['id'])
    assert finished['status'] == 'completed', finished.get('error')
    return job_service.get_job(job['id'])


def _comparison(client, dataset_id, job_id=None):
    url = f'/api/v1/datasets/{dataset_id}/comparison'
    if job_id:
        url += f'?job_id={job_id}'
    response = client.get(url)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()['data']['comparison']


def _metric(comparison, key):
    return next(item for item in comparison['metrics'] if item['key'] == key)


def _issue(comparison, key):
    return next(item for item in comparison['issues'] if item['key'] == key)


def _column(comparison, name):
    return next(item for item in comparison['columns'] if item['name'] == name)


def test_comparison_metadata_describes_the_real_metrics(client):
    response = client.get('/api/v1/comparison/meta')
    assert response.status_code == 200
    data = response.get_json()['data']

    keys = [metric['key'] for metric in data['metrics']]
    assert keys == [
        'quality_score', 'completeness', 'missing_values', 'duplicate_records',
        'invalid_dates', 'invalid_numeric', 'invalid_categorical', 'total_rows',
    ]
    directions = {metric['key']: metric['better'] for metric in data['metrics']}
    assert directions['quality_score'] == 'higher'
    assert directions['missing_values'] == 'lower'
    assert directions['total_rows'] == 'neutral'
    assert [issue['key'] for issue in data['issues']][0] == 'missing_values'
    assert data['max_runs'] == 50
    assert data['default_run'] == 'latest_completed'
    assert 'same quality engine' in data['description']


def test_comparison_requires_a_completed_run(client, sample_dataset):
    response = client.get(f"/api/v1/datasets/{sample_dataset['id']}/comparison")
    assert response.status_code == 409
    assert 'No completed cleaning run' in response.get_json()['error']

    runs = client.get(f"/api/v1/datasets/{sample_dataset['id']}/comparison/runs")
    assert runs.status_code == 200
    payload = runs.get_json()['data']
    assert payload['count'] == 0
    assert payload['available'] == 0
    assert payload['dataset']['id'] == sample_dataset['id']

    assert client.get('/api/v1/datasets/nope/comparison').status_code == 404
    assert client.get('/api/v1/datasets/nope/comparison/runs').status_code == 404
    for bad in ('0', '51', 'abc'):
        assert client.get(
            f"/api/v1/datasets/{sample_dataset['id']}/comparison/runs?limit={bad}"
        ).status_code == 400


def test_comparison_reports_real_before_and_after_snapshots(
    client, sample_dataset, wait_for_job,
):
    job = _run_cleaning(client, sample_dataset['id'], wait_for_job)
    dataset = dataset_service.get_dataset(sample_dataset['id'], include_quality=True)
    before = dataset['quality']
    after = job['summary']['quality_after']

    comparison = _comparison(client, sample_dataset['id'])

    assert comparison['dataset']['id'] == sample_dataset['id']
    assert comparison['run']['job_id'] == job['id']
    assert comparison['run']['status'] == 'completed'
    assert comparison['run']['execution_mode'] == 'local'
    assert 'Removed duplicate records' in comparison['run']['operations']
    assert comparison['run']['output_exists'] is True
    assert comparison['run']['output_size_bytes'] > 0

    # Row flow is derived from the real snapshot row counts.
    assert comparison['run']['rows_before'] == 4
    assert comparison['run']['rows_after'] == 3
    assert comparison['run']['rows_removed'] == 1
    assert comparison['summary']['rows_removed'] == 1

    assert comparison['sources']['before']['role'] == 'original'
    assert comparison['sources']['after']['role'] == 'cleaned'
    assert comparison['sources']['before']['rows'] == 4
    assert comparison['sources']['after']['rows'] == 3
    assert comparison['sources']['before']['exists'] is True
    assert comparison['sources']['after']['exists'] is True
    for source in comparison['sources'].values():
        assert source['name']
        assert source['name'] == Path(source['name']).name

    score = _metric(comparison, 'quality_score')
    assert score['before'] == before['quality_score']
    assert score['after'] == after['quality_score']
    assert score['delta'] == round(after['quality_score'] - before['quality_score'], 2)
    assert score['improvement_pct'] is not None

    completeness = _metric(comparison, 'completeness')
    assert completeness['before'] == before['completeness']
    assert completeness['after'] == after['completeness']

    duplicates = _metric(comparison, 'duplicate_records')
    assert duplicates['before'] == 1
    assert duplicates['after'] == 0
    assert duplicates['delta'] == -1
    assert duplicates['change'] == 'improved'

    rows = _metric(comparison, 'total_rows')
    assert rows['before'] == 4
    assert rows['after'] == 3
    assert rows['change'] == 'info'

    for metric in comparison['metrics']:
        if metric['before'] is None or metric['after'] is None:
            continue
        assert metric['delta'] == round(metric['after'] - metric['before'], 2)

    duplicate_issue = _issue(comparison, 'duplicate_records')
    assert duplicate_issue['before'] == 1
    assert duplicate_issue['after'] == 0
    assert duplicate_issue['resolved'] == 1

    assert len(comparison['columns']) == 9
    status_column = _column(comparison, 'status')
    assert status_column['before_missing'] == 0
    assert status_column['after_missing'] == 1
    assert status_column['missing_delta'] == 1
    assert status_column['status'] == 'worsened'
    assert _column(comparison, 'platform')['status'] == 'unchanged'

    assert comparison['summary']['verdict'] in ('improved', 'worsened', 'unchanged')
    assert 'Quality score' in comparison['summary']['headline']
    assert comparison['summary']['improved_metrics']
    assert comparison['generated_at']

    payload = json.dumps(comparison)
    assert 'raw_path' not in payload
    assert 'cleaned_path' not in payload
    assert 'C:\\\\' not in payload


def test_runs_endpoint_and_explicit_job_selection(client, sample_dataset, wait_for_job):
    first = _run_cleaning(client, sample_dataset['id'], wait_for_job)
    second = _run_cleaning(client, sample_dataset['id'], wait_for_job)
    assert first['id'] != second['id']

    runs = client.get(f"/api/v1/datasets/{sample_dataset['id']}/comparison/runs")
    assert runs.status_code == 200
    data = runs.get_json()['data']
    assert data['count'] == 2
    assert data['available'] == 2
    assert data['runs'][0]['job_id'] == second['id']
    assert all(run['available'] for run in data['runs'])
    assert all(run['reason'] is None for run in data['runs'])
    assert data['runs'][0]['quality_before'] == data['runs'][1]['quality_before']

    latest = _comparison(client, sample_dataset['id'])
    assert latest['run']['job_id'] == second['id']

    selected = _comparison(client, sample_dataset['id'], job_id=first['id'])
    assert selected['run']['job_id'] == first['id']

    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/comparison/runs?limit=1"
    ).get_json()['data']['count'] == 1


def test_failed_and_mismatched_jobs_are_rejected_honestly(
    client, sample_dataset, upload, wait_for_job,
):
    other = upload('other.csv')
    other_job = _run_cleaning(client, other['id'], wait_for_job)

    moment = datetime.now(UTC).isoformat()
    failed_id = 'failedcomparison000000000000000000'
    database.insert_json_row('jobs', {
        'id': failed_id,
        'dataset_id': sample_dataset['id'],
        'job_type': 'cleaning',
        'mode': 'hadoop',
        'execution_mode': 'local',
        'status': 'failed',
        'created_at': moment,
        'completed_at': moment,
        'duration_seconds': 0.5,
        'error': 'Hadoop unavailable in this environment',
        'summary_json': {},
    })

    runs = client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/comparison/runs"
    ).get_json()['data']
    failed_run = next(run for run in runs['runs'] if run['job_id'] == failed_id)
    assert failed_run['available'] is False
    assert failed_run['reason'] == 'Job is failed; only completed runs can be compared.'
    assert failed_run['error'] == 'Hadoop unavailable in this environment'

    response = client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/comparison?job_id={failed_id}"
    )
    assert response.status_code == 409
    assert 'Only completed runs' in response.get_json()['error']

    mismatched = client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/comparison?job_id={other_job['id']}"
    )
    assert mismatched.status_code == 404
    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/comparison?job_id=nope"
    ).status_code == 404


def test_comparison_stays_honest_when_the_cleaned_file_is_gone(
    client, sample_dataset, wait_for_job,
):
    job = _run_cleaning(client, sample_dataset['id'], wait_for_job)
    output = Path(job['output_path'])
    assert output.exists()
    output.unlink()

    comparison = _comparison(client, sample_dataset['id'])
    assert comparison['run']['output_exists'] is False
    assert comparison['sources']['after']['exists'] is False
    assert comparison['sources']['after']['name'] == output.name
    # The persisted snapshot still describes what that run produced.
    assert comparison['run']['quality_after'] is not None
    assert comparison['sources']['after']['quality_score'] is not None
