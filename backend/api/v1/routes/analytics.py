"""Analytics endpoints."""
from flask import Blueprint, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.api.v1.serializers import public_dataset, public_job
from backend.services import analytics_service
from backend.services.dataset_service import DatasetError

bp = Blueprint('analytics', __name__, url_prefix='/api/v1/analytics')


@bp.route('/overview', methods=['GET'])
def overview():
    try:
        data = analytics_service.get_overview()
    except Exception:  # noqa: BLE001
        return internal_error('Could not build the analytics overview')
    data['recent_jobs'] = [public_job(job) for job in data.get('recent_jobs') or []]
    if data.get('latest_dataset'):
        data['latest_dataset'] = public_dataset(data['latest_dataset'])
    return ok(data)


@bp.route('/charts', methods=['GET'])
def charts():
    dataset_id = request.args.get('dataset_id')
    source = request.args.get('source', 'auto')
    if not dataset_id:
        return fail('dataset_id is required.', 400)
    try:
        data = analytics_service.get_dataset_analytics(dataset_id, source=source)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    except Exception:  # noqa: BLE001
        return internal_error('Could not build dataset charts')
    return ok(data)
