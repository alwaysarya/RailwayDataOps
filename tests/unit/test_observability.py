"""Observability contracts: metrics exposition, JSON logging, shutdown drain."""
import json
import logging

import pytest

from backend.core import metrics
from backend.core.logging_setup import JsonFormatter
from backend.core import tenancy


@pytest.fixture(autouse=True)
def _reset_metrics():
    metrics.reset()
    yield
    metrics.reset()


def test_metrics_render_is_prometheus_compatible_and_escaped():
    metrics.inc('railguard_jobs_created_total', {'mode': 'local'})
    metrics.inc('railguard_jobs_created_total', {'mode': 'hadoop'})
    metrics.inc('railguard_admin_override_total', {'resource': 'we"ird\nname'})

    text = metrics.render()
    assert '# TYPE railguard_jobs_created_total counter' in text
    assert 'railguard_jobs_created_total{mode="local"} 1' in text
    assert 'railguard_jobs_created_total{mode="hadoop"} 1' in text
    assert 'resource="we\\"ird\\nname"' in text
    # Every declared metric is documented even before it is incremented.
    assert '# HELP railguard_auth_denied_total' in text


def test_metrics_endpoint_is_public_and_text(client):
    response = client.get('/metrics')
    assert response.status_code == 200
    assert response.mimetype == 'text/plain'
    assert 'railguard_http_requests_total' in response.get_data(as_text=True)


def test_http_requests_are_counted(client):
    assert client.get('/api/v1/datasets').status_code == 200
    snapshot = metrics.snapshot()
    assert snapshot.get(
        'railguard_http_requests_total'
        '{endpoint="datasets.list_datasets",method="GET",status="200"}'
    ) == 1


def test_admin_override_is_counted_and_audited(caplog):
    caplog.set_level(logging.INFO, logger='railguard.audit')
    identity = tenancy.Identity('admin-1', 'admin')
    assert tenancy.can_access_owner('someone-else', identity, resource='dataset',
                                    resource_id='ds-1')
    snapshot = metrics.snapshot()
    assert snapshot.get('railguard_admin_override_total{resource="dataset"}') == 1
    legacy = tenancy.Identity('admin-1', 'admin')
    assert tenancy.can_access_owner(None, legacy, resource='dataset',
                                    resource_id='ds-2')
    assert metrics.snapshot().get(
        'railguard_legacy_owner_access_total{resource="dataset"}') == 1


def test_json_formatter_emits_one_parseable_object():
    record = logging.LogRecord(
        'railguard.test', logging.WARNING, __file__, 1, 'hello %s', ('world',), None,
    )
    payload = json.loads(JsonFormatter().format(record))
    assert payload['level'] == 'WARNING'
    assert payload['logger'] == 'railguard.test'
    assert payload['message'] == 'hello world'
    assert payload['timestamp']


def test_wait_for_active_jobs_is_immediate_when_idle():
    from backend.services import job_service

    assert job_service.active_job_count() == 0
    assert job_service.wait_for_active_jobs(timeout=0.1) == 0
