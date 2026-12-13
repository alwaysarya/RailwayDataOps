"""Safety guards for a migration target.

Phase 2.3 M2 must never be pointed at production or Supabase. The importer
requires an explicit DSN. Supabase/Supavisor hosts and transaction poolers are
always rejected; a non-loopback disposable server needs the deliberate
``--allow-remote-target`` acknowledgement. Migrations and imports must use a
direct or session-mode connection, never a transaction pooler, because the pooler
cannot preserve the session state or the import advisory lock.
"""
from __future__ import annotations

from typing import Iterable

from backend.core.db.errors import DatabaseConfigurationError
from backend.core.db.urls import (
    is_transaction_pooler,
    parse_database_url,
    redacted_database_url,
)

_LOOPBACK_HOSTS = frozenset({'localhost', '127.0.0.1', '::1'})
_SUPABASE_DOMAINS = (
    'supabase.co',
    'supabase.com',
    'supabase.net',
    'supabase.in',
)
_POOLER_MARKERS = ('pooler.supabase', 'supavisor')


class MigrationSafetyError(RuntimeError):
    """The requested target is not allowed for this milestone's migration."""


def is_loopback(hostname: str) -> bool:
    return str(hostname or '').strip().lower() in _LOOPBACK_HOSTS


def is_supabase_host(hostname: str) -> bool:
    host = str(hostname or '').strip().lower().rstrip('.')
    if not host:
        return False
    if any(marker in host for marker in _POOLER_MARKERS):
        return True
    return any(
        host == domain or host.endswith(f'.{domain}')
        for domain in _SUPABASE_DOMAINS
    )


def assert_safe_target(url: str, allow_remote: bool = False) -> str:
    """Validate a target DSN and return its log-safe description.

    Raises :class:`MigrationSafetyError` with a message that never contains a
    username, password or query string.
    """
    value = str(url or '').strip()
    if not value:
        raise MigrationSafetyError(
            'an explicit PostgreSQL target DSN is required'
        )
    try:
        parsed = parse_database_url(value)
    except DatabaseConfigurationError as exc:
        raise MigrationSafetyError(str(exc)) from exc

    hostname = str(parsed.hostname or '')
    target = redacted_database_url(value)

    if is_transaction_pooler(value):
        raise MigrationSafetyError(
            f'refusing {target}: migrations and imports must use a direct or '
            'session-mode connection, never a transaction pooler'
        )
    if is_supabase_host(hostname):
        raise MigrationSafetyError(
            f'refusing {target}: Supabase targets are always blocked for the '
            'data import. Use an explicitly disposable PostgreSQL database.'
        )
    if not is_loopback(hostname) and not allow_remote:
        raise MigrationSafetyError(
            f'refusing {target}: only loopback disposable databases are '
            'allowed by default. Pass --allow-remote-target to acknowledge a '
            'non-loopback disposable test server explicitly'
        )
    return target


def describe_blocked_hosts() -> Iterable[str]:
    """Return the managed host suffixes blocked by default (for docs/tests)."""
    return _SUPABASE_DOMAINS


__all__ = [
    'MigrationSafetyError',
    'assert_safe_target',
    'describe_blocked_hosts',
    'is_loopback',
    'is_supabase_host',
]
