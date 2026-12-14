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


def test_trivy_threshold_validator_is_present_and_has_configurable_limits():
    source = (ROOT / 'scripts' / 'validate_trivy_report.py').read_text(encoding='utf-8')
    assert 'TRIVY_MAX_CRITICAL' in source
    assert 'TRIVY_MAX_HIGH' in source
    assert 'CRITICAL' in source and 'HIGH' in source


def test_release_workflow_scans_json_and_enforces_thresholds():
    workflow = (ROOT / '.github' / 'workflows' / 'security-scan.yml').read_text(encoding='utf-8')
    assert 'aquasecurity/trivy-action@0.28.0' in workflow
    assert 'format: json' in workflow
    assert 'validate_trivy_report.py' in workflow
    assert 'TRIVY_MAX_CRITICAL' in workflow
    assert 'TRIVY_MAX_HIGH' in workflow


def test_release_workflow_generates_digest_and_sboms():
    workflow = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    assert 'docker image inspect' in workflow
    assert 'RepoDigests' in workflow or 'digest' in workflow.lower()
    assert 'cyclonedx' in workflow.lower()
    assert 'spdx-json' in workflow


def test_container_acceptance_workflow_runs_health_and_auth_smoke():
    workflow = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    assert '/health' in workflow
    assert '/ready' in workflow
    assert '/api/v1/system/status' in workflow
    assert 'no-new-privileges:true' in workflow


def test_release_workflows_pin_actions_and_upload_scan_evidence():
    ci = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    security = (ROOT / '.github' / 'workflows' / 'security-scan.yml').read_text(encoding='utf-8')
    for workflow in (ci, security):
        assert 'aquasecurity/trivy-action@0.28.0' in workflow
        assert 'python-version:' in workflow
    assert 'trivy-*.json' in ci
    assert 'railguard-backend.cdx.json' in ci
    assert 'railguard-backend.spdx.json' in ci
    assert 'trivy-security.json' in security
    assert 'railguard-security.cdx.json' in security
    assert 'railguard-security.spdx.json' in security

    source = (ROOT / 'scripts' / 'validate_trivy_report.py').read_text(encoding='utf-8')
    assert 'TRIVY_MAX_CRITICAL' in source
    assert 'TRIVY_MAX_HIGH' in source
    assert 'CRITICAL' in source and 'HIGH' in source


DOCKERFILE_TEXT = (ROOT / 'Dockerfile').read_text(encoding='utf-8')


def _dockerfile_stage(name: str) -> str:
    """Return the body of ``FROM ... AS <name>`` up to the next stage."""
    match = re.search(
        rf'(?ims)^FROM\s+[^\n]*\s+AS\s+{re.escape(name)}\s*$(.*?)(?=^FROM\s|\Z)',
        DOCKERFILE_TEXT,
    )
    assert match, f'Dockerfile has no stage named {name}'
    return match.group(1)


def test_backend_image_is_multi_stage_and_has_no_toolchain_in_runtime():
    assert re.search(r'(?im)^FROM\s+\S+\s+AS\s+builder$', DOCKERFILE_TEXT)
    runtime = _dockerfile_stage('runtime')

    # The compiler/JDK stay in the builder stage; they must never be installed
    # in the image that serves traffic.
    assert 'build-essential' in _dockerfile_stage('builder')
    lowered = runtime.lower()
    for token in ('build-essential', 'gcc', 'g++', 'default-jre', 'openjdk'):
        assert token not in lowered, f'{token} leaked into the runtime stage'

    # Dependencies are installed once, in the builder, and copied as a venv.
    assert 'COPY --from=builder /opt/venv /opt/venv' in runtime
    assert runtime.count('\nUSER appuser') >= 1


def test_runtime_stage_copies_an_explicit_application_surface():
    runtime = _dockerfile_stage('runtime')
    copied = set(re.findall(r'^COPY --chown=appuser:appuser (\S+)', runtime, re.M))
    # Everything the Flask app reads at runtime, and nothing else.
    assert copied == {
        'backend', 'configs', 'data_engine', 'scripts', 'static', 'templates',
    }
    for excluded in ('tests', 'docs', 'frontend', '.env', 'database'):
        assert f'COPY --chown=appuser:appuser {excluded}' not in runtime


def test_compose_enables_pid_reaping_and_bounded_container_logs():
    for name in ('railguard', 'nginx'):
        service = _service(name)
        assert service['init'] is True
        logging = service['logging']
        assert logging['driver'] == 'json-file'
        assert logging['options']['max-size'] == '10m'
        assert int(logging['options']['max-file']) > 0


def test_compose_can_run_the_staging_profile_and_jwt_algorithm_allow_list():
    env = _service('railguard')['environment']
    assert env['RAILGUARD_PROFILE'] == '${RAILGUARD_PROFILE:-production}'
    assert env['AUTH_JWT_ALGORITHMS'] == '${AUTH_JWT_ALGORITHMS:-}'
