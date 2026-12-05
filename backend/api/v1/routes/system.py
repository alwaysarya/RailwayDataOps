"""System status endpoints."""
from flask import Blueprint, request
from backend.api.v1.responses import fail, ok
from backend.integrations.hadoop import hadoop_health
from backend.services import system_service, analytics_service

bp = Blueprint('system', __name__, url_prefix='/api/v1/system')


@bp.route('/status', methods=['GET'])
def status():
    try:
        if request.args.get('refresh', '').lower() in ('1', 'true', 'yes'):
            hadoop_health.clear_status_cache()
        data = system_service.get_system_status(force=request.args.get('refresh', '').lower()
                                                in ('1', 'true', 'yes'))
    except Exception as exc:  # noqa: BLE001
        return fail(f'Failed to read system status: {exc}', 500)
    return ok(data)


@bp.route('/overview', methods=['GET'])
def overview():
    try:
        stats = analytics_service.get_overview()
    except Exception as exc:  # noqa: BLE001
        return fail(f'Failed to read overview: {exc}', 500)
    return ok(stats)
