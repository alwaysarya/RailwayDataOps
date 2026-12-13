"""Report endpoints."""
from pathlib import Path

from flask import Blueprint, request, send_file

from backend.api.v1.responses import fail, internal_error, ok
from backend.api.v1.serializers import public_report
from backend.services import report_service
from backend.services.report_service import ReportError

bp = Blueprint('reports', __name__, url_prefix='/api/v1/reports')


@bp.route('', methods=['POST'])
def generate_report():
    payload = request.get_json(silent=True) or {}
    dataset_id = payload.get('dataset_id')
    if not dataset_id:
        return fail('dataset_id is required.', 400)
    try:
        report = report_service.generate_report(
            dataset_id,
            job_id=payload.get('job_id'),
            report_type=payload.get('report_type', 'quality'),
            fmt=payload.get('format', 'json'),
        )
    except ReportError as exc:
        return fail(exc.message, exc.status_code)
    except Exception:  # noqa: BLE001
        return internal_error('Report generation failed')
    return ok({'report': public_report(report)}, 201)


@bp.route('', methods=['GET'])
def list_reports():
    limit = request.args.get('limit', type=int)
    if limit is not None:
        limit = max(1, min(limit, 200))
    offset = max(0, request.args.get('offset', default=0, type=int) or 0)
    try:
        reports = report_service.list_reports(
            request.args.get('dataset_id') or None, limit=limit, offset=offset,
        )
    except ReportError as exc:
        return fail(exc.message, exc.status_code)
    return ok({'reports': [public_report(r) for r in reports], 'count': len(reports)})


@bp.route('/<report_id>', methods=['GET'])
def get_report(report_id):
    try:
        report = report_service.get_report(report_id)
    except ReportError as exc:
        return fail(exc.message, exc.status_code)
    return ok({'report': public_report(report)})


@bp.route('/<report_id>/download', methods=['GET'])
def download_report(report_id):
    try:
        report = report_service.get_report(report_id)
    except ReportError as exc:
        return fail(exc.message, exc.status_code)
    path = Path(report['path'])
    if not path.exists():
        return fail('Report file is missing on disk.', 404)
    return send_file(path, as_attachment=True, download_name=path.name)
