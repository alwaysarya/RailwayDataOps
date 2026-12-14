"""Secure-default configuration tests (M2 / Category 11.1)."""
import pytest

from backend.core.config import BaseConfig, ProductionConfig, StagingConfig
from backend.core.config_validation import (
    ConfigurationError,
    enforce_security_config,
    validate_security_config,
)

STRONG_SECRET = 'u9F2kQ7wR4tY6pL8nB3vC1xZ5mS0aD2gH7jK4eW9qT6r'  # pragma: allowlist secret


def config(**overrides):
    base = {
        'SECRET_KEY': STRONG_SECRET,
        'CORS_ORIGINS': [],
        'RATE_LIMIT_PER_MINUTE': 60,
        'DEBUG': False,
        'TESTING': False,
        'MAX_CONTENT_LENGTH': 50 * 1024 * 1024,
        'ALLOWED_EXTENSIONS': {'csv'},
        # Authentication is mandatory in production-like profiles.
        'AUTH_REQUIRED': True,
        'SUPABASE_URL': 'https://example.supabase.co',
        'SUPABASE_ANON_KEY': 'public-anon-key',
        'SUPABASE_JWKS_URL': 'https://example.supabase.co/auth/v1/.well-known/jwks.json',
        'SUPABASE_JWT_ISSUER': 'https://example.supabase.co/auth/v1',
        'SUPABASE_JWT_AUDIENCE': 'authenticated',
        'AUTH_ALLOWED_USER_IDS': ['11111111-1111-1111-1111-111111111111'],
        'AUTH_ADMIN_USER_IDS': ['22222222-2222-2222-2222-222222222222'],
        'AUTH_JWT_ALGORITHMS': ['RS256'],
        'AUTH_TESTING_BYPASS': False,
        # Staging/production require an explicit PostgreSQL DSN (no SQLite fallback).
        'DATABASE_URL': 'postgresql://railguard_app:placeholder@db.staging.internal.example:5432/railguard?sslmode=require',  # pragma: allowlist secret
        'DATABASE_MIGRATION_URL': 'postgresql://railguard_migrator:placeholder@db.staging.internal.example:5432/railguard?sslmode=require',  # pragma: allowlist secret
        'DATABASE_SSL_MODE': 'require',
        'DATABASE_MIGRATIONS_REQUIRED': True,
        'DATABASE_AUTO_MIGRATE': False,
        'DATABASE_POOL_MIN': 1,
        'DATABASE_POOL_MAX': 10,
        'DATABASE_POOL_TIMEOUT': 30,
        'DATABASE_CONNECT_TIMEOUT': 10,
        'DATABASE_STATEMENT_TIMEOUT_MS': 30000,
        'DATABASE_IDLE_TRANSACTION_TIMEOUT_MS': 60000,
        'DATABASE_MAX_LIFETIME': 1800,
        'DATABASE_MAX_IDLE': 300,
        'TRUSTED_HOSTS': ['railguard.staging.internal.example'],
        'TRUST_PROXY_HEADERS': True,
    }
    base.update(overrides)
    return base


def keys(issues):
    return {issue.key for issue in issues}


def test_strong_production_configuration_has_no_errors():
    issues = validate_security_config(config(), 'production')
    assert [issue for issue in issues if issue.level == 'error'] == []


def test_default_secret_is_rejected_in_production():
    issues = validate_security_config(
        config(SECRET_KEY='railway-data-quality-secret-key'), 'production'  # pragma: allowlist secret
    )
    secret = [issue for issue in issues if issue.key == 'SECRET_KEY']
    assert secret and secret[0].level == 'error'


def test_placeholder_secret_is_rejected_in_production():
    issues = validate_security_config(
        config(SECRET_KEY='change-me-in-production'), 'production'  # pragma: allowlist secret
    )
    assert 'SECRET_KEY' in keys(issues)


def test_short_secret_is_rejected_in_production():
    issues = validate_security_config(config(SECRET_KEY='short-secret'), 'production')
    assert 'SECRET_KEY' in keys(issues)


def test_empty_secret_is_rejected_in_production():
    issues = validate_security_config(config(SECRET_KEY=''), 'production')
    assert 'SECRET_KEY' in keys(issues)


