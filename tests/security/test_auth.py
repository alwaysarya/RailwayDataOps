"""Supabase access-token authentication tests.

These tests never contact a real Supabase project. The API guard is exercised
through an injected verifier, and the JWT verifier itself is exercised with a
locally generated RSA key and a fake JWKS key client.
"""
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from backend.app import auth as auth_module
from backend.app.auth import AuthError, AuthUnavailable, JwtVerifier

ISSUER = 'https://example.supabase.co/auth/v1'
AUDIENCE = 'authenticated'

ALLOWED_USER = '11111111-1111-1111-1111-111111111111'
ADMIN_USER = '22222222-2222-2222-2222-222222222222'
UNKNOWN_USER = '33333333-3333-3333-3333-333333333333'


@pytest.fixture()
def auth_app(app):
    """Enable real (non-bypassed) auth with an injectable verifier."""
    original = {
        key: app.config.get(key)
        for key in (
            'AUTH_REQUIRED',
            'AUTH_TESTING_BYPASS',
            'AUTH_VERIFIER',
            'AUTH_ALLOWED_USER_IDS',
            'AUTH_ADMIN_USER_IDS',
            'CORS_ORIGINS',
        )
    }
    app.config.update(
        # Pin the guard on: a developer's local .env may set AUTH_REQUIRED=false
        # for anonymous development, which must not weaken these assertions.
        AUTH_REQUIRED=True,
        AUTH_TESTING_BYPASS=False,
        AUTH_VERIFIER=None,
        AUTH_ALLOWED_USER_IDS=[ALLOWED_USER],
        AUTH_ADMIN_USER_IDS=[ADMIN_USER],
    )
    try:
        yield app
    finally:
        app.config.update(original)


@pytest.fixture()
def dev_bypass_app(app):
    """Run with only the AUTH_REQUIRED=false development bypass active."""
    original = {
        key: app.config.get(key)
        for key in ('AUTH_REQUIRED', 'AUTH_TESTING_BYPASS', 'AUTH_VERIFIER')
    }
    app.config.update(
        AUTH_REQUIRED=False,
        AUTH_TESTING_BYPASS=False,
        AUTH_VERIFIER=None,
    )
    try:
        yield app
    finally:
        app.config.update(original)


def verifier_for(claims_by_token, error=None):
    def _verify(token):
        if error is not None:
            raise error
        if token not in claims_by_token:
            raise AuthError('unknown token')
        return claims_by_token[token]

    return _verify


def test_missing_token_is_rejected(auth_app):
    response = auth_app.test_client().get('/api/v1/datasets')
    assert response.status_code == 401
    assert response.headers['WWW-Authenticate'] == 'Bearer'
    assert response.get_json()['success'] is False


def test_malformed_token_is_rejected(auth_app):
    client = auth_app.test_client()
    for header in ('Bearer', 'Basic abc', 'Bearer a b', ''):
        response = client.get('/api/v1/datasets', headers={'Authorization': header})
        assert response.status_code == 401


def test_invalid_token_is_rejected(auth_app):
    auth_app.config['AUTH_VERIFIER'] = verifier_for({}, error=Exception('bad signature'))
    response = auth_app.test_client().get(
        '/api/v1/datasets', headers={'Authorization': 'Bearer forged'}
    )
    assert response.status_code == 401


def test_authenticated_but_unlisted_user_is_forbidden(auth_app):
    auth_app.config['AUTH_VERIFIER'] = verifier_for({
        'unknown': {'sub': UNKNOWN_USER, 'email': 'stranger@example.com'},
    })
    response = auth_app.test_client().get(
        '/api/v1/datasets', headers={'Authorization': 'Bearer unknown'}
    )
    assert response.status_code == 403
    body = response.get_json()
    assert body['success'] is False
    assert 'authorised' in body['error'].lower()
    # The UI uses this marker to show the access overlay for account-level
    # denials, without treating endpoint-specific 403s the same way.
    assert response.headers.get('X-RailGuard-Access') == 'denied'


def test_allowlisted_user_can_use_the_api(auth_app):
    auth_app.config['AUTH_VERIFIER'] = verifier_for({
        'allowed': {'sub': ALLOWED_USER, 'email': 'engineer@example.com'},
    })
    client = auth_app.test_client()
    assert client.get(
        '/api/v1/datasets', headers={'Authorization': 'Bearer allowed'}
    ).status_code == 200

    me = client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer allowed'})
    assert me.status_code == 200
    user = me.get_json()['data']['user']
    assert user == {
        'id': ALLOWED_USER,
        'email': 'engineer@example.com',
        'role': 'user',
    }


