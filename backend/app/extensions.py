"""HTTP extensions for the Flask application.

CORS and rate limiting are web-layer concerns, so they live next to the
application factory rather than in ``backend.core``. Keeping them here is what
lets the architecture test assert that ``backend.core`` and ``backend.services``
never import Flask.
"""
import functools
import logging
import threading
import time
from collections import defaultdict, deque
from typing import Callable, Optional

API_METHODS = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
API_HEADERS = 'Content-Type, Authorization, X-Request-Id'


def allowed_origin(app, origin: Optional[str], fallback: str) -> str:
    """Resolve the value to send in ``Access-Control-Allow-Origin``.

    Only exact matches from ``CORS_ORIGINS`` (comma separated) are reflected.
    A request with an unknown ``Origin`` gets no CORS header at all, so the
    browser blocks it; a request without an ``Origin`` (same-origin navigation,
    curl, server-side probes) receives the request host. A wildcard is never
    emitted.
    """
    configured = app.config.get('CORS_ORIGINS') or []
    if '*' in configured:
        # Startup validation rejects this; refusing it here too means a runtime
        # change can never silently turn CORS into a wildcard.
        logging.getLogger(__name__).warning(
            'Ignoring wildcard CORS_ORIGINS entry; list explicit origins instead.'
        )
        configured = [value for value in configured if value != '*']
    if origin:
        return origin if origin in configured else ''
    return fallback


def configure_cors(app):
    """Set exact-origin CORS headers on API responses.

    Authentication uses bearer tokens, not cookies, so credentials are never
    enabled and no wildcard origin is possible.
    """

    @app.after_request
    def _apply_cors(response):
        from flask import request
        if not request.path.startswith('/api/'):
            return response

        origin = request.headers.get('Origin')
        resolved = allowed_origin(app, origin, request.host_url.rstrip('/'))
        if resolved:
            response.headers.setdefault('Access-Control-Allow-Origin', resolved)
        if origin:
            response.vary.add('Origin')
        response.headers.setdefault('Access-Control-Allow-Methods', API_METHODS)
        response.headers.setdefault('Access-Control-Allow-Headers', API_HEADERS)
        response.headers.setdefault('Access-Control-Max-Age', '600')
        return response


def configure_rate_limit(app):
    """In-process fixed-window rate limiting for API requests.

    Disabled when ``RATE_LIMIT_PER_MINUTE`` is 0 (the local default) or while
    testing. Health/liveness probes are exempt so orchestrators can always reach
    them.
    """
    limit = int(app.config.get('RATE_LIMIT_PER_MINUTE') or 0)
    if limit <= 0 or app.config.get('TESTING'):
        return

    window = 60.0
    hits: dict = defaultdict(deque)
    lock = threading.Lock()
    exempt = {'/health', '/ready', '/live', '/metrics'}

    @app.before_request
    def _rate_limit():
        from flask import jsonify, request
        if request.method == 'OPTIONS' or request.path in exempt:
            return None
        forwarded = (request.headers.get('X-Forwarded-For') or '').split(',')[0].strip()
        client = forwarded or request.remote_addr or 'unknown'
        now = time.monotonic()
        with lock:
            bucket = hits[client]
            while bucket and now - bucket[0] > window:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window - (now - bucket[0])) + 1)
                response = jsonify({
                    'success': False,
                    'error': 'Rate limit exceeded. Please retry later.',
                    'status_code': 429,
                    'timestamp': None,
                })
                response.status_code = 429
                response.headers['Retry-After'] = str(retry_after)
                return response
            bucket.append(now)
        return None


def timing_decorator(func: Callable) -> Callable:
    """Decorator that logs how long a function took."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        duration = time.time() - start
        logging.getLogger(__name__).debug('%s executed in %.4fs', func.__name__, duration)
        return result
    return wrapper
