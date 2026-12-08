"""Guards for the supported production deployment configuration.

These are intentionally text-level assertions: they protect the security
properties that Compose/Docker must keep, without requiring Docker in CI.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_compose_hard_codes_authentication_required():
    compose = (ROOT / 'docker-compose.yml').read_text(encoding='utf-8')
    assert 'AUTH_REQUIRED: "true"' in compose
    # A developer's root .env must never be able to disable the guard.
    assert '${AUTH_REQUIRED' not in compose


def test_docker_context_excludes_local_frontend_env_files():
    dockerignore = (ROOT / '.dockerignore').read_text(encoding='utf-8')
    patterns = {line.strip() for line in dockerignore.splitlines()}
    assert 'frontend/.env' in patterns
    assert 'frontend/.env.*' in patterns


def test_spa_image_does_not_accept_the_auth_bypass_flag():
    dockerfile = (ROOT / 'infrastructure' / 'nginx' / 'Dockerfile').read_text(
        encoding='utf-8'
    )
    assert 'VITE_AUTH_DISABLED' not in dockerfile
