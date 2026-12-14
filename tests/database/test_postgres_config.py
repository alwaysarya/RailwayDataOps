"""Unit tests for PostgreSQL configuration, selection and pooling policy.

These tests never open a network connection. Integration behaviour lives in
``test_postgres_integration.py`` and runs only when ``TEST_POSTGRES_URL`` is set.
"""
import os

import pytest

from backend.core import database
from backend.core.config import BaseConfig
from backend.core.config_validation import _database_issues
from backend.core.db import get_adapter, reset_adapter
from backend.core.db.errors import DatabaseConfigurationError, DatabaseUnavailableError
from backend.core.db.postgres_adapter import (
    PostgreSQLAdapter,
    _execute_result,
)
from backend.core.db.urls import (
    database_backend,
    database_url_ssl_mode,
    is_transaction_pooler,
    parse_database_url,
    redacted_database_url,
)

VALID_URL = 'postgresql://railguard:supersecret@db.example.test:5432/railguard'  # pragma: allowlist secret
LOCAL_URL = 'postgresql://railguard:supersecret@127.0.0.1:5432/railguard'  # pragma: allowlist secret


@pytest.fixture(autouse=True)
def _reset_backend():
    reset_adapter()
    yield
    reset_adapter()


def test_valid_url_is_parsed_and_redacted():
    parsed = parse_database_url(VALID_URL)
    assert parsed.hostname == 'db.example.test'
    assert database_backend(VALID_URL) == 'postgresql'
    assert database_backend('') == 'sqlite'

    redacted = redacted_database_url(VALID_URL)
    assert redacted == 'postgresql://db.example.test:5432/railguard'
    assert 'supersecret' not in redacted  # pragma: allowlist secret
    assert 'railguard:supersecret' not in redacted  # pragma: allowlist secret


@pytest.mark.parametrize(
    'url',
    [
        '',
        'sqlite:///local.db',
        'postgresql:///missing-host',
        'postgresql://host:5432/',
        'postgresql://host:not-a-port/db',
        'not-a-url',
    ],
)
def test_malformed_urls_fail_closed(url):
    with pytest.raises(DatabaseConfigurationError):
        parse_database_url(url)
    with pytest.raises(DatabaseConfigurationError):
        PostgreSQLAdapter(url)


def test_parse_error_does_not_echo_the_password():
    with pytest.raises(DatabaseConfigurationError) as excinfo:
        PostgreSQLAdapter('postgresql://user:supersecret@host:bad-port/db')  # pragma: allowlist secret
    assert 'supersecret' not in str(excinfo.value)  # pragma: allowlist secret


def test_ssl_mode_and_transaction_pooler_detection():
    assert database_url_ssl_mode(VALID_URL + '?sslmode=require') == 'require'
    assert database_url_ssl_mode(VALID_URL) == ''
    assert is_transaction_pooler('postgresql://u:p@pooler.supabase.com:6543/postgres')
    assert not is_transaction_pooler('postgresql://u:p@pooler.supabase.com:5432/postgres')


def test_adapter_selects_postgres_and_redacts_repr(monkeypatch):
    monkeypatch.setattr(BaseConfig, 'DATABASE_URL', VALID_URL)
    adapter = get_adapter()
    assert isinstance(adapter, PostgreSQLAdapter)
    assert adapter.dialect.name == 'postgresql'
    assert 'supersecret' not in repr(adapter)  # pragma: allowlist secret
    assert 'db.example.test' in repr(adapter)


def test_malformed_configured_url_does_not_fall_back_to_sqlite(monkeypatch):
    monkeypatch.setattr(BaseConfig, 'DATABASE_URL', 'sqlite:///fallback.db')
    with pytest.raises(DatabaseConfigurationError):
        get_adapter()


def test_transaction_pooler_disables_prepared_statements():
    adapter = PostgreSQLAdapter('postgresql://u:p@pooler.supabase.com:6543/postgres')
    assert adapter._transaction_pooler is True
    assert adapter._disable_prepared is True
    assert 'supersecret' not in repr(adapter)  # pragma: allowlist secret


def test_postgres_rejects_sqlite_db_path(monkeypatch):
    adapter = PostgreSQLAdapter(LOCAL_URL)
    with pytest.raises(DatabaseConfigurationError):
        adapter.connect(db_path=object())
    with pytest.raises(DatabaseConfigurationError):
        adapter.query_all('SELECT 1', (), db_path=object())


def test_execute_result_contract():
    assert _execute_result(1, None) == 1
    assert _execute_result(3, None) == 3
    assert _execute_result(-1, None) == 0
    assert _execute_result(1, [{'id': 7}]) == 7
    assert _execute_result(1, [(42,)]) == 42
    # Booleans are not treated as generated integer identifiers.
    assert _execute_result(1, [{'ok': True}]) == 1
    # A string identity keeps the integer affected-row contract.
    assert _execute_result(1, [{'id': 'abc'}]) == 1


