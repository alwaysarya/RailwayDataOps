"""Hadoop cluster monitoring endpoints (Feature 07)."""
from flask import Blueprint, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.services import cluster_service
from backend.services.cluster_service import ClusterError

bp = Blueprint('cluster', __name__, url_prefix='/api/v1/cluster')


def _truthy(value: str) -> bool:
    return (value or '').lower() in ('1', 'true', 'yes')


def _handle(exc):
    if isinstance(exc, ClusterError):
        return fail(exc.message, exc.status_code)
    return internal_error('Cluster monitoring request failed')


@bp.route('/meta', methods=['GET'])
def cluster_meta():
    return ok(cluster_service.meta())


@bp.route('/overview', methods=['GET'])
def cluster_overview():
    try:
        payload = cluster_service.overview(refresh=_truthy(request.args.get('refresh', '')))
    except Exception as exc:  # noqa: BLE001 - never leak a traceback
        return _handle(exc)
    return ok(payload)


@bp.route('/nodes', methods=['GET'])
def cluster_nodes():
    try:
        payload = cluster_service.nodes(refresh=_truthy(request.args.get('refresh', '')))
    except Exception as exc:  # noqa: BLE001
        return _handle(exc)
    return ok(payload)


@bp.route('/applications', methods=['GET'])
def cluster_applications():
    try:
        payload = cluster_service.applications(
            limit=request.args.get('limit', default=cluster_service.DEFAULT_APPLICATIONS),
            state=request.args.get('state', default='all'),
            refresh=_truthy(request.args.get('refresh', '')),
        )
    except Exception as exc:  # noqa: BLE001 - never leak a traceback
        return _handle(exc)
    return ok(payload)
