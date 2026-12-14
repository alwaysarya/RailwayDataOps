"""Staging preflight fail-closed and secret-safe behavior."""
import os

import pytest

from scripts import staging_preflight


@pytest.fixture(autouse=True)
def clear_staging_env(monkeypatch):
    for name in staging_preflight.PRESENCE:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("TEST_STAGING_POSTGRES_URL", raising=False)


def test_missing_staging_inputs_fail_without_values(capsys):
    assert staging_preflight.main([]) == 1
    output = capsys.readouterr().out
    assert "Supabase URL" in output
    assert "BLOCKED" in output
    for secret in ("secret-value", "postgresql://", "Bearer "):
        assert secret not in output


def test_postgres_requires_tls_and_no_unknown_host(monkeypatch):
    assert staging_preflight.check_pg("postgresql://127.0.0.1/db", "require")[0]
    assert not staging_preflight.check_pg("postgresql://staging-db.example/db", "require")[0]
    assert not staging_preflight.check_pg("postgresql://127.0.0.1/db", "disable")[0]


def test_read_only_database_option_requires_explicit_test_dsn(capsys):
    assert staging_preflight.main(["--read-only-db"]) == 1
    output = capsys.readouterr().out
    assert "TEST_STAGING_POSTGRES_URL missing" in output


def test_preflight_never_prints_configured_values(monkeypatch, capsys):
    for name in ("SUPABASE_URL", "SUPABASE_JWKS_URL", "SUPABASE_JWT_ISSUER",
                 "SUPABASE_JWT_AUDIENCE", "SUPABASE_ANON_KEY",
                 "AUTH_ALLOWED_USER_IDS", "DATABASE_URL",
                 "DATABASE_MIGRATION_URL", "DATABASE_SSL_MODE",
                 "TRUSTED_HOSTS", "VITE_SUPABASE_URL",
                 "VITE_SUPABASE_ANON_KEY", "DEPLOYMENT_PLATFORM",
                 "STAGING_BACKUP_PITR_EVIDENCE",
                 "STAGING_RESTORE_DRILL_EVIDENCE",
                 "STAGING_CI_SECRETS_READY", "STAGING_REQUIRED_CHECKS_READY"):
        monkeypatch.setenv(name, "DO_NOT_PRINT")
    monkeypatch.setenv("AUTH_ADMIN_USER_IDS", "DO_NOT_PRINT")
    monkeypatch.setenv("DATABASE_URL", "postgresql://127.0.0.1/db")
    monkeypatch.setenv("DATABASE_SSL_MODE", "require")
    staging_preflight.main([])
    output = capsys.readouterr().out
    assert "DO_NOT_PRINT" not in output
    assert "postgresql://" not in output