def _config(**overrides):
    values = {
        'DATABASE_URL': VALID_URL + '?sslmode=require',
        'DATABASE_POOL_MIN': 1,
        'DATABASE_POOL_MAX': 10,
        'DATABASE_POOL_TIMEOUT': 30,
        'DATABASE_CONNECT_TIMEOUT': 10,
        'DATABASE_STATEMENT_TIMEOUT_MS': 30000,
        'DATABASE_IDLE_TRANSACTION_TIMEOUT_MS': 60000,
        'DATABASE_MIGRATIONS_REQUIRED': True,
        'DATABASE_AUTO_MIGRATE': False,
        'DATABASE_SSL_MODE': '',
        'DATABASE_MIGRATION_URL': '',
    }
    values.update(overrides)
    return values


def test_production_database_configuration_is_safe():
    # Production/staging require an explicit Postgres DSN + TLS + distinct migration role.
    assert _database_issues(_config(
        DATABASE_URL=VALID_URL + '?sslmode=require',
        DATABASE_MIGRATION_URL='postgresql://migrator:secret@db.example.test:5432/railguard?sslmode=require',  # pragma: allowlist secret
        DATABASE_SSL_MODE='require',
    ), production=True) == []


def test_production_rejects_auto_migrate_and_disabled_verification():
    keys = {
        issue.key
        for issue in _database_issues(
            _config(DATABASE_AUTO_MIGRATE=True, DATABASE_MIGRATIONS_REQUIRED=False),
            production=True,
        )
        if issue.level == 'error'
    }
    assert {'DATABASE_AUTO_MIGRATE', 'DATABASE_MIGRATIONS_REQUIRED'} <= keys


def test_production_requires_tls_and_bounded_pool():
    keys = {
        issue.key
        for issue in _database_issues(
            _config(DATABASE_URL=VALID_URL, DATABASE_POOL_MAX=1000),
            production=True,
        )
        if issue.level == 'error'
    }
    assert 'DATABASE_SSL_MODE' in keys
    assert 'DATABASE_POOL_MAX' in keys


def test_development_malformed_url_is_a_warning_only():
    issues = _database_issues(_config(DATABASE_URL='sqlite:///x.db'), production=False)
    assert issues and all(issue.level == 'warning' for issue in issues)


def test_vite_database_url_is_rejected(monkeypatch):
    monkeypatch.setenv('VITE_DATABASE_URL', 'postgresql://leaked')
    issues = _database_issues(_config(), production=True)
    assert any(issue.key == 'VITE_DATABASE_URL' and issue.level == 'error' for issue in issues)


def test_sqlite_mode_is_rejected_in_production_like_profiles():
    issues = _database_issues(_config(DATABASE_URL='', DATABASE_MIGRATION_URL=''), production=True)
    keys = {issue.key for issue in issues}
    assert 'DATABASE_URL' in keys
    assert 'DATABASE_MIGRATION_URL' in keys
    assert all(issue.level == 'error' for issue in issues if issue.key in ('DATABASE_URL', 'DATABASE_MIGRATION_URL'))


def test_sqlite_mode_has_no_database_issues_in_development():
    assert _database_issues(_config(DATABASE_URL=''), production=False) == []


def test_unreachable_postgres_fails_closed(monkeypatch):
    monkeypatch.setattr(BaseConfig, 'DATABASE_URL', 'postgresql://u:p@127.0.0.1:1/railguard')
    monkeypatch.setattr(BaseConfig, 'DATABASE_POOL_MIN', 0)
    monkeypatch.setattr(BaseConfig, 'DATABASE_POOL_MAX', 1)
    monkeypatch.setattr(BaseConfig, 'DATABASE_POOL_TIMEOUT', 1)
    monkeypatch.setattr(BaseConfig, 'DATABASE_CONNECT_TIMEOUT', 1)
    monkeypatch.setattr(BaseConfig, 'DATABASE_AUTO_MIGRATE', False)
    adapter = PostgreSQLAdapter(BaseConfig.DATABASE_URL)
    with pytest.raises(DatabaseUnavailableError) as excinfo:
        adapter.connect()
    assert 'supersecret' not in str(excinfo.value)  # pragma: allowlist secret
    assert '127.0.0.1' in str(excinfo.value)
    adapter.close()


def test_auto_migrate_is_rejected_in_production_before_connecting(monkeypatch):
    monkeypatch.setattr(BaseConfig, 'DATABASE_URL', LOCAL_URL)
    monkeypatch.setattr(BaseConfig, 'ENV', 'production')
    monkeypatch.setattr(BaseConfig, 'DATABASE_AUTO_MIGRATE', True)
    adapter = PostgreSQLAdapter(BaseConfig.DATABASE_URL)
    with pytest.raises(DatabaseConfigurationError):
        adapter.initialise()
    adapter.close()


def test_migration_script_refuses_a_transaction_pooler(capsys):
    from scripts.migrate_database import main

    code = main([
        '--database-url',
        'postgresql://user:supersecret@pooler.supabase.com:6543/postgres',  # pragma: allowlist secret
    ])
    captured = capsys.readouterr()
    assert code == 2
    assert 'transaction pooler' in captured.err
    assert 'supersecret' not in captured.err  # pragma: allowlist secret
    assert 'supersecret' not in captured.out  # pragma: allowlist secret


def test_live_local_env_does_not_expose_a_database_url():
    # The repository's local .env intentionally has no DATABASE_URL.
    assert os.environ.get('DATABASE_URL', '') == '' or 'TEST_POSTGRES_URL' in os.environ
