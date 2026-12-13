"""Regression tests for the edge rate limiter and Host header validation.

Phase 3 (staging readiness) found that the limiter keyed on the *left-most*
``X-Forwarded-For`` entry. That entry is supplied by the caller, so rotating it
gave every request a fresh bucket and defeated the limit entirely. The trusted
proxy (bundled nginx) appends the address it actually accepted, which is the
last hop; these tests pin that contract and the matching Host allow-list.
"""
from pathlib import Path

import pytest

from backend.app import factory
from backend.core import config as config_module

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LIMIT = 3
CLIENT_PATHS = ('/api/v1/auth/me',)


def _make_app(monkeypatch, **overrides):
    """Build a non-testing app with the edge settings under test.

    ``configure_rate_limit`` reads its configuration and registers the hook at
    creation time, so each scenario needs its own app rather than mutating the
    shared ``app`` fixture (which is created with ``TESTING`` and therefore has
    no limiter attached).

    The settings are applied to ``BaseConfig`` (the factory reads a few of them
    from there directly) and to ``DevelopmentConfig`` (the profile Flask copies
    into ``app.config``). ``DEBUG`` is cleared so a rejected Host header becomes
    a 400 response instead of a propagated exception.
    """
    settings = {
        'DEBUG': False,
        'RATE_LIMIT_PER_MINUTE': LIMIT,
        'AUTH_REQUIRED': False,
        'AUTH_TESTING_BYPASS': False,
        'AUTH_VERIFIER': None,
        'ENABLE_HADOOP_INTEGRATION': False,
        'TRUST_PROXY_HEADERS': False,
        'TRUSTED_HOSTS': [],
    }
    settings.update(overrides)
    for key, value in settings.items():
        monkeypatch.setattr(config_module.BaseConfig, key, value, raising=False)
        monkeypatch.setattr(config_module.DevelopmentConfig, key, value, raising=False)
    return factory.create_app('development')


def _statuses(client, headers, count=8):
    return [
        client.get(CLIENT_PATHS[0], headers=headers).status_code
        for _ in range(count)
    ]


# --------------------------------------------------------------------------
# Rate limiting: only a trusted proxy hop may select the bucket
# --------------------------------------------------------------------------

def test_direct_backend_ignores_spoofed_forwarded_for_hop(monkeypatch):
    client = _make_app(monkeypatch).test_client()
    statuses = [
        client.get(
            CLIENT_PATHS[0],
            headers={'X-Forwarded-For': f'198.51.100.{index}, 203.0.113.7'},
        ).status_code
        for index in range(8)
    ]
    assert statuses[LIMIT:] == [429] * (8 - LIMIT), statuses


def test_trusted_proxy_buckets_on_the_last_hop(monkeypatch):
    client = _make_app(monkeypatch, TRUST_PROXY_HEADERS=True).test_client()
    # nginx appends the peer it accepted, so the right-most entry is stable even
    # though the caller rotates everything to its left.
    statuses = [
        client.get(
            CLIENT_PATHS[0],
            headers={'X-Forwarded-For': f'198.51.100.{index}, 203.0.113.7'},
        ).status_code
        for index in range(8)
    ]
    assert statuses[LIMIT:] == [429] * (8 - LIMIT), statuses


def test_trusted_proxy_keeps_distinct_clients_in_distinct_buckets(monkeypatch):
    app = _make_app(monkeypatch, TRUST_PROXY_HEADERS=True)
    first = app.test_client()
    second = app.test_client()
    for _ in range(LIMIT):
        assert first.get(
            CLIENT_PATHS[0], headers={'X-Forwarded-For': '203.0.113.7'}
        ).status_code == 200
        assert second.get(
            CLIENT_PATHS[0], headers={'X-Forwarded-For': '203.0.113.8'}
        ).status_code == 200
    assert first.get(
        CLIENT_PATHS[0], headers={'X-Forwarded-For': '203.0.113.7'}
    ).status_code == 429
    assert second.get(
        CLIENT_PATHS[0], headers={'X-Forwarded-For': '203.0.113.8'}
    ).status_code == 429


def test_rate_limited_response_keeps_the_request_id_header(monkeypatch):
    client = _make_app(monkeypatch).test_client()
    statuses = _statuses(client, {'X-Request-Id': 'req-edge-1'})
    assert statuses[-1] == 429
    response = client.get(
        CLIENT_PATHS[0], headers={'X-Request-Id': 'req-edge-2'}
    )
    assert response.status_code == 429
    assert response.headers.get('X-Request-Id') == 'req-edge-2'


def test_health_probes_are_exempt_from_the_limiter(monkeypatch):
    client = _make_app(monkeypatch).test_client()
    for _ in range(LIMIT * 3):
        assert client.get('/health').status_code == 200


# --------------------------------------------------------------------------
# Host header allow-list
# --------------------------------------------------------------------------

def test_configured_trusted_hosts_reject_a_foreign_host_header(monkeypatch):
    app = _make_app(
        monkeypatch, RATE_LIMIT_PER_MINUTE=0, TRUSTED_HOSTS=['railguard.test']
    )
    client = app.test_client()
    assert client.get(CLIENT_PATHS[0], headers={'Host': 'railguard.test'}).status_code == 200
    assert client.get(CLIENT_PATHS[0], headers={'Host': 'evil.example'}).status_code == 400


def test_empty_trusted_hosts_keeps_flask_default_behaviour(monkeypatch):
    app = _make_app(monkeypatch, RATE_LIMIT_PER_MINUTE=0)
    assert not app.config['TRUSTED_HOSTS']
    response = app.test_client().get(CLIENT_PATHS[0], headers={'Host': 'any.example'})
    assert response.status_code == 200


# --------------------------------------------------------------------------
# The bundled proxy must append, never prepend, the forwarded peer
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    'relative',
    ['infrastructure/nginx/nginx.conf'],
)
def test_bundled_proxy_appends_the_observed_peer(relative):
    source = (PROJECT_ROOT / relative).read_text(encoding='utf-8')
    assert 'proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;' in source
    assert 'proxy_set_header X-Real-IP $remote_addr;' in source
