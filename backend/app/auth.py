"""Supabase access-token authentication for the JSON API.

The browser obtains an access token from Supabase Auth and sends it as
``Authorization: Bearer <token>``. The backend verifies the token itself against
the Supabase project's JWKS endpoint (signature, issuer, audience and expiry);
it never trusts client-supplied identity or role claims.

Authorisation is deliberately separate from authentication: a valid Supabase
account may only use the API when its user ID appears in the server-side
``AUTH_ALLOWED_USER_IDS`` (or ``AUTH_ADMIN_USER_IDS``) allow-list. Roles are
derived from that allow-list, never from ``user_metadata``.
"""
from __future__ import annotations

import logging
import threading
from typing import Callable, Dict, Iterable, Optional

import jwt
from flask import Flask, g, request

from backend.api.v1.responses import fail
from backend.core import metrics
from backend.core.config_validation import APPROVED_JWT_ALGORITHMS
from backend.core.tenancy import bind_identity, clear_identity, identity_from_user

logger = logging.getLogger(__name__)


class AuthError(Exception):
    """A token failed verification (reported to the client as 401)."""


class AuthUnavailable(Exception):
    """The server cannot verify tokens right now (reported as 503)."""


def _as_set(values: Optional[Iterable[str]]) -> set:
    return {str(value).strip() for value in (values or []) if str(value).strip()}


class JwtVerifier:
    """Verify Supabase JWTs using a cached JWKS key set."""

    def __init__(
        self,
        jwks_url: str,
        issuer: str,
        audience: str,
        algorithms: Optional[Iterable[str]] = None,
        key_client=None,
    ) -> None:
        if not jwks_url:
            raise ValueError('A Supabase JWKS URL is required')
        if not issuer:
            raise ValueError('A Supabase JWT issuer is required')
        if not audience:
            raise ValueError('A Supabase JWT audience is required')
        self.jwks_url = jwks_url
        self.issuer = issuer
        self.audience = audience
        if algorithms is None:
            algorithms = ('RS256', 'ES256')
        resolved = list(algorithms)
        if not resolved:
            raise ValueError('At least one approved JWT algorithm is required')
        rejected = [value for value in resolved if value not in APPROVED_JWT_ALGORITHMS]
        if rejected:
            raise ValueError(
                'Refusing to verify tokens with unapproved algorithm(s): '
                + ', '.join(sorted(set(rejected)))
            )
        self.algorithms = resolved
        self._key_client = key_client
        self._lock = threading.Lock()

    def _client(self):
        # PyJWKClient already caches keys; build it lazily so the app can start
        # (and serve health checks) even when the identity provider is down.
        if self._key_client is None:
            with self._lock:
                if self._key_client is None:
                    self._key_client = jwt.PyJWKClient(
                        self.jwks_url,
                        cache_keys=True,
                        lifespan=300,
                        timeout=10,
                    )
        return self._key_client

    def verify(self, token: str) -> Dict:
        """Return verified claims, raising :class:`AuthError` on failure."""
        try:
            signing_key = self._client().get_signing_key_from_jwt(token)
            return jwt.decode(
                token,
                signing_key.key,
                algorithms=self.algorithms,
                audience=self.audience,
                issuer=self.issuer,
                options={'require': ['exp', 'iat', 'sub', 'aud', 'iss']},
            )
        except jwt.PyJWKClientConnectionError as exc:
            logger.error('Could not reach the Supabase JWKS endpoint: %s', exc)
            raise AuthUnavailable('Identity provider is unavailable') from exc
        except jwt.PyJWKClientError as exc:
            logger.warning('JWKS lookup failed: %s', exc)
            raise AuthError('Invalid or expired token') from exc
        except jwt.PyJWTError as exc:
            logger.info('Rejected access token: %s', exc)
            raise AuthError('Invalid or expired token') from exc
        except Exception as exc:  # noqa: BLE001 - never leak verification detail
            logger.warning('Unexpected token verification failure: %s', exc)
            raise AuthError('Invalid or expired token') from exc


def _verifier_for(app: Flask) -> JwtVerifier:
    verifier = app.extensions.get('railguard_jwt_verifier')
    if verifier is None:
        verifier = JwtVerifier(
            jwks_url=app.config.get('SUPABASE_JWKS_URL') or '',
            issuer=app.config.get('SUPABASE_JWT_ISSUER') or '',
            audience=app.config.get('SUPABASE_JWT_AUDIENCE') or 'authenticated',
            algorithms=app.config.get('AUTH_JWT_ALGORITHMS'),
        )
        app.extensions['railguard_jwt_verifier'] = verifier
    return verifier


