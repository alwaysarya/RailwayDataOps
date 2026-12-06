"""Secure-default configuration tests (M2 / Category 11.1)."""
import pytest

from backend.core.config import BaseConfig, ProductionConfig, StagingConfig
from backend.core.config_validation import (
    ConfigurationError,
    enforce_security_config,
    validate_security_config,
)

STRONG_SECRET = 'u9F2kQ7wR4tY6pL8nB3vC1xZ5mS0aD2gH7jK4eW9qT6r'


def config(**overrides):
    base = {
        'SECRET_KEY': STRONG_SECRET,
        'CORS_ORIGINS': [],
        'RATE_LIMIT_PER_MINUTE': 60,
        'DEBUG': False,
        'TESTING': False,
        'MAX_CONTENT_LENGTH': 50 * 1024 * 1024,
        'ALLOWED_EXTENSIONS': {'csv'},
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
        config(SECRET_KEY='railway-data-quality-secret-key'), 'production'
    )
    secret = [issue for issue in issues if issue.key == 'SECRET_KEY']
    assert secret and secret[0].level == 'error'


def test_placeholder_secret_is_rejected_in_production():
    issues = validate_security_config(
        config(SECRET_KEY='change-me-in-production'), 'production'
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
        config(SECRET_KEY='railway-data-quality-secret-key', RATE_LIMIT_PER_MINUTE=0),
        'development',
    )
    assert not [issue for issue in issues if issue.level == 'error']
    assert {'SECRET_KEY', 'RATE_LIMIT_PER_MINUTE'} <= keys(issues)
    enforce_security_config(config(SECRET_KEY='railway-data-quality-secret-key',
                                   RATE_LIMIT_PER_MINUTE=0), 'development')


def test_default_secret_is_only_a_warning_in_testing():
    issues = validate_security_config(
        config(SECRET_KEY='railway-data-quality-secret-key'), 'testing'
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
        enforce_security_config(config(SECRET_KEY='railway-data-quality-secret-key'), 'production')
    assert any(issue.key == 'SECRET_KEY' for issue in excinfo.value.issues)


def test_enforce_accepts_config_classes(monkeypatch):
    monkeypatch.setattr(ProductionConfig, 'SECRET_KEY', 'railway-data-quality-secret-key')
    monkeypatch.setattr(ProductionConfig, 'RATE_LIMIT_PER_MINUTE', 60)
    issues = validate_security_config(ProductionConfig, 'production')
    assert 'SECRET_KEY' in keys(issues)
    assert StagingConfig.ENV == 'staging'


def test_factory_refuses_to_start_production_with_default_secret(monkeypatch):
    from backend.app import factory
    from backend.core import config as config_module

    monkeypatch.setattr(config_module.BaseConfig, 'SECRET_KEY', 'railway-data-quality-secret-key')
    monkeypatch.setattr(config_module.ProductionConfig, 'SECRET_KEY', 'railway-data-quality-secret-key')

    with pytest.raises(ConfigurationError):
        factory.create_app('production')


def test_factory_starts_testing_with_weak_secret(monkeypatch):
    from backend.app import factory

    application = factory.create_app('testing')
    assert application.config['TESTING'] is True
    assert BaseConfig.ALLOWED_EXTENSIONS == {'csv'}
