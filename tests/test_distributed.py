"""Feature 06 — real Hadoop distributed processing tests.

The cluster-dependent test only runs when HDFS and YARN are genuinely reachable;
on hosts without Hadoop the same code paths are covered through the honest
fallback test. Counter parsing is verified against the exact text ``hadoop jar``
prints so the values shown in the UI are never invented.
"""
import json

import pytest

from backend.integrations.hadoop import hadoop_health
from backend.integrations.hadoop.hadoop_runner import (
    _parse_counters,
    _parse_tracking_url,
)
from backend.integrations.hadoop.hadoop_runner import HadoopUnavailable
from backend.services import distributed_service, job_service

HADOOP_OUTPUT = """
2026-12-06 05:39:00,000 INFO streaming.StreamJob: Tracking URL: http://localhost:8088/proxy/application_1_0001/
Job job_1_0001 completed successfully
Job output is in /railguard/jobs/job1/output
Counters: 44
	File System Counters
		FILE: Number of bytes read=0
		FILE: Number of bytes written=270023
		HDFS: Number of bytes read=377
		HDFS: Number of bytes written=61
	Job Counters
		Launched map tasks=2
		Launched reduce tasks=2
		Data-local map tasks=2
		Total time spent by all maps in occupied slots (ms)=3805
		Map input records=3
		Map output records=3
		Map output bytes=293
		Input split bytes=244
		Reduce input records=3
		Reduce output records=2
		Reduce shuffle bytes=339
		Spilled Records=6
		Failed Shuffles=0
		Merged Map outputs=4
		GC time elapsed (ms)=65
		CPU time spent (ms)=31540
	File Input Format Counters
		Bytes Read=377
	File Output Format Counters
		Bytes Written=61
	Shuffle Errors
		BAD_ID=0
		CONNECTION=0
		IO_ERROR=0
"""
TRACKING_OUTPUT = """
2026-12-06 05:39:00,000 INFO streaming.StreamJob: The url to track the job: http://localhost:8088/proxy/application_1796534817978_0001/
2026-12-06 05:39:00,000 INFO streaming.StreamJob: Output directory: /railguard/jobs/job1/output
"""


def test_counters_and_tracking_url_are_parsed_from_real_hadoop_output():
    counters = _parse_counters(HADOOP_OUTPUT)
    assert counters['launched_map_tasks'] == 2
    assert counters['launched_reduce_tasks'] == 2
    assert counters['map_input_records'] == 3
    assert counters['reduce_output_records'] == 2
    assert counters['bytes_read'] == 377
    assert counters['bytes_written'] == 61
    assert counters['cpu_time_spent_ms'] == 31540
    assert counters['bad_id'] == 0
    # Non-counter log lines must not leak into the counter table.
    assert 'job_output_is_in' not in counters

    assert _parse_tracking_url(TRACKING_OUTPUT) == (
        'http://localhost:8088/proxy/application_1796534817978_0001/'
    )
    assert _parse_tracking_url('no tracking line here') is None


def test_distributed_metadata_describes_real_execution(client):
    response = client.get('/api/v1/distributed/meta')
    assert response.status_code == 200
    data = response.get_json()['data']

    assert data['engine'] == 'Hadoop Streaming (MapReduce)'
    assert data['namespace'] == '/railguard/jobs'
    modes = {mode['id']: mode['distributed'] for mode in data['execution_modes']}
    assert modes == {'local': False, 'hadoop': True}
    assert data['settings']['integration_enabled'] is True
    assert data['settings']['configured_reducers'] >= 1
    assert data['settings']['hdfs_namespace'] == '/railguard/jobs'
    assert any('counters' in capability for capability in data['capabilities'])
    keys = [item['key'] for item in data['counter_labels']]
    assert keys[0] == 'launched_map_tasks'
    assert 'bytes_read' in keys
    assert data['cluster']['execution_mode'] in ('wsl', 'native')
    assert data['cluster']['available'] in (True, False)
    if data['cluster']['available']:
        assert data['cluster']['hdfs']['available'] is True
        assert data['cluster']['yarn']['available'] is True


