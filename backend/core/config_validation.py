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
from dataclasses import dataclass
from typing import Any, Iterable, List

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
PRODUCTION_PROFILES = frozenset({'production', 'staging'})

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
