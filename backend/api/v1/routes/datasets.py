"""Dataset management endpoints."""
from pathlib import Path

from flask import Blueprint, request, send_file

from backend.api.v1.downloads import sanitized_csv_response
from backend.api.v1.responses import fail, internal_error, ok
from backend.api.v1.serializers import public_dataset
from backend.services import dataset_service
from backend.services.dataset_service import DatasetError

bp = Blueprint('datasets', __name__, url_prefix='/api/v1/datasets')


@bp.route('', methods=['GET'])
def list_datasets():
    limit = request.args.get('limit', type=int)
    if limit is not None:
        limit = max(1, min(limit, 200))
    offset = max(0, request.args.get('offset', default=0, type=int) or 0)
    try:
        datasets = dataset_service.list_datasets(
            search=request.args.get('search') or None,
            status=request.args.get('status') or None,
            date_from=request.args.get('date_from') or None,
            limit=limit,
            offset=offset,
        )
    except Exception:  # noqa: BLE001
        return internal_error('Could not list datasets')
    public = [public_dataset(d) for d in datasets]
    return ok({'datasets': public, 'count': len(public)})


@bp.route('/<dataset_id>', methods=['GET'])
def dataset_details(dataset_id):
    try:
        dataset = dataset_service.get_dataset(dataset_id, include_quality=True)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    return ok({'dataset': public_dataset(dataset)})


@bp.route('/<dataset_id>/quality', methods=['GET'])
def dataset_quality(dataset_id):
    try:
        dataset = dataset_service.get_dataset(dataset_id, include_quality=True)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    return ok({'quality': dataset.get('quality') or {}, 'dataset': {
        'id': dataset['id'], 'name': dataset.get('name'),
        'status': dataset.get('status'), 'row_count': dataset.get('row_count'),
    }})


@bp.route('/<dataset_id>/preview', methods=['GET'])
def dataset_preview(dataset_id):
    limit = request.args.get('limit', default=50, type=int)
    source = request.args.get('source', default='original')
    try:
        data = dataset_service.preview(dataset_id, limit=limit, source=source)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    return ok(data)


@bp.route('/<dataset_id>/download/original', methods=['GET'])
def download_original(dataset_id):
    try:
        dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    path = Path(dataset['raw_path'])
    if not path.exists():
        return fail('Original file is missing on disk.', 404)
    return send_file(path, as_attachment=True,
                     download_name=dataset.get('original_filename') or path.name)


@bp.route('/<dataset_id>/download/cleaned', methods=['GET'])
def download_cleaned(dataset_id):
    try:
        dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    cleaned = dataset.get('cleaned_path')
    if not cleaned or not Path(cleaned).exists():
        return fail('No cleaned data is available for this dataset yet.', 404)
    name = f"{dataset.get('name', 'dataset')}_cleaned.csv"
    return sanitized_csv_response(cleaned, name)


@bp.route('/<dataset_id>', methods=['DELETE'])
def delete_dataset(dataset_id):
    try:
        dataset_service.delete_dataset(dataset_id)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    except Exception:  # noqa: BLE001
        return internal_error('Could not delete the dataset')
    return ok({'deleted': dataset_id})