def test_readiness_reports_real_blockers(client, sample_dataset, monkeypatch):
    response = client.get(
        f"/api/v1/distributed/readiness?dataset_id={sample_dataset['id']}"
    )
    assert response.status_code == 200
    data = response.get_json()['data']
    assert data['dataset']['id'] == sample_dataset['id']
    assert data['input']['name'] == f"{sample_dataset['id']}_sample.csv"
    assert data['input']['rows'] == 3  # unique rows from the real upload analysis
    assert data['input']['columns'] == 9
    assert data['plan']['mode'] == 'hadoop'
    assert data['plan']['estimated_mappers'] >= 1
    if hadoop_health.is_available():
        assert data['ready'] is True, data['blockers']
        assert data['blockers'] == []
    else:
        assert data['ready'] is False
        assert data['blockers']

    # A genuinely unreachable cluster must be reported, never hidden.
    monkeypatch.setattr(distributed_service, 'full_status', lambda **_: {
        'available': False,
        'detail': 'HDFS unavailable (connection refused)',
        'execution_mode': 'wsl',
        'java': {}, 'hadoop': {}, 'streaming_jar': {}, 'hdfs': {}, 'yarn': {},
    })
    blocked = client.get(
        f"/api/v1/distributed/readiness?dataset_id={sample_dataset['id']}"
    ).get_json()['data']
    assert blocked['ready'] is False
    assert any('HDFS unavailable' in reason for reason in blocked['blockers'])

    assert client.get('/api/v1/distributed/readiness').status_code == 400
    assert client.get(
        '/api/v1/distributed/readiness?dataset_id=missing'
    ).status_code == 404


def test_run_listing_limits_and_hdfs_guard(client, sample_dataset):
    assert client.get('/api/v1/distributed/runs').status_code == 200
    for bad in ('0', '101', 'abc'):
        assert client.get(
            f'/api/v1/distributed/runs?limit={bad}'
        ).status_code == 400
    assert client.get(
        '/api/v1/distributed/runs?dataset_id=missing'
    ).status_code == 404

    listing = client.get(
        f"/api/v1/distributed/runs?dataset_id={sample_dataset['id']}"
    ).get_json()['data']
    assert listing['dataset']['id'] == sample_dataset['id']
    assert listing['runs'] == []
    assert listing['count'] == 0
    assert listing['distributed'] == 0
    assert listing['fallback'] == 0

    assert client.get('/api/v1/distributed/hdfs?path=/etc').status_code == 400
    hdfs = client.get('/api/v1/distributed/hdfs').get_json()['data']
    assert hdfs['path'] == '/railguard/jobs'
    assert hdfs['available'] in (True, False)
    if hdfs['available']:
        assert isinstance(hdfs['entries'], list)
        assert hdfs['file_count'] <= hdfs['count']
        assert hdfs['total_bytes'] >= 0
    else:
        assert hdfs['detail']


