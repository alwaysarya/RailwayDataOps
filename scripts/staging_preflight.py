#!/usr/bin/env python3
"""Safe staging preflight: presence and explicit staging-only checks only.

Never prints values. It does not connect to unknown databases, deploy, DNS,
create credentials or contact Supabase. Staging checks fail closed when
required settings are missing/unsafe (AUTH_REQUIRED, rate limit, trusted proxy,
TLS PostgreSQL DSN, distinct migration role, trusted hosts, CORS, evidence).
Optional --read-only-db issues SELECT 1 only over an explicit loopback
TEST_STAGING_POSTGRES_URL (never a remote/unknown DSN).
"""
import argparse
import os
from urllib.parse import urlparse

import psycopg


PRESENCE = (
    "AUTH_REQUIRED", "RATE_LIMIT_PER_MINUTE", "TRUST_PROXY_HEADERS",
    "SUPABASE_URL", "SUPABASE_JWKS_URL", "SUPABASE_JWT_ISSUER",
    "SUPABASE_JWT_AUDIENCE", "SUPABASE_ANON_KEY",
    "AUTH_ALLOWED_USER_IDS", "AUTH_ADMIN_USER_IDS", "DATABASE_URL",
    "DATABASE_MIGRATION_URL", "DATABASE_SSL_MODE", "TRUSTED_HOSTS",
    "CORS_ORIGINS", "VITE_SUPABASE_URL", "VITE_SUPABASE_ANON_KEY", "DEPLOYMENT_PLATFORM",
)


def present(name):
    value = os.environ.get(name)
    return bool(value and str(value).strip())


def safe_issuer(value):
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def check_pg(dsn, sslmode, *, allow_loopback=False, label="DATABASE_URL"):
    if not dsn:
        return False, f"{label} is missing"
    parsed = urlparse(dsn)
    if parsed.scheme not in ("postgresql", "postgres"):
        return False, f"{label} is not PostgreSQL"
    host = parsed.hostname or ""
    if not host:
        return False, f"{label} has no host"
    if host in ("localhost", "127.0.0.1") and not allow_loopback:
        return False, f"staging {label} must not point to loopback/SQLite-local host"
    dsn_ssl = "sslmode=require" in (dsn or "").lower() or "sslmode=verify-full" in (dsn or "").lower()
    env_ssl = (sslmode or "").strip().lower() in ("require", "verify-full")
    if not (dsn_ssl or env_ssl):
        return False, "DATABASE_SSL_MODE must be require or verify-full"
    if dsn_ssl:
        return True, "TLS mode is encoded in DSN"
    return True, "TLS mode is explicitly configured"


def nonsecret_line(label, ok, detail=""):
    status = "PASS" if ok else "BLOCKED"
    if detail:
        print("[%-7s] %s: %s" % (status, label, detail))
    else:
        print("[%-7s] %s" % (status, label))


