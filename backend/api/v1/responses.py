"""Professional JSON API responses with consistent format."""
from flask import current_app, g, jsonify, request


def ok(data=None, status: int = 200, **extra):
    """Return a successful JSON response with consistent format."""
    payload = {
        'success': True,
        'data': data or {},
        'status_code': status,
        'timestamp': request.headers.get('X-Request-Id', None)
    }
    payload.update(extra)
    return jsonify(payload), status


def fail(message: str, status: int = 400, **extra):
    """Return a failed JSON response with consistent format."""
    payload = {
        'success': False,
        'error': message,
        'status_code': status,
        'timestamp': request.headers.get('X-Request-Id', None)
    }
    payload.update(extra)
    return jsonify(payload), status


def internal_error(context: str, status: int = 500):
    """Log a server-side failure and return a non-revealing message.

    Call this from an ``except`` block so the full traceback is attached to the
    log line. The client receives a stable message plus the request ID, never
    exception text, filesystem paths, SQL errors or infrastructure details.
    """
    request_id = getattr(g, 'request_id', None) or 'unknown'
    current_app.logger.exception('%s (request_id=%s)', context, request_id)
    return fail(
        f'{context}. Please try again later. (request ID: {request_id})',
        status=status,
    )


def not_found(message: str = 'Not found'):
    """Return 404 response."""
    return fail(message, status=404)


def bad_request(message: str = 'Bad request'):
    """Return 400 response."""
    return fail(message, status=400)


def unauthorized(message: str = 'Unauthorized'):
    """Return 401 response."""
    return fail(message, status=401)


def forbidden(message: str = 'Forbidden'):
    """Return 403 response."""
    return fail(message, status=403)


def too_large(message: str = 'File too large'):
    """Return 413 response."""
    return fail(message, status=413)


def method_not_allowed(message: str = 'Method not allowed'):
    """Return 405 response."""
    return fail(message, status=405)


def validation_error(errors: dict, message: str = 'Validation failed'):
    """Return 400 response for validation errors."""
    return fail(message, status=400, errors=errors)


def rate_limit_exceeded(retry_after: int = 60):
    """Return 429 response."""
    return fail('Rate limit exceeded', status=429, retry_after=retry_after)