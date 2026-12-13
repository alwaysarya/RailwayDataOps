"""PostgreSQL DSN validation and redaction helpers.

Only ``DATABASE_URL`` is a backend secret. These helpers make the rules explicit
and ensure diagnostics can identify a target without copying a password,
username or query string (such as ``sslmode`` options) into logs.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import SplitResult, parse_qs, urlsplit

from backend.core.db.errors import DatabaseConfigurationError

POSTGRES_SCHEMES = frozenset({'postgres', 'postgresql'})

# Supabase's transaction pooler uses port 6543. Prepared statements and session
# state are not safe through that pooler.
TRANSACTION_POOLER_PORT = 6543


def parse_database_url(url: str) -> SplitResult:
    """Validate a PostgreSQL DSN and return its parsed form.

    A malformed value is a configuration error, never a reason to fall back to
    SQLite. The exception message deliberately does not contain the DSN.
    """
    if not isinstance(url, str) or not url.strip():
        raise DatabaseConfigurationError('DATABASE_URL is empty')
    value = url.strip()
    try:
        parsed = urlsplit(value)
        # Accessing .port validates the numeric range and raises for bad input.
        _ = parsed.port
    except ValueError as exc:
        raise DatabaseConfigurationError(
            'DATABASE_URL is not a valid PostgreSQL URL'
        ) from exc

    if parsed.scheme.lower() not in POSTGRES_SCHEMES:
        raise DatabaseConfigurationError(
            'DATABASE_URL must use the postgresql:// (or postgres://) scheme'
        )
    if not parsed.hostname:
        raise DatabaseConfigurationError('DATABASE_URL must include a host')
    database = (parsed.path or '').lstrip('/')
    if not database:
        raise DatabaseConfigurationError('DATABASE_URL must include a database name')
    return parsed


def redacted_database_url(url: str) -> str:
    """Return a log-safe description of a PostgreSQL target.

    Host, port and database name are enough to identify the target. Usernames,
    passwords and query parameters are intentionally omitted.
    """
    try:
        parsed = parse_database_url(url)
    except DatabaseConfigurationError:
        return 'postgresql://<invalid>'
    port = f':{parsed.port}' if parsed.port else ''
    return f'{parsed.scheme}://{parsed.hostname}{port}/{parsed.path.lstrip("/")}'


def database_url_ssl_mode(url: str) -> str:
    """Return the ``sslmode`` embedded in the DSN, or an empty string."""
    try:
        parsed = parse_database_url(url)
    except DatabaseConfigurationError:
        return ''
    values = parse_qs(parsed.query).get('sslmode') or []
    return str(values[0]).strip().lower() if values else ''


def database_url_options(url: str) -> str:
    """Return the ``options`` embedded in the DSN, or an empty string.

    A scoped test schema is selected with ``options=-c search_path=...``. A
    caller that needs to add its own server option must append to this value;
    passing a bare ``options`` keyword would silently discard the search path.
    """
    try:
        parsed = parse_database_url(url)
    except DatabaseConfigurationError:
        return ''
    values = parse_qs(parsed.query).get('options') or []
    return str(values[0]).strip() if values else ''


def is_transaction_pooler(url: str) -> bool:
    """True when the DSN points at Supabase's transaction pooler.

    The port is the reliable signal. ``pooler.supabase.com`` on a non-pooler
    port is still a normal session/direct connection.
    """
    try:
        parsed = parse_database_url(url)
    except DatabaseConfigurationError:
        return False
    return parsed.port == TRANSACTION_POOLER_PORT


def database_backend(url: Any = None) -> str:
    """Return ``postgresql`` when a DSN is configured, otherwise ``sqlite``."""
    return 'postgresql' if str(url or '').strip() else 'sqlite'


__all__ = [
    'POSTGRES_SCHEMES',
    'TRANSACTION_POOLER_PORT',
    'database_backend',
    'database_url_options',
    'database_url_ssl_mode',
    'is_transaction_pooler',
    'parse_database_url',
    'redacted_database_url',
]
