"""Before vs after quality comparison endpoints (Feature 05)."""
from flask import Blueprint, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.services import comparison_service
from backend.services.comparison_service import ComparisonError
from backend.services.dataset_service import DatasetError
from backend.services.job_service import JobError

bp = Blueprint('comparison', __name__, url_prefix='/api/v1')


def _handle(exc):
    if isinstance(exc, (ComparisonError, DatasetError, JobError)):
        return fail(exc.message, exc.status_code)
    return internal_error('Comparison request failed')


@bp.route('/comparison/meta', methods=['GET'])
def comparison_meta():
    return ok(comparison_service.comparison_meta())


@bp.route('/datasets/<dataset_id>/comparison', methods=['GET'])
def dataset_comparison(dataset_id):
    try:
        comparison = comparison_service.get_comparison(
            dataset_id, job_id=request.args.get('job_id') or None
        )
    except (ComparisonError, DatasetError, JobError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001 - never leak a traceback
        return _handle(exc)
    return ok({'comparison': comparison})


@bp.route('/datasets/<dataset_id>/comparison/runs', methods=['GET'])
def dataset_comparison_runs(dataset_id):
    raw_limit = request.args.get('limit') or comparison_service.DEFAULT_RUN_LIMIT
    try:
        limit = int(raw_limit)
    except (TypeError, ValueError):
        return fail('limit must be an integer.', 400)
    try:
        runs = comparison_service.list_runs(dataset_id, limit=limit)
    except (ComparisonError, DatasetError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001
        return _handle(exc)
    return ok(runs)
