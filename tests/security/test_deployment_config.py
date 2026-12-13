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


def test_start_production_selects_production_by_default(monkeypatch):
    from scripts.start_production import build_parser

    monkeypatch.delenv('RAILGUARD_PROFILE', raising=False)
    assert build_parser().parse_args([]).profile == 'production'


def test_start_production_profile_can_be_selected_by_flag_or_environment(monkeypatch):
    from scripts.start_production import build_parser

    monkeypatch.delenv('RAILGUARD_PROFILE', raising=False)
    assert build_parser().parse_args(['--profile', 'staging']).profile == 'staging'

    monkeypatch.setenv('RAILGUARD_PROFILE', 'staging')
    assert build_parser().parse_args([]).profile == 'staging'


def test_start_production_refuses_an_unknown_profile(monkeypatch):
    import pytest

    from scripts.start_production import build_parser

    monkeypatch.delenv('RAILGUARD_PROFILE', raising=False)
    with pytest.raises(SystemExit):
        build_parser().parse_args(['--profile', 'development'])


def test_start_production_passes_the_selected_profile_to_the_factory():
    source = (ROOT / 'scripts' / 'start_production.py').read_text(encoding='utf-8')
    # A staging deployment must run the staging config, not a production
    # config with a staging label.
    assert 'create_app(args.profile)' in source
    assert 'load_config_file(f\'{args.profile}.yaml\')' in source
