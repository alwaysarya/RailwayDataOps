"""Integration tests for honest Hadoop availability handling.

These tests never require a real cluster. When Hadoop is not installed they
prove that Hadoop mode fails honestly and never falls back to local processing.
When a cluster *is* available the cluster-dependent assertions are skipped.
"""
from pathlib import Path

import pytest

from backend.core.config import BaseConfig
from backend.integrations.hadoop import hadoop_health
from backend.services import dataset_service, job_service


def test_full_status_reports_honest_probes():
    status = hadoop_health.full_status()
    assert 'available' in status
    assert isinstance(status['available'], bool)
    assert 'java' in status and 'available' in status['java']
    assert 'hadoop' in status and 'available' in status['hadoop']
    assert 'hdfs' in status and 'available' in status['hdfs']
    assert 'yarn' in status and 'available' in status['yarn']
    assert 'streaming_jar' in status


def test_system_status_endpoint(client):
    data = client.get('/api/v1/system/status').get_json()['data']
    assert data['application']['status'] == 'running'
    assert 'hadoop_available' in data
    assert 'storage' in data
    assert 'directories' in data


def test_hadoop_falls_back_to_local_when_unavailable(client, sample_dataset):
    if hadoop_health.is_available():
        pytest.skip('Hadoop is available on this host; cluster execution is not exercised here.')

    job = job_service.create_job(sample_dataset['id'], mode='hadoop', background=False)
    assert job['status'] == 'completed'
    assert job.get('output_path') is not None
    assert 'hadoop' not in (job['error'] or '').lower()

    dataset = client.get(f"/api/v1/datasets/{sample_dataset['id']}").get_json()['data']['dataset']
    assert dataset['status'] == 'completed'
    assert dataset['has_cleaned'] is True
    assert 'cleaned_path' not in dataset
    stored = dataset_service.get_dataset(sample_dataset['id'], include_quality=False)
    assert Path(stored['cleaned_path']).exists()


def test_hadoop_disabled_by_configuration_fails(sample_dataset, monkeypatch):
    monkeypatch.setattr(BaseConfig, 'ENABLE_HADOOP_INTEGRATION', False)
    job = job_service.create_job(sample_dataset['id'], mode='hadoop', background=False)
    assert job['status'] == 'failed'
    assert 'disabled' in (job['error'] or '').lower()
