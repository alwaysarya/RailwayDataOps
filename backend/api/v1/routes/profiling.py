"""Dataset profiling endpoints (Feature 01 — Intelligent Data Profiling)."""
from flask import Blueprint, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.services import profiling_service
from backend.services.dataset_service import DatasetError

bp = Blueprint('profiling', __name__, url_prefix='/api/v1/datasets')

VALID_SOURCES = {'original', 'cleaned'}


@bp.route('/<dataset_id>/profile', methods=['GET'])
def dataset_profile(dataset_id):
    source = (request.args.get('source') or 'original').strip().lower()
    if source not in VALID_SOURCES:
        return fail("Invalid source. Use 'original' or 'cleaned'.", 400)
    refresh = (request.args.get('refresh') or '').strip().lower() in ('1', 'true', 'yes', 'on')
    try:
        profile = profiling_service.get_profile(dataset_id, source=source, refresh=refresh)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    except Exception:  # noqa: BLE001 - never leak a traceback to the client
        return internal_error('Could not build the dataset profile')
    return ok({'profile': profile})
