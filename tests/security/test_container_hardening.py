"""Container and deployment hardening contracts.

Text/YAML-level assertions only: Docker is not required to run them, so CI can
enforce the same properties that the runtime image must keep.
"""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = yaml.safe_load((ROOT / 'docker-compose.yml').read_text(encoding='utf-8'))

_ENV_DEFAULT = re.compile(r'\$\{[A-Z_]+:-([^}]+)\}')


def _number(value, suffixes: str = '') -> float:
    """Resolve ``${LIMIT:-2.0}`` to its documented default for assertions."""
    match = _ENV_DEFAULT.fullmatch(str(value))
    text = match.group(1) if match else str(value)
    return float(text.rstrip(suffixes))


def _service(name):
    return COMPOSE['services'][name]


def test_backend_container_is_read_only_and_unprivileged():
    backend = _service('railguard')
    assert backend['read_only'] is True
    assert backend['cap_drop'] == ['ALL']
    assert backend['security_opt'] == ['no-new-privileges:true']
    # Scratch space must still exist for pandas and report generation.
    assert any(item.startswith('/tmp:') for item in backend['tmpfs'])


def test_containers_have_resource_limits_and_drain_grace_period():
    backend = _service('railguard')
    limits = backend['deploy']['resources']['limits']
    assert _number(limits['memory'], 'gGmM') > 0
    assert _number(limits['cpus']) > 0
    # Docker must not SIGKILL before the application's graceful drain finishes.
    assert int(str(backend['stop_grace_period']).rstrip('s')) >= 30
    assert _service('nginx')['deploy']['resources']['limits']['memory']


def test_backend_is_not_published_on_a_public_interface():
    ports = _service('railguard')['ports']
    assert all(str(port).startswith('127.0.0.1:') for port in ports)


def test_production_container_forces_auth_and_migrations():
    env = _service('railguard')['environment']
    assert env['AUTH_REQUIRED'] == 'true'
    assert env['DATABASE_MIGRATIONS_REQUIRED'] == 'true'
    assert env['DATABASE_AUTO_MIGRATE'] == 'false'
    assert env['FLASK_ENV'] == 'production'


def test_dockerfile_runs_as_non_root_and_uses_the_production_server():
    dockerfile = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
    assert 'USER appuser' in dockerfile
    assert 'scripts/start_production.py' in dockerfile
    assert 'flask run' not in dockerfile
    assert 'HEALTHCHECK' in dockerfile


def test_nginx_image_serves_a_health_check_and_does_not_leak_version():
    conf = (ROOT / 'infrastructure' / 'nginx' / 'nginx.conf').read_text(encoding='utf-8')
    assert 'server_tokens off;' in conf
    assert 'location /health' in conf
    assert 'location = /ready' in conf
    assert 'Strict-Transport-Security' in conf  # documented for HTTPS


def test_nginx_denies_metrics_at_the_public_edge():
    conf = (ROOT / 'infrastructure' / 'nginx' / 'nginx.conf').read_text(encoding='utf-8')
    assert 'location = /metrics' in conf
    block = conf.split('location = /metrics', 1)[1].split('}', 1)[0]
    assert 'return 404' in block


def test_ci_runs_browser_and_container_gates():
    workflow = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    assert 'npx playwright test' in workflow
    assert 'docker build' in workflow
    assert 'trivy-action' in workflow


def test_ci_browser_job_provisions_the_local_ui_test_pair():
    # The browser suite needs the same auth-disabled pair as local development;
    # without both settings it would render the sign-in gate and fail.
    workflow = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    assert 'AUTH_REQUIRED=false' in workflow
    assert 'VITE_AUTH_DISABLED=true' in workflow