def test_default_secret_is_only_a_warning_in_development():
    issues = validate_security_config(
        config(SECRET_KEY='railway-data-quality-secret-key', RATE_LIMIT_PER_MINUTE=0),  # pragma: allowlist secret
        'development',
    )
    assert not [issue for issue in issues if issue.level == 'error']
    assert {'SECRET_KEY', 'RATE_LIMIT_PER_MINUTE'} <= keys(issues)
    enforce_security_config(config(SECRET_KEY='railway-data-quality-secret-key',  # pragma: allowlist secret
                                   RATE_LIMIT_PER_MINUTE=0), 'development')


def test_default_secret_is_only_a_warning_in_testing():
    issues = validate_security_config(
        config(SECRET_KEY='railway-data-quality-secret-key'), 'testing'  # pragma: allowlist secret
    )
    assert not [issue for issue in issues if issue.level == 'error']


def test_wildcard_cors_is_rejected_even_in_development():
    issues = validate_security_config(config(CORS_ORIGINS=['*']), 'development')
    assert 'CORS_ORIGINS' in keys(issues)
    assert any(issue.level == 'error' for issue in issues if issue.key == 'CORS_ORIGINS')


def test_rate_limiting_is_required_in_production():
    issues = validate_security_config(config(RATE_LIMIT_PER_MINUTE=0), 'production')
    assert any(issue.level == 'error' for issue in issues if issue.key == 'RATE_LIMIT_PER_MINUTE')


def test_negative_rate_limit_is_rejected():
    issues = validate_security_config(config(RATE_LIMIT_PER_MINUTE=-5), 'development')
    assert any(issue.level == 'error' for issue in issues if issue.key == 'RATE_LIMIT_PER_MINUTE')


def test_debug_and_testing_are_rejected_in_production():
    issues = validate_security_config(config(DEBUG=True, TESTING=True), 'production')
    assert {'DEBUG', 'TESTING'} <= keys(issues)


def test_non_csv_upload_extensions_are_rejected():
    issues = validate_security_config(config(ALLOWED_EXTENSIONS={'csv', 'exe'}), 'production')
    assert 'ALLOWED_EXTENSIONS' in keys(issues)


def test_enforce_raises_configuration_error_for_production():
    with pytest.raises(ConfigurationError) as excinfo:
        enforce_security_config(config(SECRET_KEY='railway-data-quality-secret-key'), 'production')  # pragma: allowlist secret
    assert any(issue.key == 'SECRET_KEY' for issue in excinfo.value.issues)


def test_enforce_accepts_config_classes(monkeypatch):
    monkeypatch.setattr(ProductionConfig, 'SECRET_KEY', 'railway-data-quality-secret-key')  # pragma: allowlist secret
    monkeypatch.setattr(ProductionConfig, 'RATE_LIMIT_PER_MINUTE', 60)
    issues = validate_security_config(ProductionConfig, 'production')
    assert 'SECRET_KEY' in keys(issues)
    assert StagingConfig.ENV == 'staging'


def test_factory_refuses_to_start_production_with_default_secret(monkeypatch):
    from backend.app import factory
    from backend.core import config as config_module

    monkeypatch.setattr(config_module.BaseConfig, 'SECRET_KEY', 'railway-data-quality-secret-key')  # pragma: allowlist secret
    monkeypatch.setattr(config_module.ProductionConfig, 'SECRET_KEY', 'railway-data-quality-secret-key')  # pragma: allowlist secret

    with pytest.raises(ConfigurationError):
        factory.create_app('production')


def test_factory_starts_testing_with_weak_secret(monkeypatch):
    from backend.app import factory

    application = factory.create_app('testing')
    assert application.config['TESTING'] is True
    assert BaseConfig.ALLOWED_EXTENSIONS == {'csv'}


# --------------------------------------------------------------------------
# Authentication configuration
# --------------------------------------------------------------------------

def test_production_requires_supabase_url():
    issues = validate_security_config(config(SUPABASE_URL=''), 'production')
    assert any(issue.level == 'error' for issue in issues if issue.key == 'SUPABASE_URL')


