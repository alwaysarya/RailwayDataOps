"""Feature 04 — data lineage and processing history tests.

Every assertion reads the lineage the API derives from real persisted records,
so these tests fail if the graph or timeline ever stops reflecting actual work.
"""
import json
from datetime import datetime, UTC
from pathlib import Path

from backend.core import database


def _lineage(client, dataset_id):
    response = client.get(f'/api/v1/datasets/{dataset_id}/lineage')
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()['data']['lineage']


def _run_cleaning(client, dataset_id, wait_for_job):
    response = client.post('/api/v1/jobs', json={'dataset_id': dataset_id, 'mode': 'local'})
    assert response.status_code == 201, response.get_data(as_text=True)
    job = response.get_json()['data']['job']
    finished = wait_for_job(job['id'])
    assert finished['status'] == 'completed', finished.get('error')
    return finished


def _node(lineage, node_id):
    return next(item for item in lineage['nodes'] if item['id'] == node_id)


def _has_edge(lineage, source, target):
    return any(edge['source'] == source and edge['target'] == target for edge in lineage['edges'])


def test_lineage_metadata_describes_real_capabilities(client):
    response = client.get('/api/v1/lineage/meta')
    assert response.status_code == 200
    data = response.get_json()['data']
    assert set(data['categories']) == {'upload', 'processing', 'analysis', 'report'}
    assert 'source_file' in data['node_types']
    assert 'job_completed' in data['event_types']
    assert data['export_formats'] == ['json', 'csv']
    assert data['max_history_limit'] == 200
    assert 'No synthetic events' in data['description']


def test_upload_lineage_is_derived_from_the_real_dataset(client, sample_dataset):
    lineage = _lineage(client, sample_dataset['id'])

    assert lineage['dataset']['id'] == sample_dataset['id']
    assert lineage['dataset']['row_count'] == 3
    assert lineage['dataset']['column_count'] == 9
    assert lineage['dataset']['duplicate_count'] == 1
    assert lineage['summary']['processing_runs'] == 0
    assert lineage['summary']['events'] == 1
    assert lineage['summary']['input_rows'] == 3
    assert lineage['summary']['latest_output_rows'] is None

    source = _node(lineage, f"file:original:{sample_dataset['id']}")
    assert source['type'] == 'source_file'
    assert source['metadata']['exists'] is True
    assert source['metadata']['rows'] == 3
    assert source['metadata']['role'] == 'original'

    event = lineage['events'][0]
    assert event['type'] == 'dataset_uploaded'
    assert event['category'] == 'upload'
    assert event['dataset_id'] == sample_dataset['id']
    assert event['node_id'] == source['id']
    assert '3 rows' in event['description']
    assert lineage['transformations'] == []
    assert lineage['analyses'] == []
    assert lineage['reports'] == []

    # Server filesystem paths must never leak into lineage payloads.
    payload = json.dumps(lineage)
    assert 'raw_path' not in payload
    assert 'cleaned_path' not in payload
    for item in lineage['files']:
        if item['name']:
            assert item['name'] == Path(item['name']).name


