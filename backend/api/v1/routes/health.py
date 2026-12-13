"""Health, readiness and liveness endpoints.

The HTTP layer only adapts :mod:`backend.services.health_service`; all checks
run against real dependencies (SQLite and the storage directories).
"""
from flask import Blueprint, Response, jsonify

from backend.core import metrics
from backend.services import health_service

bp = Blueprint('health', __name__)


@bp.route('/health', methods=['GET'])
def health_check():
    """Basic health check including a real database probe."""
    payload = health_service.health_status()
    return jsonify({key: value for key, value in payload.items() if key != 'ok'}), (
        200 if payload['ok'] else 503
    )


@bp.route('/ready', methods=['GET'])
def readiness_check():
    """Readiness check: database and storage must both be usable."""
    payload = health_service.readiness_status()
    return jsonify({key: value for key, value in payload.items() if key != 'ok'}), (
        200 if payload['ok'] else 503
    )


@bp.route('/metrics', methods=['GET'])
def prometheus_metrics():
    """Prometheus text exposition of low-cardinality in-process counters.

    The payload deliberately contains no dataset IDs, user IDs or request IDs.
    Restrict this endpoint at the reverse proxy if the counters must not be
    public on a given deployment.
    """
    return Response(metrics.render(), mimetype='text/plain; version=0.0.4')


@bp.route('/live', methods=['GET'])
def liveness_check():
    """Liveness check: the process is up and serving requests."""
    payload = health_service.liveness_status()
    return jsonify({key: value for key, value in payload.items() if key != 'ok'}), 200