def test_production_requires_https_supabase_url():
    issues = validate_security_config(
        config(SUPABASE_URL='http://example.supabase.co'), 'production'
    )
    assert any(issue.level == 'error' for issue in issues if issue.key == 'SUPABASE_URL')


def test_production_requires_jwks_issuer_and_audience():
    issues = validate_security_config(
        config(SUPABASE_JWKS_URL='', SUPABASE_JWT_ISSUER='', SUPABASE_JWT_AUDIENCE=''),
        'production',
    )
    assert {'SUPABASE_JWKS_URL', 'SUPABASE_JWT_ISSUER', 'SUPABASE_JWT_AUDIENCE'} <= keys(issues)


def test_production_requires_at_least_one_allowlisted_user():
    issues = validate_security_config(
        config(AUTH_ALLOWED_USER_IDS=[], AUTH_ADMIN_USER_IDS=[]), 'production'
    )
    assert any(issue.level == 'error' for issue in issues if issue.key == 'AUTH_ALLOWED_USER_IDS')


def test_production_rejects_anonymous_api():
    issues = validate_security_config(config(AUTH_REQUIRED=False), 'production')
    assert any(issue.level == 'error' for issue in issues if issue.key == 'AUTH_REQUIRED')


def test_auth_required_defaults_to_true(monkeypatch):
    from backend.core import config as config_module

    monkeypatch.delenv('AUTH_REQUIRED', raising=False)
    assert config_module._env_bool('AUTH_REQUIRED', True) is True

    monkeypatch.setenv('AUTH_REQUIRED', '')
    assert config_module._env_bool('AUTH_REQUIRED', True) is True

    monkeypatch.setenv('AUTH_REQUIRED', 'false')
    assert config_module._env_bool('AUTH_REQUIRED', True) is False


def test_factory_refuses_production_when_auth_is_disabled(monkeypatch):
    from backend.app import factory
    from backend.core import config as config_module

    monkeypatch.setattr(config_module.BaseConfig, 'SECRET_KEY', STRONG_SECRET)
    monkeypatch.setattr(config_module.ProductionConfig, 'SECRET_KEY', STRONG_SECRET)
    monkeypatch.setattr(config_module.ProductionConfig, 'AUTH_REQUIRED', False)

    with pytest.raises(ConfigurationError) as excinfo:
        factory.create_app('production')
    assert any(issue.key == 'AUTH_REQUIRED' for issue in excinfo.value.issues)


def test_create_app_warns_when_authentication_is_disabled(monkeypatch, caplog):
    import logging

    from backend.app import factory
    from backend.core import config as config_module

    monkeypatch.setattr(config_module.TestingConfig, 'AUTH_REQUIRED', False)
    with caplog.at_level(logging.WARNING, logger='backend.app.factory'):
        factory.create_app('testing')
    assert 'AUTH_REQUIRED is false' in caplog.text


def test_production_rejects_the_testing_auth_bypass():
    issues = validate_security_config(config(AUTH_TESTING_BYPASS=True), 'production')
    assert any(issue.level == 'error' for issue in issues if issue.key == 'AUTH_TESTING_BYPASS')


@pytest.mark.parametrize('algorithms', [
    [],
    ['none'],
    ['HS256'],
    ['HS512'],
    ['md5'],
    ['RS256', 'HS256'],
])
def test_unapproved_jwt_algorithms_are_rejected(algorithms):
    for profile in ('production', 'development'):
        issues = validate_security_config(
            config(AUTH_JWT_ALGORITHMS=algorithms), profile
        )
        assert any(
            issue.level == 'error' and issue.key == 'AUTH_JWT_ALGORITHMS'
            for issue in issues
        ), (profile, algorithms)


@pytest.mark.parametrize('algorithms', [
    ['RS256'],
    ['ES256'],
    ['RS256', 'ES384'],
    ['PS256', 'EdDSA'],
])
def test_approved_asymmetric_jwt_algorithms_are_accepted(algorithms):
    issues = validate_security_config(
        config(AUTH_JWT_ALGORITHMS=algorithms), 'production'
    )
    assert not [
        issue for issue in issues
        if issue.level == 'error' and issue.key == 'AUTH_JWT_ALGORITHMS'
    ]