def test_cleaning_run_builds_a_source_to_output_graph(client, sample_dataset, wait_for_job):
    job = _run_cleaning(client, sample_dataset['id'], wait_for_job)
    lineage = _lineage(client, sample_dataset['id'])

    assert lineage['summary']['processing_runs'] == 1
    assert lineage['summary']['completed_runs'] == 1
    assert lineage['summary']['failed_runs'] == 0
    assert lineage['summary']['transformations'] == 1
    assert lineage['summary']['latest_job_id'] == job['id']
    assert lineage['summary']['latest_job_status'] == 'completed'
    assert lineage['summary']['input_rows'] == 4
    assert lineage['summary']['latest_output_rows'] == 3
    assert lineage['summary']['rows_removed'] == 1

    transformation = lineage['transformations'][0]
    assert transformation['job_id'] == job['id']
    assert transformation['execution_mode'] == 'local'
    assert transformation['rows_in'] == 4
    assert transformation['rows_out'] == 3
    assert transformation['rows_removed'] == 1
    assert transformation['duplicates_removed'] == 1
    assert 'Removed duplicate records' in transformation['operations']
    assert transformation['quarantined_records'] >= 1
    assert transformation['quality_after'] is not None
    assert transformation['quality_delta'] is not None

    source_id = f"file:original:{sample_dataset['id']}"
    job_id = f"job:{job['id']}"
    output_id = f"file:cleaned:{job['id']}"
    quarantine_id = f"file:quarantine:{job['id']}"

    assert _node(lineage, job_id)['status'] == 'completed'
    assert _node(lineage, output_id)['metadata']['rows'] == 3
    assert _node(lineage, quarantine_id)['metadata']['rows'] >= 1
    assert _has_edge(lineage, source_id, job_id)
    assert _has_edge(lineage, job_id, output_id)
    assert _has_edge(lineage, job_id, quarantine_id)

    kinds = {item['kind'] for item in lineage['files']}
    assert {'original', 'cleaned', 'quarantine'} <= kinds
    cleaned = next(item for item in lineage['files'] if item['kind'] == 'cleaned')
    assert cleaned['exists'] is True
    assert cleaned['rows'] == 3
    assert cleaned['size_bytes'] > 0

    event_types = [event['type'] for event in lineage['events']]
    assert event_types[:1] != []
    assert {'dataset_uploaded', 'job_queued', 'job_started', 'job_completed'} <= set(event_types)
    timestamps = [event['timestamp'] for event in lineage['events']]
    assert timestamps == sorted(timestamps, reverse=True)


def test_analyses_and_reports_attach_to_real_artefacts(client, sample_dataset, wait_for_job):
    job = _run_cleaning(client, sample_dataset['id'], wait_for_job)

    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/profile?source=cleaned"
    ).status_code == 200
    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/rules/evaluation?source=cleaned"
    ).status_code == 200
    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/anomalies?source=cleaned"
    ).status_code == 200
    report_response = client.post('/api/v1/reports', json={
        'dataset_id': sample_dataset['id'],
        'job_id': job['id'],
        'report_type': 'quality',
        'format': 'json',
    })
    assert report_response.status_code == 201, report_response.get_data(as_text=True)
    report = report_response.get_json()['data']['report']

    lineage = _lineage(client, sample_dataset['id'])
    output_id = f"file:cleaned:{job['id']}"

    assert lineage['summary']['profiles'] == 1
    assert lineage['summary']['rule_evaluations'] == 1
    assert lineage['summary']['anomaly_runs'] == 1
    assert lineage['summary']['analysis_runs'] == 3
    assert lineage['summary']['reports'] == 1

    kinds = {analysis['kind'] for analysis in lineage['analyses']}
    assert kinds == {'profile', 'rules', 'anomaly'}

    for analysis in lineage['analyses']:
        assert analysis['source'] == 'cleaned'
        node = _node(lineage, analysis['node_id'])
        assert node['type'] == 'analysis'
        assert _has_edge(lineage, output_id, node['id'])

    report_node = _node(lineage, f"report:{report['id']}")
    assert report_node['type'] == 'report'
    assert report_node['status'] == 'available'
    assert _has_edge(lineage, output_id, report_node['id'])
    assert lineage['reports'][0]['format'] == 'json'

    event_types = {event['type'] for event in lineage['events']}
    assert {'profile_generated', 'rules_evaluated', 'anomaly_run', 'report_generated'} <= event_types


