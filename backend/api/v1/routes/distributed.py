"""Real Hadoop distributed processing endpoints (Feature 06)."""
from flask import Blueprint, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.services import distributed_service
from backend.services.dataset_service import DatasetError
from backend.services.distributed_service import DistributedError
from backend.services.job_service import JobError

bp = Blueprint('distributed', __name__, url_prefix='/api/v1')


def _handle(exc):
    if isinstance(exc, (DistributedError, DatasetError, JobError)):
        return fail(exc.message, exc.status_code)
    return internal_error('Distributed processing request failed')


@bp.route('/distributed/meta', methods=['GET'])
def distributed_meta():
    return ok(distributed_service.meta())


@bp.route('/distributed/readiness', methods=['GET'])
def distributed_readiness():
    dataset_id = (request.args.get('dataset_id') or '').strip()
    if not dataset_id:
        return fail('dataset_id is required.', 400)
    try:
        payload = distributed_service.readiness(dataset_id)
    except (DistributedError, DatasetError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001 - never leak a traceback
        return _handle(exc)
    return ok(payload)


@bp.route('/distributed/runs', methods=['GET'])
def distributed_runs():
    try:
        payload = distributed_service.list_runs(
            dataset_id=request.args.get('dataset_id') or None,
            limit=request.args.get('limit', default=distributed_service.DEFAULT_LIMIT),
        )
    except (DistributedError, DatasetError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001
        return _handle(exc)
    return ok(payload)


@bp.route('/jobs/<job_id>/distributed', methods=['GET'])
def distributed_job(job_id):
    live = request.args.get('live', '').lower() in ('1', 'true', 'yes')
    try:
        payload = distributed_service.job_detail(job_id, live=live)
    except (DistributedError, DatasetError, JobError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001
        return _handle(exc)
    return ok(payload)


@bp.route('/distributed/hdfs', methods=['GET'])
def distributed_hdfs():
    try:
        payload = distributed_service.hdfs_inventory(
            request.args.get('path') or distributed_service.HDFS_NAMESPACE
        )
    except DistributedError as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001
        return _handle(exc)
    return ok(payload)
