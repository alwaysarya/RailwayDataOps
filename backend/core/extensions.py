"""Extensions and utilities for the Railway Data Quality System core."""
import functools
import logging
import threading
import time
from collections import defaultdict, deque
from typing import Callable, Any, Optional


def register_blueprint(app, blueprint, **options):
    """Register a Flask blueprint with common configuration."""
    app.register_blueprint(blueprint, **options)
    logger = logging.getLogger(__name__)
    logger.info(f'Registered blueprint: {blueprint.name}')


def handle_errors(app):
    """Add global error handlers to Flask app."""
    from .error_handler import register_error_handlers
    register_error_handlers(app)


def allowed_origin(app, origin: Optional[str], fallback: str) -> str:
    """Resolve the value to send in ``Access-Control-Allow-Origin``.

    Configured origins (``CORS_ORIGINS``, comma separated) are honoured when
    they match the request; otherwise the request's own host is used so the API
    never answers with a wildcard origin.
    """
    configured = app.config.get('CORS_ORIGINS') or []
    if origin and ('*' in configured or origin in configured):
        return origin
    return fallback


def configure_cors(app):
    """Make ``CORS_ORIGINS`` effective for cross-origin API clients."""
    configured = app.config.get('CORS_ORIGINS') or []
    if not configured:
        return

    @app.after_request
    def _apply_cors(response):
        from flask import request
        if not request.path.startswith('/api/'):
            return response
        origin = request.headers.get('Origin')
        resolved = allowed_origin(app, origin, request.host_url.rstrip('/'))
        response.headers['Access-Control-Allow-Origin'] = resolved
        if origin and resolved == origin:
            response.headers['Vary'] = 'Origin'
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
    exempt = {'/health', '/ready', '/live'}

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
    """Decorator to time function execution."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        import time
        start = time.time()
        result = func(*args, **kwargs)
        duration = time.time() - start
        logger = logging.getLogger(__name__)
        logger.debug(f'{func.__name__} executed in {duration:.4f}s')
        return result
    return wrapper