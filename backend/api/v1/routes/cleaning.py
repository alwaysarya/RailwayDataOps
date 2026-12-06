"""Cleaning endpoints: preview the effect of cleaning without persisting."""
from pathlib import Path

from flask import Blueprint, request

from backend.api.v1.responses import fail, internal_error, ok
from backend.services import dataset_service
from backend.services.cleaning_service import clean_dataframe
from backend.services.dataset_service import DatasetError, read_csv_robust
from backend.services.quality_service import detect_schema

bp = Blueprint('cleaning', __name__, url_prefix='/api/v1/cleaning')


@bp.route('/preview', methods=['POST'])
def preview_cleaning():
    payload = request.get_json(silent=True) or {}
    dataset_id = payload.get('dataset_id')
    if not dataset_id:
        return fail('dataset_id is required.', 400)
    try:
        dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
        df, _, _ = read_csv_robust(Path(dataset['raw_path']))
        schema = dataset.get('schema') or detect_schema([str(c) for c in df.columns])
        cleaned, quarantine, summary = clean_dataframe(df, schema, payload.get('config') or {}, dataset_id)
    except DatasetError as exc:
        return fail(exc.message, exc.status_code)
    except Exception:  # noqa: BLE001
        return internal_error('Cleaning preview failed')

    return ok({
        'summary': summary,
        'preview': cleaned.head(50).fillna('').to_dict(orient='records'),
        'columns': [str(c) for c in cleaned.columns],
        'quarantine_count': int(len(quarantine)),
    })
