"""Report generation and export (CSV, JSON, PDF).

Reports are built from real dataset metadata and completed job results, written
to ``artifacts/reports`` and recorded in the database so download links always
point to files that actually exist.
"""
import csv
import json
import uuid
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.core import database, tenancy
from backend.core.config import BaseConfig
from backend.core.csv_safety import sanitize_spreadsheet_row
from backend.services import dataset_service, job_service
from backend.services.dataset_service import DatasetError

VALID_FORMATS = {'csv', 'json', 'pdf'}


class ReportError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def build_report_data(dataset_id: str, job_id: Optional[str] = None,
                      report_type: str = 'quality') -> Dict[str, Any]:
    dataset = dataset_service.get_dataset(dataset_id, include_quality=True)
    quality = dataset.get('quality') or {}

    job = None
    if job_id:
        job = job_service.get_job(job_id)
    else:
        jobs = job_service.list_jobs(dataset_id=dataset_id, status='completed', limit=1)
        job = jobs[0] if jobs else None

    summary = job.get('summary', {}) if job else {}
    return {
        'report_type': report_type,
        'generated_at': _now(),
        'dataset': {
            'id': dataset['id'],
            'name': dataset.get('name'),
            'original_filename': dataset.get('original_filename'),
            'rows': dataset.get('row_count'),
            'columns': dataset.get('column_count'),
            'file_size': dataset.get('file_size'),
            'created_at': dataset.get('created_at'),
            'quality_score': dataset.get('quality_score'),
            'completeness': dataset.get('completeness'),
        },
        'quality': {
            'missing_values': quality.get('missing_values', dataset.get('missing_values')),
            'duplicate_records': quality.get('duplicate_records', dataset.get('duplicate_count')),
            'invalid_dates': quality.get('invalid_dates', dataset.get('invalid_dates')),
            'invalid_numeric': quality.get('invalid_numeric', dataset.get('invalid_numeric')),
            'invalid_categorical': quality.get('invalid_categorical'),
            'missing_per_column': quality.get('missing_per_column', {}),
        },
        'processing': {
            'job_id': job.get('id') if job else None,
            'mode': (job.get('execution_mode') or job.get('mode')) if job else None,
            'requested_mode': job.get('mode') if job else None,
            'status': job.get('status') if job else None,
            'duration_seconds': job.get('duration_seconds') if job else None,
            'hadoop_app_id': job.get('hadoop_app_id') if job else None,
            'original_records': summary.get('original_records'),
            'cleaned_records': summary.get('cleaned_records'),
            'duplicates_removed': summary.get('duplicates_removed'),
            'missing_values_handled': summary.get('missing_values_handled'),
            'invalid_records': (
                (summary.get('invalid_dates') or 0) + (summary.get('invalid_numeric') or 0)
            ),
            'quarantined_records': summary.get('quarantined_records'),
            'operations_applied': summary.get('operations_applied', []),
        },
    }


def _write_csv(path: Path, data: Dict[str, Any]) -> None:
    rows = [
        ('Report Type', data['report_type']),
        ('Generated At', data['generated_at']),
        ('Dataset ID', data['dataset']['id']),
        ('Dataset Name', data['dataset']['name']),
        ('Original Filename', data['dataset']['original_filename']),
        ('Rows', data['dataset']['rows']),
        ('Columns', data['dataset']['columns']),
        ('Quality Score', data['dataset']['quality_score']),
        ('Completeness %', data['dataset']['completeness']),
        ('Missing Values', data['quality']['missing_values']),
        ('Duplicate Records', data['quality']['duplicate_records']),
        ('Invalid Dates', data['quality']['invalid_dates']),
        ('Invalid Numeric', data['quality']['invalid_numeric']),
        ('Job ID', data['processing']['job_id']),
        ('Mode', data['processing']['mode']),
        ('Status', data['processing']['status']),
        ('Duration (s)', data['processing']['duration_seconds']),
        ('Original Records', data['processing']['original_records']),
        ('Cleaned Records', data['processing']['cleaned_records']),
        ('Duplicates Removed', data['processing']['duplicates_removed']),
        ('Operations', '; '.join(data['processing']['operations_applied'] or [])),
    ]
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        writer = csv.writer(fh)
        writer.writerow(['Metric', 'Value'])
        # Dataset names and original filenames are user-controlled; neutralise
        # them so the report cannot execute a spreadsheet formula.
        for row in rows:
            writer.writerow(sanitize_spreadsheet_row(row))


