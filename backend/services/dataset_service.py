"""Dataset lifecycle service: upload, validation, storage, metadata, preview."""
import csv
import io
import os
import uuid

from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from backend.core import database, tenancy
from backend.core.config import BaseConfig
from backend.core.upload_validation import (
    UploadContentError,
    sanitize_filename,
    validate_upload_content,
)
from backend.services.quality_service import analyze_dataframe, detect_schema, refine_schema

NULL_MARKERS = {'', 'nan', 'none', 'null', 'na', 'n/a', '?'}


class DatasetError(Exception):
    """Raised for user-facing dataset problems (bad upload, missing dataset)."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def sniff_delimiter(sample: str) -> str:
    """Detect the most likely CSV delimiter from a text sample."""
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
        return dialect.delimiter
    except csv.Error:
        # Fall back to whichever delimiter appears most frequently.
        counts = {d: sample.count(d) for d in (',', ';', '\t', '|')}
        best = max(counts, key=counts.get)
        return best if counts[best] > 0 else ','


def read_csv_robust(path: Path) -> Tuple[pd.DataFrame, str, str]:
    """Read a CSV file safely.

    Returns (DataFrame, encoding, delimiter). Raises DatasetError for empty or
    unparseable files.
    """
    path = Path(path)
    if not path.exists():
        raise DatasetError('File not found', 404)
    if path.stat().st_size == 0:
        raise DatasetError('The uploaded file is empty.')

    last_error: Optional[Exception] = None
    for encoding in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            with open(path, 'r', encoding=encoding, newline='') as handle:
                sample = handle.read(65536)
            if not sample.strip():
                raise DatasetError('The uploaded file is empty.')
            delimiter = sniff_delimiter(sample)
            df = pd.read_csv(path, encoding=encoding, sep=delimiter, dtype=str,
                             keep_default_na=False, na_values=[])
            if df.shape[1] == 0 or len(df.columns) == 0:
                raise DatasetError('The CSV file has no columns.')
            # Ensure headers are not blank.
            if all(str(c).strip() == '' for c in df.columns):
                raise DatasetError('The CSV file has no header row.')
            return df, encoding, delimiter
        except DatasetError:
            raise
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except (pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
            last_error = exc
            break
        except Exception as exc:  # noqa: BLE001 - report as invalid CSV
            last_error = exc
            break

    raise DatasetError(f'Could not parse CSV file: {last_error}')


def _clean_cell(value: Any) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _serialise_preview(df: pd.DataFrame, limit: int) -> Dict[str, Any]:
    subset = df.head(limit)
    rows = []
    for _, row in subset.iterrows():
        rows.append({str(col): _clean_cell(row[col]) for col in df.columns})
    return {
        'columns': [str(c) for c in df.columns],
        'rows': rows,
        'preview_rows': len(rows),
        'total_rows': int(len(df)),
    }


def _resolve_owner(owner_id: Optional[str]) -> Optional[str]:
    """Return the immutable owner for a new dataset.

    API uploads always inherit the authenticated user's immutable ID. An
    explicit ``owner_id`` is only honoured for trusted in-process callers
    (imports, migrations and tests).
    """
    if owner_id is not None:
        return str(owner_id).strip() or None
    identity = tenancy.current_identity()
    if identity.is_system:
        return None
    return identity.user_id or None


def create_dataset(file_storage, owner_id: Optional[str] = None) -> Dict[str, Any]:
    """Validate, store and analyse an uploaded CSV file."""
    if file_storage is None or not getattr(file_storage, 'filename', ''):
        raise DatasetError('No file was provided.')

    try:
        original = sanitize_filename(file_storage.filename)
    except UploadContentError as exc:
        raise DatasetError(exc.message) from exc

    ext = Path(original).suffix.lower().lstrip('.')
    if ext not in BaseConfig.ALLOWED_EXTENSIONS:
        raise DatasetError('Unsupported file type. Only .csv files are allowed.')

    data = file_storage.read()
    if not data or len(data) == 0:
        raise DatasetError('The uploaded file is empty.')
    if len(data) > BaseConfig.MAX_CONTENT_LENGTH:
        raise DatasetError('File exceeds the maximum allowed size of 50MB.', 413)

    # The extension is only a claim; verify the bytes look like text CSV before
    # storing them.
    try:
        validate_upload_content(data)
    except UploadContentError as exc:
        raise DatasetError(exc.message) from exc

    BaseConfig.ensure_dirs()
    dataset_id = uuid.uuid4().hex
    safe_name = ''.join(ch for ch in original if ch.isalnum() or ch in ('-', '_', '.')).strip('.') or 'dataset.csv'
    stored_filename = f'{dataset_id}_{safe_name}'
    raw_path = Path(BaseConfig.UPLOAD_DIR) / stored_filename
    raw_path.write_bytes(data)

    # Validate / parse; remove stored file on failure so no orphan is left.
    try:
        df, encoding, delimiter = read_csv_robust(raw_path)
    except DatasetError:
        try:
            raw_path.unlink()
        except OSError:
            pass
        raise

    if len(df.columns) < 1:
        raw_path.unlink(missing_ok=True)
        raise DatasetError('The CSV file must contain at least one column.')

    schema = refine_schema(df, detect_schema([str(c) for c in df.columns]))
    quality = analyze_dataframe(df, schema)

    created = _now()
    record = {
        'id': dataset_id,
        'name': Path(original).stem or 'dataset',
        'original_filename': original,
        'stored_filename': stored_filename,
        'raw_path': str(raw_path),
        'cleaned_path': None,
        'file_size': len(data),
        'encoding': encoding,
        'delimiter': delimiter,
        'row_count': quality['total_records'],
        'column_count': int(len(df.columns)),
        'columns_json': [str(c) for c in df.columns],
        'schema_json': schema,
        'missing_values': quality['missing_values'],
        'duplicate_count': quality['duplicate_records'],
        'invalid_dates': quality['invalid_dates'],
        'invalid_numeric': quality['invalid_numeric'],
        'quality_score': quality['quality_score'],
        'completeness': quality['completeness'],
        'status': 'uploaded',
        'quality_json': quality,
        'owner_id': _resolve_owner(owner_id),
        'created_at': created,
        'updated_at': created,
    }
    database.insert_json_row('datasets', record)
    return get_dataset(dataset_id, include_quality=True,
                       identity=tenancy.SYSTEM_IDENTITY)


def _deserialize(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not record:
        return None
    out = dict(record)
    out['columns'] = database.json_load(record.get('columns_json'), [])
    out['schema'] = database.json_load(record.get('schema_json'), {})
    quality = database.json_load(record.get('quality_json'), None)
    out['quality'] = quality
    out.pop('columns_json', None)
    out.pop('schema_json', None)
    out.pop('quality_json', None)
    return out


def get_dataset(dataset_id: str, include_quality: bool = True,
                identity: Optional[tenancy.Identity] = None) -> Dict[str, Any]:
    record = database.query_one('SELECT * FROM datasets WHERE id = ?', (dataset_id,))
    if not record:
        raise DatasetError('Dataset not found', 404)
    if not tenancy.can_access_owner(
        record.get('owner_id'), identity,
        resource='dataset', resource_id=str(dataset_id),
    ):
        # Deliberately identical to a missing row: never reveal existence.
        raise DatasetError('Dataset not found', 404)
    data = _deserialize(record)
    if not include_quality:
        data.pop('quality', None)
    return data


def assert_dataset_access(dataset_id: str,
                          identity: Optional[tenancy.Identity] = None) -> None:
    """Raise ``DatasetError('Dataset not found', 404)`` when not accessible."""
    record = database.query_one(
        'SELECT owner_id FROM datasets WHERE id = ?', (dataset_id,))
    if not record or not tenancy.can_access_owner(
        record.get('owner_id'), identity,
        resource='dataset', resource_id=str(dataset_id),
    ):
        raise DatasetError('Dataset not found', 404)


def list_datasets(search: Optional[str] = None, status: Optional[str] = None,
                  date_from: Optional[str] = None,
                  limit: Optional[int] = None,
                  offset: int = 0) -> List[Dict[str, Any]]:
    sql = 'SELECT * FROM datasets WHERE 1=1'
    params: List[Any] = []
    owner_sql, owner_params = tenancy.filter_clause('owner_id')
    sql += owner_sql
    params.extend(owner_params)
    if search:
        sql += ' AND (name LIKE ? OR original_filename LIKE ?)'
        like = f'%{search}%'
        params.extend([like, like])
    if status and status != 'all':
        sql += ' AND status = ?'
        params.append(status)
    if date_from:
        sql += ' AND created_at >= ?'
        params.append(date_from)
    sql += ' ORDER BY created_at DESC'
    if limit is not None:
        sql += ' LIMIT ? OFFSET ?'
        params.extend([max(0, int(limit)), max(0, int(offset or 0))])
    elif offset:
        # SQLite/PostgreSQL both accept a large LIMIT for offset-only paging.
        sql += ' LIMIT -1 OFFSET ?' if database.get_adapter().dialect.name == 'sqlite' \
            else ' LIMIT ALL OFFSET ?'
        params.append(max(0, int(offset)))
    rows = database.query_all(sql, params)
    result = []
    for row in rows:
        d = _deserialize(row)
        d.pop('quality', None)  # keep list payload light
        result.append(d)
    return result


def delete_dataset(dataset_id: str) -> None:
    record = get_dataset(dataset_id, include_quality=False)
    for key in ('raw_path', 'cleaned_path'):
        p = record.get(key)
        if p and Path(p).exists():
            try:
                Path(p).unlink()
            except OSError:
                pass
    # Quarantine file if present.
    q = Path(BaseConfig.QUARANTINE_DIR) / f'{dataset_id}_quarantine.csv'
    if q.exists():
        q.unlink(missing_ok=True)
    # Generated report files belong to the dataset; remove them from disk too so
    # deleting a dataset does not leave orphaned artefacts behind.
    for report in database.query_all('SELECT path FROM reports WHERE dataset_id = ?', (dataset_id,)):
        report_path = report.get('path')
        if report_path:
            try:
                Path(report_path).unlink(missing_ok=True)
            except OSError:
                pass
    database.execute('DELETE FROM reports WHERE dataset_id = ?', (dataset_id,))
    database.execute('DELETE FROM jobs WHERE dataset_id = ?', (dataset_id,))
    database.execute('DELETE FROM dataset_profiles WHERE dataset_id = ?', (dataset_id,))
    database.execute('DELETE FROM rule_evaluations WHERE dataset_id = ?', (dataset_id,))
    database.execute('DELETE FROM anomaly_runs WHERE dataset_id = ?', (dataset_id,))
    database.execute('DELETE FROM datasets WHERE id = ?', (dataset_id,))


def preview(dataset_id: str, limit: int = 50, source: str = 'original') -> Dict[str, Any]:
    record = get_dataset(dataset_id, include_quality=False)
    path = record.get('cleaned_path') if source == 'cleaned' else record.get('raw_path')
    if source == 'cleaned' and not path:
        raise DatasetError('No cleaned data is available for this dataset yet.', 404)
    df, _, _ = read_csv_robust(Path(path))
    data = _serialise_preview(df, max(1, min(limit, 500)))
    data['source'] = source
    data['dataset_id'] = dataset_id
    return data


def set_cleaned_path(dataset_id: str, cleaned_path: str, status: str = 'completed') -> None:
    database.update_json_row('datasets', dataset_id, {
        'cleaned_path': cleaned_path,
        'status': status,
        'updated_at': _now(),
    })


def set_status(dataset_id: str, status: str) -> None:
    database.update_json_row('datasets', dataset_id, {'status': status, 'updated_at': _now()})


def storage_stats() -> Dict[str, Any]:
    def _dir_size(p: Path) -> int:
        total = 0
        for root, _, files in os.walk(p):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
        return total

    return {
        'raw_bytes': _dir_size(Path(BaseConfig.UPLOAD_DIR)),
        'processed_bytes': _dir_size(Path(BaseConfig.PROCESSED_DIR)),
        'quarantine_bytes': _dir_size(Path(BaseConfig.QUARANTINE_DIR)),
        'reports_bytes': _dir_size(Path(BaseConfig.OUTPUT_DIR)),
    }