def _as_bool(name, default=None):
    value = os.environ.get(name)
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _as_int(name):
    value = os.environ.get(name)
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(str(value).strip())
    except ValueError:
        return "invalid"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate staging prerequisites without secrets")
    parser.add_argument("--env", choices=("staging",), default="staging",
                        help="Only the explicit staging environment is accepted")
    parser.add_argument("--read-only-db", action="store_true",
                        help="Also issue SELECT 1 over TEST_STAGING_POSTGRES_URL")
    args = parser.parse_args(argv)

    auth_required = _as_bool("AUTH_REQUIRED", default=None)
    nonsecret_line("AUTH_REQUIRED true", auth_required is True,
                   "must be explicitly true in staging")

    rate_limit = _as_int("RATE_LIMIT_PER_MINUTE")
    rate_ok = isinstance(rate_limit, int) and rate_limit > 0
    nonsecret_line("Rate limit > 0", rate_ok,
                   "RATE_LIMIT_PER_MINUTE must be a positive integer")

    trust_proxy = _as_bool("TRUST_PROXY_HEADERS", default=None)
    proxy_ok = trust_proxy is True
    nonsecret_line("TRUST_PROXY_HEADERS true", proxy_ok,
                   "must be true when nginx is the trusted staging edge")

    supabase = present("SUPABASE_URL")
    jwks = present("SUPABASE_JWKS_URL")
    issuer = present("SUPABASE_JWT_ISSUER")
    audience = present("SUPABASE_JWT_AUDIENCE")
    identities = present("AUTH_ALLOWED_USER_IDS")
    admins = present("AUTH_ADMIN_USER_IDS")

    nonsecret_line("Supabase URL", supabase)
    nonsecret_line("JWKS URL", jwks)
    nonsecret_line("JWT issuer", issuer)
    nonsecret_line("JWT audience", audience)
    nonsecret_line("Identity allow-list", identities)
    nonsecret_line("Admin allow-list", admins)

    db_ok, db_detail = check_pg(os.environ.get("DATABASE_URL", ""),
                                os.environ.get("DATABASE_SSL_MODE", ""))
    migration = present("DATABASE_MIGRATION_URL")
    runtime_dsn = os.environ.get("DATABASE_URL", "")
    migration_dsn = os.environ.get("DATABASE_MIGRATION_URL", "")
    migration_distinct = bool(migration and migration_dsn.strip() != runtime_dsn.strip())
    nonsecret_line("PostgreSQL DSN/TLS", db_ok, db_detail)
    nonsecret_line("Separate migration role", migration_distinct,
                   "DATABASE_MIGRATION_URL must be present and distinct from DATABASE_URL")

    host_ok = present("TRUSTED_HOSTS")
    cors = os.environ.get("CORS_ORIGINS", "")
    cors_ok = "*" not in cors
    nonsecret_line("Trusted Host allow-list", host_ok)
    nonsecret_line("CORS wildcard absent", cors_ok,
                   "CORS_ORIGINS must not contain wildcard '*'")

    frontend_url = present("VITE_SUPABASE_URL")
    frontend_anon = present("VITE_SUPABASE_ANON_KEY")
    nonsecret_line("Frontend Supabase URL", frontend_url)
    nonsecret_line("Frontend anon key", frontend_anon)

    backup = present("STAGING_BACKUP_PITR_EVIDENCE")
    restore = present("STAGING_RESTORE_DRILL_EVIDENCE")
    platform = present("DEPLOYMENT_PLATFORM")
    ci_secret = present("STAGING_CI_SECRETS_READY")
    checks = present("STAGING_REQUIRED_CHECKS_READY")
    nonsecret_line("Backup/PITR evidence", backup)
    nonsecret_line("Restore drill evidence", restore)
    nonsecret_line("Deployment platform", platform)
    nonsecret_line("CI secrets readiness", ci_secret)
    nonsecret_line("Required checks", checks)

    if args.read_only_db:
        dsn = os.environ.get("TEST_STAGING_POSTGRES_URL", "")
        if not dsn:
            nonsecret_line("Read-only DB SELECT 1", False, "TEST_STAGING_POSTGRES_URL missing")
        else:
            ok, detail = check_pg(dsn, os.environ.get("DATABASE_SSL_MODE", ""), allow_loopback=True, label="TEST_STAGING_POSTGRES_URL")
            parsed = urlparse(dsn)
            if parsed.hostname not in ("localhost", "127.0.0.1"):
                nonsecret_line("Read-only DB SELECT 1", False,
                               "TEST_STAGING_POSTGRES_URL must be loopback-only")
            elif not ok:
                nonsecret_line("Read-only DB SELECT 1", False, detail)
            else:
                try:
                    with psycopg.connect(dsn, connect_timeout=5) as conn:
                        with conn.cursor() as cur:
                            cur.execute("SELECT 1")
                            cur.fetchone()
                    nonsecret_line("Read-only DB SELECT 1", True)
                except Exception:
                    nonsecret_line("Read-only DB SELECT 1", False,
                                   "explicit staging connection failed")

    required = (
        auth_required is True, rate_ok, proxy_ok,
        supabase, jwks, issuer, audience, identities, db_ok, migration_distinct,
        host_ok, cors_ok, frontend_url, frontend_anon, backup, restore, platform,
        ci_secret, checks,
    )
    return 0 if all(required) else 1


if __name__ == "__main__":
    raise SystemExit(main())
