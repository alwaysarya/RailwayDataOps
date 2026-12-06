"""Data lineage and processing history endpoints (Feature 04)."""
from flask import Blueprint, Response, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.services import lineage_service
from backend.services.dataset_service import DatasetError
from backend.services.lineage_service import LineageError

bp = Blueprint('lineage', __name__, url_prefix='/api/v1')


def _handle(exc):
    if isinstance(exc, (LineageError, DatasetError)):
        return fail(exc.message, exc.status_code)
    return internal_error('Lineage request failed')


@bp.route('/lineage/meta', methods=['GET'])
def lineage_meta():
    return ok(lineage_service.lineage_meta())


@bp.route('/datasets/<dataset_id>/lineage', methods=['GET'])
def dataset_lineage(dataset_id):
    try:
        lineage = lineage_service.get_lineage(dataset_id)
    except (LineageError, DatasetError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001 - never leak a traceback
        return _handle(exc)
    return ok({'lineage': lineage})


@bp.route('/datasets/<dataset_id>/lineage/history', methods=['GET'])
def dataset_history(dataset_id):
    try:
        limit = int(request.args.get('limit') or lineage_service.DEFAULT_HISTORY_LIMIT)
    except (TypeError, ValueError):
        return fail('limit must be an integer.', 400)
    try:
        history = lineage_service.get_history(
            dataset_id, limit=limit, category=request.args.get('category')
        )
    except (LineageError, DatasetError) as exc:
        return _handle(exc)
    return ok(history)


@bp.route('/lineage/history', methods=['GET'])
def global_history():
    try:
        limit = int(request.args.get('limit') or lineage_service.DEFAULT_HISTORY_LIMIT)
    except (TypeError, ValueError):
        return fail('limit must be an integer.', 400)
    try:
        history = lineage_service.global_history(
            limit=limit,
            category=request.args.get('category'),
            dataset_id=request.args.get('dataset_id') or None,
        )
    except (LineageError, DatasetError) as exc:
        return _handle(exc)
    return ok(history)


@bp.route('/datasets/<dataset_id>/lineage/export', methods=['GET'])
def export_lineage(dataset_id):
    fmt = (request.args.get('format') or 'json').strip().lower()
    try:
        content, mimetype, filename = lineage_service.export_lineage(dataset_id, fmt)
    except (LineageError, DatasetError) as exc:
        return _handle(exc)
    except Exception as exc:  # noqa: BLE001
        return _handle(exc)
    return Response(
        content,
        mimetype=mimetype,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )
