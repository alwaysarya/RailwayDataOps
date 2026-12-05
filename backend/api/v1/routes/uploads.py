"""Dataset upload endpoints."""
from flask import Blueprint, request

from backend.api.v1.responses import fail, ok
from backend.api.v1.serializers import public_dataset
from backend.services import dataset_service
from backend.services.dataset_service import DatasetError

bp = Blueprint('uploads', __name__, url_prefix='/api/v1/uploads')


@bp.route('', methods=['POST'])
def upload_file():
    """Upload, validate, store and analyse a CSV dataset."""
    file = request.files.get('file')
    try:
        dataset = dataset_service.create_dataset(file)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    except Exception as exc:  # noqa: BLE001
        return fail(f'Upload failed: {exc}', 500)
    return ok({'dataset': public_dataset(dataset)}, 201)
