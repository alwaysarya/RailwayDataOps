"""Analytics endpoints."""
from flask import Blueprint, request

from backend.api.v1.responses import fail, ok
from backend.api.v1.serializers import public_dataset, public_job
from backend.services import analytics_service
from backend.services.dataset_service import DatasetError

bp = Blueprint('analytics', __name__, url_prefix='/api/v1/analytics')


@bp.route('/overview', methods=['GET'])
def overview():
    try:
        data = analytics_service.get_overview()
    except Exception as exc:  # noqa: BLE001
        return fail(f'Failed to build overview: {exc}', 500)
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
    except Exception as exc:  # noqa: BLE001
        return fail(f'Failed to build charts: {exc}', 500)
    return ok(data)
