"""Authenticated identity endpoint.

The response is derived exclusively from the verified token and the server-side
authorisation lists; it never mirrors client-supplied role metadata.
"""
from flask import Blueprint

from backend.api.v1.responses import ok
from backend.app.auth import current_user

bp = Blueprint('auth', __name__, url_prefix='/api/v1/auth')


@bp.route('/me', methods=['GET'])
def me():
    """Return the identity and server-derived role of the current caller."""
    user = current_user() or {}
    return ok({
        'user': {
            'id': user.get('id', ''),
            'email': user.get('email', ''),
            'role': user.get('role', 'user'),
        }
    })
