"""Health check endpoints for the Railway Data Quality System API."""
from flask import Blueprint, jsonify

from backend.core import database

bp = Blueprint('health', __name__)


@bp.route('/health', methods=['GET'])
def health_check():
    """Basic health check including a real database probe."""
    db_ok = True
    try:
        database.query_one('SELECT 1 AS ok')
    except Exception:  # noqa: BLE001
        db_ok = False
    status = 'healthy' if db_ok else 'degraded'
    code = 200 if db_ok else 503
    return jsonify({
        'status': status,
        'service': 'railway-data-quality-system',
        'version': '1.0.0',
        'database': 'ok' if db_ok else 'error',
    }), code


@bp.route('/ready', methods=['GET'])
def readiness_check():
    return jsonify({'status': 'ready', 'service': 'railway-data-quality-system'})


@bp.route('/live', methods=['GET'])
def liveness_check():
    return jsonify({'status': 'alive', 'service': 'railway-data-quality-system'})