def test_local_fallback_is_recorded_honestly(client, sample_dataset, monkeypatch):
    def unavailable(*args, **kwargs):
        raise HadoopUnavailable('HDFS unavailable (connection refused)')

    monkeypatch.setattr(job_service, 'run_hadoop_cleaning', unavailable)
    job = job_service.create_job(sample_dataset['id'], mode='hadoop', background=False)

    assert job['status'] == 'completed'
    assert job['execution_mode'] == 'local'
    assert job['summary']['fallback_reason'] == 'HDFS unavailable (connection refused)'
    hadoop_run = job['summary']['hadoop_run']
    assert hadoop_run['requested_mode'] == 'hadoop'
    assert hadoop_run['executed'] is False
    assert hadoop_run['engine'] == 'local_pandas'
    assert hadoop_run['fallback_reason'] == 'HDFS unavailable (connection refused)'
    assert hadoop_run['counters'] == {}
    assert 'Falling back to local mode' in job['logs']

    detail = client.get(f"/api/v1/jobs/{job['id']}/distributed").get_json()['data']
    assert detail['run']['distributed'] is False
    assert detail['run']['engine'] == 'local_pandas'
    assert detail['run']['fallback_reason'] == 'HDFS unavailable (connection refused)'
    assert detail['run']['counter_rows'] == []
    assert detail['run']['output']['exists'] is True

    local = job_service.create_job(sample_dataset['id'], mode='local', background=False)
    local_detail = client.get(f"/api/v1/jobs/{local['id']}/distributed").get_json()['data']
    assert local_detail['run']['distributed'] is False
    assert local_detail['run']['requested_mode'] == 'local'

    assert client.get('/api/v1/jobs/does-not-exist/distributed').status_code == 404


@pytest.mark.skipif(
    not hadoop_health.is_available(),
    reason='HDFS/YARN are not running on this host',
)
def test_real_hadoop_streaming_run_end_to_end(client, upload):
    dataset = upload('distributed.csv')

    readiness = client.get(
        f"/api/v1/distributed/readiness?dataset_id={dataset['id']}"
    ).get_json()['data']
    assert readiness['ready'] is True, readiness['blockers']

    job = job_service.create_job(dataset['id'], mode='hadoop', background=False)
    assert job['status'] == 'completed', job.get('error')
    assert job['execution_mode'] == 'hadoop'
    assert job['hadoop_app_id'] and job['hadoop_app_id'].startswith('job_')

    summary = job['summary']
    assert summary['mode'] == 'hadoop'
    assert summary['hadoop_run']['executed'] is True
    assert summary['hadoop_run']['engine'] == 'hadoop_streaming'
    assert summary['hadoop_run']['hadoop_job_id'] == job['hadoop_app_id']
    assert summary['hadoop_run']['hdfs']['input'].endswith('/input')
    counters = summary['hadoop_run']['counters']
    assert counters.get('launched_map_tasks', 0) >= 1
    assert counters.get('reduce_output_records') == summary['cleaned_records']
    assert summary['quality_after']['quality_score'] is not None
    assert job['output_path'] and job['summary']['cleaned_records'] >= 1

    detail = client.get(
        f"/api/v1/jobs/{job['id']}/distributed?live=1"
    ).get_json()['data']
    run = detail['run']
    assert run['distributed'] is True
    assert run['engine'] == 'hadoop_streaming'
    assert run['hadoop_job_id'] == job['hadoop_app_id']
    assert run['num_mappers'] >= 1
    assert run['num_reducers'] >= 1
    assert run['input_bytes'] == counters.get('bytes_read')
    assert run['output']['exists'] is True
    assert run['output']['size_bytes'] > 0
    assert any(row['key'] == 'launched_map_tasks' for row in run['counter_rows'])

    live = detail['hdfs_live']
    assert live['available'] is True
    assert live['path'] == summary['hadoop_run']['hdfs']['base']
    paths = [entry['path'] for entry in live['entries']]
    assert any(path.endswith('/input/input.csv') for path in paths)
    assert any('/output/' in path for path in paths)

    listing = client.get(
        f"/api/v1/distributed/runs?dataset_id={dataset['id']}"
    ).get_json()['data']
    assert listing['count'] == 1
    assert listing['distributed'] == 1
    assert listing['runs'][0]['job_id'] == job['id']
    assert listing['runs'][0]['counter_rows']

    payload = json.dumps(detail)
    assert 'raw_path' not in payload
    assert 'cleaned_path' not in payload
    assert 'C:\\\\' not in payload

    # Keep HDFS tidy for the next run.
    distributed_service._hdfs_command(
        ['-rm', '-r', '-f', summary['hadoop_run']['hdfs']['base']], timeout=30
    )
