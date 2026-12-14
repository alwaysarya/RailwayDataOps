#!/usr/bin/env python3
"""Safe staging preflight: presence and explicit staging-only checks only.

Never prints values. It does not connect to unknown databases, deploy, DNS,
create credentials or contact Supabase. PostgreSQL checks use only an explicit
TEST_STAGING_POSTGRES_URL and require 127.0.0.1 or a documented staging hostname;
this host is intentionally fail-closed for unknown DSNs.
"""
import argparse
import os
from urllib.parse import urlparse

import psycopg


PRESENCE = (
    "SUPABASE_URL", "SUPABASE_JWKS_URL", "SUPABASE_JWT_ISSUER",
    "SUPABASE_JWT_AUDIENCE", "SUPABASE_ANON_KEY",
    "AUTH_ALLOWED_USER_IDS", "AUTH_ADMIN_USER_IDS", "DATABASE_URL",
    "DATABASE_MIGRATION_URL", "DATABASE_SSL_MODE", "TRUSTED_HOSTS",
    "VITE_SUPABASE_URL", "VITE_SUPABASE_ANON_KEY", "DEPLOYMENT_PLATFORM",
)


def present(name):
    value = os.environ.get(name)
    return bool(value and str(value).strip())


def safe_issuer(value):
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def check_pg(dsn, sslmode):
    if not dsn:
        return False, "DATABASE_URL is missing"
    parsed = urlparse(dsn)
    if parsed.scheme not in ("postgresql", "postgres"):
        return False, "DATABASE_URL is not PostgreSQL"
    if sslmode not in ("require", "verify-full"):
        return False, "DATABASE_SSL_MODE is not require/verify-full"
    host = parsed.hostname or ""
    if not host:
        return False, "DATABASE_URL has no host"
    if host not in ("localhost", "127.0.0.1"):
        return False, "external/unknown host requires explicit staging approval"
    if "sslmode=require" in dsn or "sslmode=verify-full" in dsn:
        return True, "TLS mode is encoded in DSN"
    return True, "TLS mode is explicitly configured"


def nonsecret_line(label, ok, detail=""):
    status = "PASS" if ok else "BLOCKED"
    if detail:
        print("[%-7s] %s: %s" % (status, label, detail))
    else:
        print("[%-7s] %s" % (status, label))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate staging prerequisites without secrets")
    parser.add_argument("--env", choices=("staging",), default="staging",
                        help="Only the explicit staging environment is accepted")
    parser.add_argument("--read-only-db", action="store_true",
                        help="Also issue SELECT 1 over TEST_STAGING_POSTGRES_URL")
    args = parser.parse_args(argv)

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
    nonsecret_line("PostgreSQL DSN/TLS", db_ok, db_detail)
    nonsecret_line("Separate migration role", migration)

    host_ok = present("TRUSTED_HOSTS")
    nonsecret_line("Trusted Host allow-list", host_ok)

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
            parsed = urlparse(dsn)
            if parsed.hostname not in ("localhost", "127.0.0.1"):
                nonsecret_line("Read-only DB SELECT 1", False,
                               "TEST_STAGING_POSTGRES_URL must be loopback-only")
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
        supabase, jwks, issuer, audience, identities, db_ok, migration,
        host_ok, frontend_url, frontend_anon, backup, restore, platform,
        ci_secret, checks,
    )
    return 0 if all(required) else 1


if __name__ == "__main__":
    raise SystemExit(main())
