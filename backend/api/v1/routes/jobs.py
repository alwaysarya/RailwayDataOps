"""Processing job endpoints."""
from pathlib import Path

from flask import Blueprint, request

from backend.api.v1.downloads import sanitized_csv_response
from backend.api.v1.responses import fail, internal_error, ok
from backend.api.v1.serializers import public_job
from backend.services import job_service
from backend.services.job_service import JobError

bp = Blueprint('jobs', __name__, url_prefix='/api/v1/jobs')


@bp.route('', methods=['POST'])
def start_job():
    payload = request.get_json(silent=True) or {}
    dataset_id = payload.get('dataset_id')
    mode = payload.get('mode', 'local')
    config = payload.get('config') or {}
    if not dataset_id:
        return fail('dataset_id is required.', 400)
    try:
        job = job_service.create_job(dataset_id, mode=mode, config=config, background=True)
    except JobError as exc:
        return fail(exc.message, exc.status_code)
    except Exception:  # noqa: BLE001
        return internal_error('Could not start the processing job')
    return ok({'job': public_job(job)}, 201)


@bp.route('', methods=['GET'])
def list_jobs():
    try:
        limit = request.args.get('limit', default=100, type=int)
        limit = max(1, min(limit or 100, 200))
        offset = max(0, request.args.get('offset', default=0, type=int) or 0)
        jobs = job_service.list_jobs(
            dataset_id=request.args.get('dataset_id') or None,
            status=request.args.get('status') or None,
            limit=limit,
            offset=offset,
        )
    except JobError as exc:
        return fail(exc.message, exc.status_code)
    return ok({'jobs': [public_job(j) for j in jobs], 'count': len(jobs)})


@bp.route('/<job_id>', methods=['GET'])
def get_job(job_id):
    try:
        job = job_service.get_job(job_id)
    except JobError as exc:
        return fail(exc.message, exc.status_code)
    return ok({'job': public_job(job)})


@bp.route('/<job_id>/cancel', methods=['POST'])
def cancel_job(job_id):
    try:
        job = job_service.cancel_job(job_id)
    except JobError as exc:
        return fail(exc.message, exc.status_code)
    except Exception:  # noqa: BLE001
        return internal_error('Could not cancel the processing job')
    return ok({'job': public_job(job)})


@bp.route('/<job_id>/output', methods=['GET'])
def download_output(job_id):
    try:
        job = job_service.get_job(job_id)
    except JobError as exc:
        return fail(exc.message, exc.status_code)
    output = job.get('output_path')
    if job.get('status') != 'completed':
        return fail('Job is not completed.', 409)
    if not output or not Path(output).exists():
        return fail('Output file not found.', 404)
    return sanitized_csv_response(output, f'{job_id}_cleaned.csv')