def test_admin_role_comes_from_the_server_allowlist(auth_app):
    auth_app.config['AUTH_VERIFIER'] = verifier_for({
        'admin': {'sub': ADMIN_USER, 'email': 'admin@example.com'},
    })
    response = auth_app.test_client().get(
        '/api/v1/auth/me', headers={'Authorization': 'Bearer admin'}
    )
    assert response.status_code == 200
    assert response.get_json()['data']['user']['role'] == 'admin'


def test_system_diagnostics_require_a_server_authorised_admin(auth_app):
    auth_app.config['AUTH_VERIFIER'] = verifier_for({
        'allowed': {'sub': ALLOWED_USER, 'email': 'engineer@example.com'},
        'admin': {'sub': ADMIN_USER, 'email': 'admin@example.com'},
    })
    client = auth_app.test_client()

    denied = client.get(
        '/api/v1/system/status', headers={'Authorization': 'Bearer allowed'}
    )
    assert denied.status_code == 403
    assert 'administrator' in denied.get_json()['error'].lower()
    # Endpoint-level authorisation failures must not look like an account ban.
    assert 'X-RailGuard-Access' not in denied.headers

    allowed = client.get(
        '/api/v1/system/status', headers={'Authorization': 'Bearer admin'}
    )
    assert allowed.status_code == 200
    assert allowed.get_json()['data']['directories']


def test_role_metadata_in_the_token_is_ignored(auth_app):
    auth_app.config['AUTH_VERIFIER'] = verifier_for({
        'spoofed': {
            'sub': ALLOWED_USER,
            'email': 'engineer@example.com',
            'role': 'admin',
            'user_metadata': {'role': 'admin', 'is_admin': True},
        },
    })
    response = auth_app.test_client().get(
        '/api/v1/auth/me', headers={'Authorization': 'Bearer spoofed'}
    )
    assert response.status_code == 200
    assert response.get_json()['data']['user']['role'] == 'user'


def test_health_endpoints_stay_public(auth_app):
    client = auth_app.test_client()
    for path in ('/health', '/ready', '/live'):
        assert client.get(path).status_code == 200


def test_preflight_is_not_authenticated_and_echoes_configured_origin(auth_app):
    origin = 'https://app.example.com'
    auth_app.config['CORS_ORIGINS'] = [origin]
    response = auth_app.test_client().open(
        '/api/v1/datasets',
        method='OPTIONS',
        headers={
            'Origin': origin,
            'Access-Control-Request-Method': 'GET',
            'Access-Control-Request-Headers': 'authorization',
        },
    )
    assert response.status_code < 400
    assert response.headers.get('Access-Control-Allow-Origin') == origin


def test_unknown_origin_receives_no_cors_permission(auth_app):
    auth_app.config['CORS_ORIGINS'] = ['https://app.example.com']
    response = auth_app.test_client().get(
        '/api/v1/datasets',
        headers={'Origin': 'https://evil.example.com'},
    )
    assert response.status_code == 401
    assert 'Access-Control-Allow-Origin' not in response.headers


def test_wildcard_verification_failures_never_leak_details(auth_app):
    auth_app.config['AUTH_VERIFIER'] = verifier_for(
        {}, error=ValueError('internal signing key path C:/secrets/key.pem')
    )
    response = auth_app.test_client().get(
        '/api/v1/datasets', headers={'Authorization': 'Bearer broken'}
    )
    assert response.status_code == 401
    assert 'secret' not in response.get_data(as_text=True).lower()


# --------------------------------------------------------------------------
# Development-only AUTH_REQUIRED=false bypass
# --------------------------------------------------------------------------

def test_development_bypass_returns_the_synthetic_admin_identity(dev_bypass_app):
    response = dev_bypass_app.test_client().get('/api/v1/auth/me')
    assert response.status_code == 200
    assert response.get_json()['data']['user'] == {
        'id': 'local-development',
        'email': '',
        'role': 'admin',
    }


def test_development_bypass_allows_admin_diagnostics_without_a_token(dev_bypass_app):
    response = dev_bypass_app.test_client().get('/api/v1/system/status')
    assert response.status_code == 200
    assert response.get_json()['data']['directories']


def test_development_bypass_still_keeps_health_endpoints_public(dev_bypass_app):
    client = dev_bypass_app.test_client()
    for path in ('/health', '/ready', '/live'):
        assert client.get(path).status_code == 200


# --------------------------------------------------------------------------
# JwtVerifier contract (no network access)
# --------------------------------------------------------------------------

@pytest.fixture(scope='module')
def rsa_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


class _FakeKey:
    def __init__(self, key):
        self.key = key


class _FakeKeyClient:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return _FakeKey(self.key)


