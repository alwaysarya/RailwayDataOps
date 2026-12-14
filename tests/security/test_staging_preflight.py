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


def test_postgres_requires_tls_and_rejects_local_or_missing_tls(monkeypatch):
    # loopback is rejected for staging (not a real staging DB)
    ok, detail = staging_preflight.check_pg("postgresql://127.0.0.1/db", "require")
    assert not ok
    assert "loopback" in detail.lower()

    # remote host with explicit TLS is accepted (shape-only, no connection)
    ok, _ = staging_preflight.check_pg("postgresql://db.staging.internal.example:5432/railguard", "require")
    assert ok
    ok, _ = staging_preflight.check_pg("postgresql://db.staging.internal.example/railguard?sslmode=verify-full", "")
    assert ok

    # missing TLS is rejected
    ok, detail = staging_preflight.check_pg("postgresql://db.staging.internal.example/railguard", "disable")
    assert not ok
    assert "ssl" in detail.lower() or "tls" in detail.lower()


def test_read_only_database_option_requires_explicit_test_dsn(capsys):
    assert staging_preflight.main(["--read-only-db"]) == 1
    output = capsys.readouterr().out
    assert "TEST_STAGING_POSTGRES_URL missing" in output


def test_preflight_rejects_auth_disabled_rate_limit_and_proxy(monkeypatch, capsys):
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "0")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "false")
    monkeypatch.setenv("CORS_ORIGINS", "*")
    rc = staging_preflight.main([])
    out = capsys.readouterr().out
    assert rc == 1
    assert "AUTH_REQUIRED true" in out
    assert "Rate limit > 0" in out
    assert "TRUST_PROXY_HEADERS true" in out
    assert "CORS wildcard absent" in out


def test_preflight_requires_distinct_migration_role(monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", "postgresql://db.staging.internal.example/railguard?sslmode=require")
    monkeypatch.setenv("DATABASE_MIGRATION_URL", "postgresql://db.staging.internal.example/railguard?sslmode=require")
    monkeypatch.setenv("DATABASE_SSL_MODE", "require")
    rc = staging_preflight.main([])
    out = capsys.readouterr().out
    assert rc == 1
    assert "Separate migration role" in out
    assert "distinct" in out.lower()


def test_preflight_never_prints_configured_values(monkeypatch, capsys):
    for name in ("AUTH_REQUIRED","RATE_LIMIT_PER_MINUTE","TRUST_PROXY_HEADERS",
                 "SUPABASE_URL", "SUPABASE_JWKS_URL", "SUPABASE_JWT_ISSUER",
                 "SUPABASE_JWT_AUDIENCE", "SUPABASE_ANON_KEY",
                 "AUTH_ALLOWED_USER_IDS", "DATABASE_URL",
                 "DATABASE_MIGRATION_URL", "DATABASE_SSL_MODE",
                 "TRUSTED_HOSTS", "CORS_ORIGINS", "VITE_SUPABASE_URL",
                 "VITE_SUPABASE_ANON_KEY", "DEPLOYMENT_PLATFORM",
                 "STAGING_BACKUP_PITR_EVIDENCE",
                 "STAGING_RESTORE_DRILL_EVIDENCE",
                 "STAGING_CI_SECRETS_READY", "STAGING_REQUIRED_CHECKS_READY"):
        monkeypatch.setenv(name, "DO_NOT_PRINT_SECRET")
    monkeypatch.setenv("AUTH_ADMIN_USER_IDS", "DO_NOT_PRINT_SECRET")
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "60")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.setenv("DATABASE_URL", "postgresql://db.staging.internal.example/railguard?sslmode=require")
    monkeypatch.setenv("DATABASE_MIGRATION_URL", "postgresql://migrate.staging.internal.example/railguard?sslmode=require")
    monkeypatch.setenv("DATABASE_SSL_MODE", "require")
    staging_preflight.main([])
    output = capsys.readouterr().out
    assert "DO_NOT_PRINT_SECRET" not in output
    assert "postgresql://" not in output
    assert "staging.internal.example" not in output
