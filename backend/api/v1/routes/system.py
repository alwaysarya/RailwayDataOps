"""System status endpoints."""
from flask import Blueprint, request

from backend.api.v1.responses import forbidden, internal_error, ok
from backend.app.auth import current_user
from backend.integrations.hadoop import hadoop_health
from backend.services import system_service, analytics_service

bp = Blueprint('system', __name__, url_prefix='/api/v1/system')


def _admin_guard():
    """Return a 403 response unless the verified caller is a server-side admin."""
    user = current_user() or {}
    if user.get('role') != 'admin':
        return forbidden('Administrator access is required for system diagnostics.')
    return None


@bp.route('/status', methods=['GET'])
def status():
    denied = _admin_guard()
    if denied:
        return denied
    refresh = request.args.get('refresh', '').lower() in ('1', 'true', 'yes')
    try:
        if refresh:
            hadoop_health.clear_status_cache()
        data = system_service.get_system_status(force=refresh)
    except Exception:  # noqa: BLE001
        return internal_error('Could not read system status')
    return ok(data)


@bp.route('/overview', methods=['GET'])
def overview():
    try:
        stats = analytics_service.get_overview()
    except Exception:  # noqa: BLE001
        return internal_error('Could not read the system overview')
    return ok(stats)
