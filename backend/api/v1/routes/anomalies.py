"""AI-powered anomaly detection endpoints (Feature 03)."""
from flask import Blueprint, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.services import anomaly_service
from backend.services.anomaly_service import AnomalyError
from backend.services.dataset_service import DatasetError

bp = Blueprint('anomalies', __name__, url_prefix='/api/v1')

VALID_SOURCES = {'original', 'cleaned'}


def _handle(exc):
    if isinstance(exc, (AnomalyError, DatasetError)):
        return fail(exc.message, exc.status_code)
    return internal_error('Anomaly detection failed')


@bp.route('/anomalies/meta', methods=['GET'])
def anomaly_meta():
    return ok(anomaly_service.anomaly_meta())


@bp.route('/datasets/<dataset_id>/anomalies', methods=['GET'])
def detect(dataset_id):
    source = (request.args.get('source') or 'original').strip().lower()
    if source not in VALID_SOURCES:
        return fail("Invalid source. Use 'original' or 'cleaned'.", 400)
    method = (request.args.get('method') or anomaly_service.DEFAULT_METHOD).strip().lower()
    if method not in anomaly_service.METHODS:
        return fail(
            f"Invalid method. Use one of: {', '.join(anomaly_service.METHODS)}.", 400
        )
    sensitivity = (
        request.args.get('sensitivity') or anomaly_service.DEFAULT_SENSITIVITY
    ).strip().lower()
    if sensitivity not in anomaly_service.SENSITIVITIES:
        return fail(
            f"Invalid sensitivity. Use one of: {', '.join(anomaly_service.SENSITIVITIES)}.",
            400,
        )
    refresh = (request.args.get('refresh') or '').strip().lower() in ('1', 'true', 'yes', 'on')
    try:
        result = anomaly_service.get_anomalies(
            dataset_id,
            source=source,
            method=method,
            sensitivity=sensitivity,
            refresh=refresh,
        )
    except (AnomalyError, DatasetError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001 - never leak a traceback
        return _handle(exc)
    return ok({'anomalies': result})


@bp.route('/datasets/<dataset_id>/anomalies/history', methods=['GET'])
def history(dataset_id):
    try:
        limit = int(request.args.get('limit') or 20)
    except (TypeError, ValueError):
        return fail('limit must be an integer.', 400)
    try:
        runs = anomaly_service.list_runs(dataset_id, limit=limit)
    except (AnomalyError, DatasetError) as exc:
        return _handle(exc)
    return ok({'runs': runs, 'count': len(runs)})