def _bearer_token(header: Optional[str]) -> Optional[str]:
    if not header:
        return None
    parts = header.split()
    if len(parts) != 2 or parts[0].lower() != 'bearer' or not parts[1]:
        return None
    return parts[1]


def _unauthorized(message: str = 'Authentication required'):
    response, status = fail(message, status=401)
    response.headers['WWW-Authenticate'] = 'Bearer'
    return response, status


def authenticate_request(app: Flask):
    """Authenticate and authorise the current request, or return a response.

    Health/liveness endpoints are outside ``/api`` and stay public. CORS
    preflight requests are exempt because browsers do not attach credentials to
    them; the actual request is still protected.
    """
    if not app.config.get('AUTH_REQUIRED', True):
        # Local development only: production-like profiles refuse to start with
        # this setting (see config validation). Give the request a synthetic
        # admin identity so admin-only diagnostics behave like a signed-in local
        # operator instead of 401/403.
        g.user = {'id': 'local-development', 'email': '', 'role': 'admin'}
        bind_identity(identity_from_user(g.user))
        return None
    if app.config.get('TESTING') and app.config.get('AUTH_TESTING_BYPASS'):
        # The pytest profile deliberately runs without Supabase. Give those
        # requests a synthetic server-side admin identity so tests exercise the
        # same role checks as production; production rejects this bypass.
        g.user = {'id': 'testing-bypass', 'email': '', 'role': 'admin'}
        bind_identity(identity_from_user(g.user))
        return None
    if request.method == 'OPTIONS' or not request.path.startswith('/api/'):
        return None

    token = _bearer_token(request.headers.get('Authorization'))
    if not token:
        metrics.inc('railguard_auth_denied_total', {'reason': 'missing_token'})
        return _unauthorized()

    injected = app.config.get('AUTH_VERIFIER')
    try:
        if callable(injected):
            claims = injected(token)
        else:
            claims = _verifier_for(app).verify(token)
    except AuthUnavailable:
        metrics.inc('railguard_auth_denied_total', {'reason': 'idp_unavailable'})
        return fail('Authentication is temporarily unavailable.', status=503)
    except Exception:  # noqa: BLE001 - all verification failures are 401
        metrics.inc('railguard_auth_denied_total', {'reason': 'invalid_token'})
        return _unauthorized()

    if not isinstance(claims, dict):
        metrics.inc('railguard_auth_denied_total', {'reason': 'invalid_claims'})
        return _unauthorized()

    user_id = str(claims.get('sub') or '').strip()
    if not user_id:
        metrics.inc('railguard_auth_denied_total', {'reason': 'missing_subject'})
        return _unauthorized()

    allowed = _as_set(app.config.get('AUTH_ALLOWED_USER_IDS'))
    admins = _as_set(app.config.get('AUTH_ADMIN_USER_IDS'))
    if user_id not in allowed and user_id not in admins:
        metrics.inc('railguard_auth_denied_total', {'reason': 'not_allowlisted'})
        logger.warning('Rejected authenticated user %s: not on the allow-list', user_id)
        response, status = fail('This account is not authorised to use RailGuard.', status=403)
        # Lets the UI distinguish an account-level denial (show the access
        # overlay) from a per-endpoint authorisation failure such as the
        # admin-only diagnostics endpoint.
        response.headers['X-RailGuard-Access'] = 'denied'
        return response, status

    g.user = {
        'id': user_id,
        'email': str(claims.get('email') or ''),
        'role': 'admin' if user_id in admins else 'user',
    }
    bind_identity(identity_from_user(g.user))
    return None


def current_user() -> Optional[Dict]:
    """Return the authenticated user for the current request, if any."""
    return getattr(g, 'user', None)


def install_auth(app: Flask) -> None:
    """Register the global API guard (``/api/*`` only)."""
    if not app.config.get('AUTH_REQUIRED', True):
        app.logger.warning(
            'AUTH_REQUIRED is false: the API guard is DISABLED and every request '
            'is treated as a synthetic local admin. This is for loopback '
            'development only; production and staging refuse to start with it.'
        )

    @app.before_request
    def _authenticate_api():
        # Start every request from a clean slate so a pooled worker thread can
        # never inherit the previous request's identity.
        clear_identity()
        return authenticate_request(app)

    @app.teardown_request
    def _release_identity(_exc=None):
        clear_identity()