def test_incomplete_development_auth_is_a_warning_not_an_error():
    issues = validate_security_config(
        config(SUPABASE_URL='', SUPABASE_JWKS_URL='', SUPABASE_JWT_ISSUER='',
               AUTH_ALLOWED_USER_IDS=[], AUTH_ADMIN_USER_IDS=[]),
        'development',
    )
    assert not [issue for issue in issues if issue.level == 'error']
    assert 'SUPABASE_URL' in keys(issues)


# --------------------------------------------------------------------------
# Reverse proxy / Host header hardening
# --------------------------------------------------------------------------

def test_wildcard_trusted_hosts_are_rejected():
    issues = validate_security_config(config(TRUSTED_HOSTS=['*']), 'staging')
    assert any(
        issue.level == 'error' and issue.key == 'TRUSTED_HOSTS' for issue in issues
    )


def test_empty_trusted_hosts_is_rejected_in_staging():
    issues = validate_security_config(config(TRUSTED_HOSTS=[]), 'staging')
    hosts = [issue for issue in issues if issue.key == 'TRUSTED_HOSTS']
    assert hosts and all(issue.level == 'error' for issue in hosts)


def test_staging_requires_postgres_database_url():
    issues = validate_security_config(config(DATABASE_URL=''), 'staging')
    db = [issue for issue in issues if issue.key == 'DATABASE_URL']
    assert db and db[0].level == 'error'
    assert 'staging' in db[0].message.lower() or 'production-like' in db[0].message.lower()


def test_staging_requires_separate_migration_url_when_db_missing():
    issues = validate_security_config(config(DATABASE_URL='', DATABASE_MIGRATION_URL=''), 'staging')
    mig = [issue for issue in issues if issue.key == 'DATABASE_MIGRATION_URL']
    assert mig and mig[0].level == 'error'


def test_production_postgres_requires_tls_and_migration_role():
    issues = validate_security_config(config(
        DATABASE_URL='postgresql://db.example.internal/railguard',
        DATABASE_MIGRATION_URL='',
        DATABASE_SSL_MODE='disable',
        DATABASE_POOL_MIN=1,
        DATABASE_POOL_MAX=10,
        DATABASE_POOL_TIMEOUT=30,
        DATABASE_CONNECT_TIMEOUT=10,
        DATABASE_STATEMENT_TIMEOUT_MS=30000,
        DATABASE_IDLE_TRANSACTION_TIMEOUT_MS=60000,
    ), 'production')
    assert 'DATABASE_SSL_MODE' in keys([i for i in issues if i.level == 'error'])
    assert 'DATABASE_MIGRATION_URL' in keys(issues)


def test_production_postgres_accepts_explicit_tls_and_distinct_migration_role():
    issues = validate_security_config(config(
        DATABASE_URL='postgresql://db.example.internal/railguard',
        DATABASE_MIGRATION_URL='postgresql://migrator.example.internal/railguard',
        DATABASE_SSL_MODE='require',
    ), 'production')
    assert not [i for i in issues if i.level == 'error' and i.key in ('DATABASE_URL','DATABASE_SSL_MODE','DATABASE_MIGRATION_URL')]


def test_development_sqlite_still_allowed_without_database_url():
    issues = validate_security_config(config(
        DATABASE_URL='',
        SECRET_KEY='railway-data-quality-secret-key',  # pragma: allowlist secret
        RATE_LIMIT_PER_MINUTE=0,
    ), 'development')
    assert not [i for i in issues if i.level == 'error' and i.key == 'DATABASE_URL']


def test_untrusted_proxy_hop_is_rejected_in_staging_when_rate_limited():
    issues = validate_security_config(
        config(TRUSTED_HOSTS=['railguard.internal.example'], TRUST_PROXY_HEADERS=False),
        'staging',
    )
    proxy = [i for i in issues if i.key == 'TRUST_PROXY_HEADERS']
    assert proxy and proxy[0].level == 'error'


def test_trusted_proxy_configuration_is_quiet():
    issues = validate_security_config(
        config(TRUSTED_HOSTS=['railguard.internal.example'], TRUST_PROXY_HEADERS=True),
        'staging',
    )
    assert 'TRUSTED_HOSTS' not in keys(issues)
    assert 'TRUST_PROXY_HEADERS' not in keys(issues)
