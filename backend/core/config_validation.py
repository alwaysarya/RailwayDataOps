"""Startup security validation.

Configuration is validated when the application is created, not when a request
happens to fail. Production-like profiles refuse to start with an unsafe
configuration; development profiles log the same issues as warnings so local
work is never silently blocked, but the problem is visible.

The rules here encode the "secure defaults" requirement in
``docs/security/secure_development.md``.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Iterable, List

from backend.core.db.errors import DatabaseConfigurationError
from backend.core.db.urls import database_url_ssl_mode, parse_database_url

# The historical fallback literal and obvious placeholders. None of these may be
# used outside development/testing.
KNOWN_WEAK_SECRETS = frozenset({
    'railway-data-quality-secret-key',
    'change-me-in-production',
    'change-me',
    'changeme',
    'secret',
    'secret-key',
    'dev',
    'development',
})

MIN_SECRET_LENGTH = 32
MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # 200 MB hard ceiling
PRODUCTION_PROFILES = frozenset({'production', 'staging', 'demo'})
DEMO_PROFILES = frozenset({'demo'})
DEMO_MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB demo cap (resource-constrained)

# Supabase tokens must be signed with an asymmetric key. Symmetric (HS*) and
# "none" algorithms would let a token be forged with a value an attacker can
# guess or obtain, so they are never accepted.
APPROVED_JWT_ALGORITHMS = frozenset({
    'RS256', 'RS384', 'RS512',
    'ES256', 'ES384', 'ES512',
    'PS256', 'PS384', 'PS512',
    'EdDSA',
})

_ERROR = 'error'
_WARNING = 'warning'


@dataclass(frozen=True)
class ConfigIssue:
    """A single configuration finding."""

    level: str
    key: str
    message: str

    def __str__(self) -> str:
        return f'[{self.level}] {self.key}: {self.message}'


class ConfigurationError(RuntimeError):
    """Raised when a production-like profile has an unsafe configuration."""

    def __init__(self, issues: Iterable[ConfigIssue]):
        self.issues = tuple(issues)
        detail = '\n'.join(f'  - {issue}' for issue in self.issues)
        super().__init__(f'Refusing to start with unsafe configuration:\n{detail}')


def _value(config: Any, key: str, default: Any = None) -> Any:
    """Read a setting from a Flask config mapping or a config class."""
    getter = getattr(config, 'get', None)
    if callable(getter):
        return getter(key, default)
    return getattr(config, key, default)


def _secret_problem(secret: str) -> str:
    """Return a human-readable reason the secret is weak, or an empty string."""
    if not secret:
        return 'is empty'
    if secret.strip().lower() in KNOWN_WEAK_SECRETS:
        return 'is a known default or placeholder value'
    if len(secret) < MIN_SECRET_LENGTH:
        return f'is shorter than {MIN_SECRET_LENGTH} characters'
    return ''


def _database_issues(config: Any, production: bool) -> List[ConfigIssue]:
    """Validate PostgreSQL configuration without ever echoing the DSN."""
    issues: List[ConfigIssue] = []
    url = str(_value(config, 'DATABASE_URL', '') or '').strip()

    if os.environ.get('VITE_DATABASE_URL'):
        issues.append(ConfigIssue(
            _ERROR if production else _WARNING,
            'VITE_DATABASE_URL',
            'database credentials must never be exposed to frontend builds',
        ))
    if not url:
        if production:
            issues.append(ConfigIssue(
                _ERROR,
                'DATABASE_URL',
                'must be set to a PostgreSQL DSN in production-like profiles; '
                'SQLite is only for local development/testing and must never be '
                'used as a staging fallback',
            ))
            migration_url = str(_value(config, 'DATABASE_MIGRATION_URL', '') or '').strip()
            if not migration_url:
                issues.append(ConfigIssue(
                    _ERROR,
                    'DATABASE_MIGRATION_URL',
                    'must be set to a separate PostgreSQL migration/owner DSN in '
                    'production-like profiles',
                ))
        return issues

    try:
        parse_database_url(url)
    except DatabaseConfigurationError as exc:
        issues.append(ConfigIssue(
            _ERROR if production else _WARNING,
            'DATABASE_URL',
            str(exc),
        ))
        return issues

    def _integer(name: str, minimum: int, maximum: int | None = None) -> int | None:
        try:
            value = int(_value(config, name, 0) or 0)
        except (TypeError, ValueError):
            issues.append(ConfigIssue(_ERROR, name, 'must be a positive integer'))
            return None
        if value < minimum:
            issues.append(ConfigIssue(_ERROR, name, f'must be at least {minimum}'))
        elif maximum is not None and value > maximum:
            issues.append(ConfigIssue(
                _ERROR, name, f'must not exceed {maximum}; the pool must stay bounded'
            ))
        return value

    pool_min = _integer('DATABASE_POOL_MIN', 0, 50)
    pool_max = _integer('DATABASE_POOL_MAX', 1, 50)
    if pool_min is not None and pool_max is not None and pool_min > pool_max:
        issues.append(ConfigIssue(
            _ERROR, 'DATABASE_POOL_MIN',
            'must be less than or equal to DATABASE_POOL_MAX',
        ))
    for name, minimum in (
        ('DATABASE_POOL_TIMEOUT', 1),
        ('DATABASE_CONNECT_TIMEOUT', 1),
        ('DATABASE_STATEMENT_TIMEOUT_MS', 1),
        ('DATABASE_IDLE_TRANSACTION_TIMEOUT_MS', 1),
    ):
        _integer(name, minimum)

    if production:
        if not bool(_value(config, 'DATABASE_MIGRATIONS_REQUIRED', True)):
            issues.append(ConfigIssue(
                _ERROR,
                'DATABASE_MIGRATIONS_REQUIRED',
                'must be true in production-like profiles',
            ))
        if bool(_value(config, 'DATABASE_AUTO_MIGRATE', False)):
            issues.append(ConfigIssue(
                _ERROR,
                'DATABASE_AUTO_MIGRATE',
                'must be false in production-like profiles; apply migrations explicitly',
            ))
        ssl_mode = (
            database_url_ssl_mode(url)
            or str(_value(config, 'DATABASE_SSL_MODE', '') or '').strip().lower()
        )
        if ssl_mode not in ('require', 'verify-full'):
            issues.append(ConfigIssue(
                _ERROR,
                'DATABASE_SSL_MODE',
                'must be require or verify-full in production-like profiles '
                '(or set sslmode in DATABASE_URL)',
            ))
        migration_url = str(_value(config, 'DATABASE_MIGRATION_URL', '') or '').strip()
        if not migration_url:
            issues.append(ConfigIssue(
                _ERROR,
                'DATABASE_MIGRATION_URL',
                'must be set to a separate migration/owner DSN in production-like profiles',
            ))
        elif migration_url == url:
            issues.append(ConfigIssue(
                _ERROR,
                'DATABASE_MIGRATION_URL',
                'must be different from DATABASE_URL; use a separate migration role in production',
            ))
    return issues


def validate_security_config(config: Any, profile: str) -> List[ConfigIssue]:
    """Return every security finding for ``config`` under ``profile``.

    No exception is raised here so callers can inspect the findings (scripts,
    tests, diagnostics). Use :func:`enforce_security_config` at startup.
    """
    production = profile in PRODUCTION_PROFILES
    issues: List[ConfigIssue] = []

    secret = str(_value(config, 'SECRET_KEY', '') or '')
    problem = _secret_problem(secret)
    if problem:
        issues.append(ConfigIssue(
            _ERROR if production else _WARNING,
            'SECRET_KEY',
            f'{problem}. Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"',
        ))

    origins = list(_value(config, 'CORS_ORIGINS', []) or [])
    if '*' in origins:
        issues.append(ConfigIssue(
            _ERROR,
            'CORS_ORIGINS',
            "wildcard origin '*' is not allowed; list explicit origins",
        ))

    try:
        rate_limit = int(_value(config, 'RATE_LIMIT_PER_MINUTE', 0) or 0)
    except (TypeError, ValueError):
        rate_limit = -1
    if rate_limit < 0:
        issues.append(ConfigIssue(_ERROR, 'RATE_LIMIT_PER_MINUTE', 'must be a non-negative integer'))
    elif rate_limit == 0 and production:
        issues.append(ConfigIssue(
            _ERROR,
            'RATE_LIMIT_PER_MINUTE',
            'must be greater than 0 in production-like profiles',
        ))
    elif rate_limit == 0:
        issues.append(ConfigIssue(
            _WARNING,
            'RATE_LIMIT_PER_MINUTE',
            'rate limiting is disabled; enable it before exposing the API',
        ))

    if production and bool(_value(config, 'DEBUG', False)):
        issues.append(ConfigIssue(_ERROR, 'DEBUG', 'must be false in production-like profiles'))
    if production and bool(_value(config, 'TESTING', False)):
        issues.append(ConfigIssue(_ERROR, 'TESTING', 'must be false in production-like profiles'))

    # --- Reverse proxy / Host header hardening ---
    trusted_hosts = [
        str(value).strip()
        for value in (_value(config, 'TRUSTED_HOSTS', []) or [])
        if str(value).strip()
    ]
    if '*' in trusted_hosts:
        issues.append(ConfigIssue(
            _ERROR,
            'TRUSTED_HOSTS',
            "wildcard '*' is not allowed; list the exact host names",
        ))
    elif not trusted_hosts and production:
        issues.append(ConfigIssue(
            _ERROR,
            'TRUSTED_HOSTS',
            'must list the exact public staging/production host name(s); an empty '
            'allow-list disables Host header validation',
        ))
    trust_proxy = bool(_value(config, 'TRUST_PROXY_HEADERS', False))
    if production and not trust_proxy and rate_limit > 0:
        issues.append(ConfigIssue(
            _ERROR,
            'TRUST_PROXY_HEADERS',
            'must be true in production-like profiles when rate limiting is enabled; '
            'behind the trusted reverse proxy this preserves real-client limiting and '
            'prevents spoofed forwarded-header abuse. Only disable for a direct, '
            'non-proxied deployment with an explicit security review.',
        ))

    # --- Authentication / authorisation (Supabase Auth) ---
    auth_required = bool(_value(config, 'AUTH_REQUIRED', True))
    supabase_url = str(_value(config, 'SUPABASE_URL', '') or '').strip().rstrip('/')
    anon_key = str(_value(config, 'SUPABASE_ANON_KEY', '') or '').strip()
    jwks_url = str(_value(config, 'SUPABASE_JWKS_URL', '') or '').strip()
    issuer = str(_value(config, 'SUPABASE_JWT_ISSUER', '') or '').strip()
    audience = str(_value(config, 'SUPABASE_JWT_AUDIENCE', '') or '').strip()
    allowed_ids = [str(v) for v in (_value(config, 'AUTH_ALLOWED_USER_IDS', []) or []) if str(v).strip()]
    admin_ids = [str(v) for v in (_value(config, 'AUTH_ADMIN_USER_IDS', []) or []) if str(v).strip()]
    allow_anonymous = bool(_value(config, 'AUTH_TESTING_BYPASS', False))
    algorithms = [
        str(v).strip()
        for v in (_value(config, 'AUTH_JWT_ALGORITHMS', []) or [])
        if str(v).strip()
    ]

    if production and not auth_required:
        issues.append(ConfigIssue(
            _ERROR,
            'AUTH_REQUIRED',
            'must be true in production-like profiles; the API cannot be anonymous',
        ))
    if production and allow_anonymous:
        issues.append(ConfigIssue(
            _ERROR,
            'AUTH_TESTING_BYPASS',
            'must be false in production-like profiles',
        ))
    if not algorithms:
        issues.append(ConfigIssue(
            _ERROR,
            'AUTH_JWT_ALGORITHMS',
            'must list at least one approved asymmetric JWT algorithm',
        ))
    else:
        rejected = [value for value in algorithms if value not in APPROVED_JWT_ALGORITHMS]
        if rejected:
            issues.append(ConfigIssue(
                _ERROR,
                'AUTH_JWT_ALGORITHMS',
                'rejected algorithm(s) '
                + ', '.join(sorted(set(rejected)))
                + '; use only '
                + ', '.join(sorted(APPROVED_JWT_ALGORITHMS)),
            ))
    if auth_required:
        if not supabase_url:
            issues.append(ConfigIssue(
                _ERROR if production else _WARNING,
                'SUPABASE_URL',
                'is not set; API access tokens cannot be verified',
            ))
        elif production and not supabase_url.startswith('https://'):
            issues.append(ConfigIssue(
                _ERROR,
                'SUPABASE_URL',
                'must be an https:// Supabase project URL',
            ))
        if not jwks_url:
            issues.append(ConfigIssue(
                _ERROR if production else _WARNING,
                'SUPABASE_JWKS_URL',
                'is not set; expected <SUPABASE_URL>/auth/v1/.well-known/jwks.json',
            ))
        if not anon_key:
            issues.append(ConfigIssue(
                _ERROR if production else _WARNING,
                'SUPABASE_ANON_KEY',
                'is not set; the legacy Jinja screens cannot start a Supabase login',
            ))
        if not issuer:
            issues.append(ConfigIssue(
                _ERROR if production else _WARNING,
                'SUPABASE_JWT_ISSUER',
                'is not set; expected <SUPABASE_URL>/auth/v1',
            ))
        if not audience:
            issues.append(ConfigIssue(
                _ERROR if production else _WARNING,
                'SUPABASE_JWT_AUDIENCE',
                'is not set; expected "authenticated"',
            ))
        if not allowed_ids and not admin_ids:
            issues.append(ConfigIssue(
                _ERROR if production else _WARNING,
                'AUTH_ALLOWED_USER_IDS',
                'is empty; no Supabase account can access the API',
            ))

    try:
        max_bytes = int(_value(config, 'MAX_CONTENT_LENGTH', 0) or 0)
    except (TypeError, ValueError):
        max_bytes = -1
    if max_bytes <= 0:
        issues.append(ConfigIssue(_ERROR, 'MAX_CONTENT_LENGTH', 'must be a positive byte limit'))
    elif max_bytes > MAX_UPLOAD_BYTES:
        issues.append(ConfigIssue(
            _WARNING,
            'MAX_CONTENT_LENGTH',
            f'exceeds the {MAX_UPLOAD_BYTES} byte hard ceiling',
        ))
    if profile in DEMO_PROFILES and 0 < max_bytes > DEMO_MAX_UPLOAD_BYTES:
        issues.append(ConfigIssue(
            _ERROR,
            'MAX_CONTENT_LENGTH',
            f'must not exceed {DEMO_MAX_UPLOAD_BYTES} bytes (5 MB) in demo profile',
        ))

    try:
        max_jobs = int(_value(config, 'MAX_CONCURRENT_JOBS', 0) or 0)
    except (TypeError, ValueError):
        max_jobs = -1
    if max_jobs < 0:
        issues.append(ConfigIssue(_ERROR, 'MAX_CONCURRENT_JOBS', 'must be a non-negative integer (0 disables the cap)'))
    elif profile in DEMO_PROFILES and max_jobs != 1:
        issues.append(ConfigIssue(
            _ERROR,
            'MAX_CONCURRENT_JOBS',
            'must be 1 in demo profile to prevent resource exhaustion on small instances',
        ))

    if profile in DEMO_PROFILES and bool(_value(config, 'ENABLE_HADOOP_INTEGRATION', False)):
        issues.append(ConfigIssue(
            _ERROR,
            'ENABLE_HADOOP_INTEGRATION',
            'must be false in demo profile; demo runs local pandas processing only',
        ))

    extensions = set(_value(config, 'ALLOWED_EXTENSIONS', {'csv'}) or set())
    unexpected = extensions - {'csv'}
    if unexpected:
        issues.append(ConfigIssue(
            _ERROR,
            'ALLOWED_EXTENSIONS',
            f'only CSV uploads are supported; remove {sorted(unexpected)}',
        ))

    wsl_check = getattr(config, 'wsl_path_warnings', None)
    if callable(wsl_check):
        for warning in wsl_check():
            issues.append(ConfigIssue(_WARNING, 'WSL_PATH', warning))

    issues.extend(_database_issues(config, production))
    return issues


def enforce_security_config(config: Any, profile: str,
                            logger: logging.Logger | None = None) -> List[ConfigIssue]:
    """Validate and enforce configuration. Raises on errors in production.

    Every finding is logged. Production-like profiles raise
    :class:`ConfigurationError`; development and testing continue with warnings.
    """
    log = logger or logging.getLogger('backend.config')
    issues = validate_security_config(config, profile)
    errors = [issue for issue in issues if issue.level == _ERROR]

    for issue in issues:
        if issue.level == _ERROR:
            log.error('%s', issue)
        else:
            log.warning('%s', issue)

    if errors:
        raise ConfigurationError(errors)
    return issues