def test_history_is_scoped_limited_and_global(client, upload, sample_dataset):
    other = upload('other.csv')
    _lineage(client, sample_dataset['id'])

    scoped = client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/lineage/history?limit=1"
    )
    assert scoped.status_code == 200
    payload = scoped.get_json()['data']
    assert payload['returned'] == 1
    assert payload['count'] == 1
    assert all(event['dataset_id'] == sample_dataset['id'] for event in payload['events'])

    uploads = client.get('/api/v1/lineage/history?category=upload').get_json()['data']
    assert uploads['count'] == 2
    assert {event['dataset_id'] for event in uploads['events']} == {
        sample_dataset['id'], other['id'],
    }
    assert all(event['dataset_name'] for event in uploads['events'])

    global_feed = client.get('/api/v1/lineage/history?limit=10')
    assert global_feed.status_code == 200
    global_data = global_feed.get_json()['data']
    assert global_data['returned'] == 2
    assert global_data['count'] == 2

    filtered = client.get(
        f"/api/v1/lineage/history?dataset_id={sample_dataset['id']}"
    ).get_json()['data']
    assert filtered['count'] == 1
    assert filtered['events'][0]['dataset_id'] == sample_dataset['id']

    assert client.get('/api/v1/lineage/history?limit=0').status_code == 400
    assert client.get('/api/v1/lineage/history?limit=abc').status_code == 400
    assert client.get('/api/v1/lineage/history?limit=999').status_code == 400
    assert client.get('/api/v1/lineage/history?category=magic').status_code == 400
    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/lineage/history?category=magic"
    ).status_code == 400
    assert client.get('/api/v1/lineage/history?dataset_id=nope').status_code == 404
    assert client.get('/api/v1/datasets/nope/lineage').status_code == 404
    assert client.get('/api/v1/datasets/nope/lineage/history').status_code == 404


def test_failed_job_is_recorded_honestly(client, sample_dataset):
    moment = datetime.now(UTC).isoformat()
    job_id = 'failedjob0000000000000000000000000'
    database.insert_json_row('jobs', {
        'id': job_id,
        'dataset_id': sample_dataset['id'],
        'job_type': 'cleaning',
        'mode': 'hadoop',
        'execution_mode': 'local',
        'status': 'failed',
        'created_at': moment,
        'started_at': moment,
        'completed_at': moment,
        'duration_seconds': 1.25,
        'error': 'Hadoop unavailable in this environment',
        'summary_json': {},
    })

    lineage = _lineage(client, sample_dataset['id'])
    assert lineage['summary']['failed_runs'] == 1
    assert lineage['summary']['completed_runs'] == 0
    failed = next(item for item in lineage['transformations'] if item['job_id'] == job_id)
    assert failed['rows_in'] is None
    assert failed['rows_out'] is None
    assert failed['execution_mode'] == 'local'
    assert failed['mode'] == 'hadoop'
    assert 'Hadoop unavailable' in failed['error']

    node = _node(lineage, f'job:{job_id}')
    assert node['status'] == 'failed'
    assert 'Hadoop requested' in node['subtitle']
    failed_events = [event for event in lineage['events'] if event['type'] == 'job_failed']
    assert len(failed_events) == 1
    assert failed_events[0]['description'] == 'Hadoop unavailable in this environment'
    assert not any(item['type'] == 'cleaned_file' for item in lineage['nodes'])


def test_lineage_export_is_real_json_and_csv(client, sample_dataset, wait_for_job):
    job = _run_cleaning(client, sample_dataset['id'], wait_for_job)

    json_export = client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/lineage/export?format=json"
    )
    assert json_export.status_code == 200
    assert json_export.mimetype == 'application/json'
    assert '.json' in json_export.headers['Content-Disposition']
    exported = json.loads(json_export.get_data(as_text=True))
    assert exported['dataset']['id'] == sample_dataset['id']
    assert exported['summary']['completed_runs'] == 1
    assert any(node['id'] == f"job:{job['id']}" for node in exported['nodes'])

    csv_export = client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/lineage/export?format=csv"
    )
    assert csv_export.status_code == 200
    assert csv_export.mimetype == 'text/csv'
    assert '.csv' in csv_export.headers['Content-Disposition']
    text = csv_export.get_data(as_text=True)
    assert text.startswith('section,timestamp,type,title,status,description')
    assert 'job_completed' in text
    assert 'Cleaning run 1' in text

    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/lineage/export?format=pdf"
    ).status_code == 400
    assert client.get('/api/v1/datasets/nope/lineage/export').status_code == 404


def test_deleting_a_dataset_removes_its_lineage(client, sample_dataset):
    assert client.delete(f"/api/v1/datasets/{sample_dataset['id']}").status_code == 200
    assert client.get(f"/api/v1/datasets/{sample_dataset['id']}/lineage").status_code == 404
    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/lineage/history"
    ).status_code == 404
    assert client.get('/api/v1/lineage/history').get_json()['data']['count'] == 0