def _write_pdf(path: Path, data: Dict[str, Any]) -> None:
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
    except Exception as exc:  # noqa: BLE001
        raise ReportError(f'PDF generation is unavailable (reportlab missing): {exc}', 500)

    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    y = height - 60
    c.setFont('Helvetica-Bold', 18)
    c.drawString(50, y, 'RailGuard Data Quality Report')
    y -= 30
    c.setFont('Helvetica', 10)

    def line(text):
        nonlocal y
        if y < 60:
            c.showPage()
            c.setFont('Helvetica', 10)
            y = height - 60
        c.drawString(50, y, str(text)[:110])
        y -= 16

    line(f"Report type: {data['report_type']}")
    line(f"Generated: {data['generated_at']}")
    line('')
    c.setFont('Helvetica-Bold', 12)
    line('Dataset')
    c.setFont('Helvetica', 10)
    ds = data['dataset']
    for k in ('name', 'original_filename', 'rows', 'columns', 'quality_score', 'completeness'):
        line(f'{k}: {ds.get(k)}')
    line('')
    c.setFont('Helvetica-Bold', 12)
    line('Data Quality')
    c.setFont('Helvetica', 10)
    for k, v in data['quality'].items():
        if k == 'missing_per_column':
            continue
        line(f'{k}: {v}')
    line('')
    c.setFont('Helvetica-Bold', 12)
    line('Processing')
    c.setFont('Helvetica', 10)
    for k, v in data['processing'].items():
        if isinstance(v, list):
            v = '; '.join(v)
        line(f'{k}: {v}')
    c.showPage()
    c.save()


def generate_report(dataset_id: str, job_id: Optional[str] = None,
                    report_type: str = 'quality', fmt: str = 'json') -> Dict[str, Any]:
    fmt = (fmt or 'json').lower()
    if fmt not in VALID_FORMATS:
        raise ReportError("Format must be one of: csv, json, pdf.")
    try:
        dataset_service.get_dataset(dataset_id, include_quality=False)
    except DatasetError as exc:
        raise ReportError(exc.message, exc.status_code)

    data = build_report_data(dataset_id, job_id, report_type)
    BaseConfig.ensure_dirs()
    report_id = uuid.uuid4().hex
    path = Path(BaseConfig.OUTPUT_DIR) / f'report_{report_id}.{fmt}'

    if fmt == 'json':
        path.write_text(json.dumps(data, indent=2, default=str), encoding='utf-8')
    elif fmt == 'csv':
        _write_csv(path, data)
    elif fmt == 'pdf':
        _write_pdf(path, data)

    record = {
        'id': report_id,
        'dataset_id': dataset_id,
        'job_id': data['processing']['job_id'],
        'report_type': report_type,
        'format': fmt,
        'path': str(path),
        'summary_json': data,
        'created_at': _now(),
    }
    database.insert_json_row('reports', record)
    return get_report(report_id)


def get_report(report_id: str) -> Dict[str, Any]:
    record = database.query_one('SELECT * FROM reports WHERE id = ?', (report_id,))
    if not record:
        raise ReportError('Report not found', 404)
    try:
        dataset_service.assert_dataset_access(record.get('dataset_id'))
    except DatasetError:
        # Same response as a missing report; never reveal existence.
        raise ReportError('Report not found', 404) from None
    out = dict(record)
    out['summary'] = database.json_load(record.get('summary_json'), {})
    out.pop('summary_json', None)
    return out


def list_reports(dataset_id: Optional[str] = None, limit: Optional[int] = None,
                 offset: int = 0) -> List[Dict[str, Any]]:
    scope_sql, scope_params = tenancy.dataset_scope_clause('dataset_id')
    paging = ''
    paging_params: List[Any] = []
    if limit is not None:
        paging = ' LIMIT ? OFFSET ?'
        paging_params = [max(0, int(limit)), max(0, int(offset or 0))]
    if dataset_id:
        try:
            dataset_service.assert_dataset_access(dataset_id)
        except DatasetError:
            raise ReportError('Dataset not found', 404) from None
        rows = database.query_all(
            # Fragments are fixed literals/whitelisted column names, values are bound.
            'SELECT * FROM reports WHERE dataset_id = ?' + scope_sql  # nosec B608
            + ' ORDER BY created_at DESC' + paging,
            [dataset_id, *scope_params, *paging_params],
        )
    else:
        rows = database.query_all(
            'SELECT * FROM reports WHERE 1=1' + scope_sql  # nosec B608
            + ' ORDER BY created_at DESC' + paging,
            [*scope_params, *paging_params],
        )
    result = []
    for r in rows:
        out = dict(r)
        out['summary'] = database.json_load(r.get('summary_json'), {})
        out.pop('summary_json', None)
        result.append(out)
    return result