def _verifier(public_pem):
    return JwtVerifier(
        jwks_url='https://example.supabase.co/auth/v1/.well-known/jwks.json',
        issuer=ISSUER,
        audience=AUDIENCE,
        key_client=_FakeKeyClient(public_pem),
    )


def _token(private_pem, **overrides):
    now = int(time.time())
    claims = {
        'sub': ALLOWED_USER,
        'email': 'engineer@example.com',
        'aud': AUDIENCE,
        'iss': ISSUER,
        'iat': now,
        'exp': now + 600,
    }
    claims.update(overrides)
    return jwt.encode(claims, private_pem, algorithm='RS256')


def test_jwt_verifier_accepts_a_valid_token(rsa_key):
    private_pem, public_pem = rsa_key
    claims = _verifier(public_pem).verify(_token(private_pem))
    assert claims['sub'] == ALLOWED_USER
    assert claims['email'] == 'engineer@example.com'


def test_jwt_verifier_rejects_wrong_issuer(rsa_key):
    private_pem, public_pem = rsa_key
    with pytest.raises(AuthError):
        _verifier(public_pem).verify(_token(private_pem, iss='https://evil.example.com'))


def test_jwt_verifier_rejects_wrong_audience(rsa_key):
    private_pem, public_pem = rsa_key
    with pytest.raises(AuthError):
        _verifier(public_pem).verify(_token(private_pem, aud='service_role'))


def test_jwt_verifier_rejects_expired_tokens(rsa_key):
    private_pem, public_pem = rsa_key
    expired = _token(private_pem, exp=int(time.time()) - 30)
    with pytest.raises(AuthError):
        _verifier(public_pem).verify(expired)


def test_jwt_verifier_rejects_tokens_without_a_subject(rsa_key):
    private_pem, public_pem = rsa_key
    token = _token(private_pem)
    claims = jwt.decode(token, options={'verify_signature': False})
    claims.pop('sub')
    with pytest.raises(AuthError):
        _verifier(public_pem).verify(jwt.encode(claims, private_pem, algorithm='RS256'))


def test_jwt_verifier_reports_provider_outage_as_unavailable(rsa_key):
    _, public_pem = rsa_key

    class _DownClient:
        def get_signing_key_from_jwt(self, token):
            raise jwt.PyJWKClientConnectionError('offline')

    verifier = JwtVerifier(
        jwks_url='https://example.supabase.co/auth/v1/.well-known/jwks.json',
        issuer=ISSUER,
        audience=AUDIENCE,
        key_client=_DownClient(),
    )
    with pytest.raises(AuthUnavailable):
        verifier.verify('any.token.value')


def test_unavailable_identity_provider_returns_503(auth_app, monkeypatch):
    def _unavailable(token):
        raise auth_module.AuthUnavailable('offline')

    auth_app.config['AUTH_VERIFIER'] = _unavailable
    response = auth_app.test_client().get(
        '/api/v1/datasets', headers={'Authorization': 'Bearer any'}
    )
    assert response.status_code == 503


# --------------------------------------------------------------------------
# Algorithm policy (L3): only approved asymmetric algorithms are accepted
# --------------------------------------------------------------------------

def test_jwt_verifier_defaults_to_asymmetric_algorithms():
    verifier = JwtVerifier(
        jwks_url='https://example.supabase.co/auth/v1/.well-known/jwks.json',
        issuer=ISSUER,
        audience=AUDIENCE,
    )
    assert verifier.algorithms == ['RS256', 'ES256']


@pytest.mark.parametrize('algorithms', [
    [],
    ['none'],
    ['HS256'],
    ['HS512'],
    ['RS256', 'HS256'],
    ['made-up'],
])
def test_jwt_verifier_refuses_unapproved_algorithms(algorithms):
    with pytest.raises(ValueError):
        JwtVerifier(
            jwks_url='https://example.supabase.co/auth/v1/.well-known/jwks.json',
            issuer=ISSUER,
            audience=AUDIENCE,
            algorithms=algorithms,
        )


@pytest.mark.parametrize('algorithm,key', [
    ('HS256', 'publicly-guessable-secret-key-for-tests-only'),
    ('none', None),
])
def test_jwt_verifier_rejects_verification_time_algorithm_confusion(rsa_key, algorithm, key):
    """A token whose header algorithm is unapproved must fail verification.

    The signing key is irrelevant for HS*/none: ``jwt.decode`` must refuse the
    header algorithm before any claims are trusted.
    """
    private_pem, public_pem = rsa_key
    claims = jwt.decode(
        _token(private_pem),
        options={'verify_signature': False},
    )
    forged = jwt.encode(claims, key, algorithm=algorithm)
    with pytest.raises(AuthError):
        _verifier(public_pem).verify(forged)
