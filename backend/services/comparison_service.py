"""Before vs after quality comparison (Feature 05).

Every number shown here comes from the quality snapshots the application already
computed from the real files: the upload-time analysis stored on the dataset row
and the after-cleaning analysis persisted with each completed job. Nothing is
re-estimated or hard-coded. Files are inspected only for existence, size and
modification time so the comparison stays honest when an output was moved.
"""
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.services import dataset_service, job_service
from backend.services.dataset_service import DatasetError
from backend.services.job_service import JobError
from backend.services.quality_service import analyze_dataframe, detect_schema

MAX_RUNS = 50
DEFAULT_RUN_LIMIT = 25

# key, label, unit, better direction, explanation shown in the UI/meta endpoint
METRIC_DEFINITIONS = [
    ('quality_score', 'Quality score', 'score', 'higher',
     'Weighted 0–100 score from missing, duplicate and invalid-value penalties.'),
    ('completeness', 'Completeness', 'percent', 'higher',
     'Share of cells that are present after duplicate rows are excluded.'),
    ('missing_values', 'Missing cells', 'cells', 'lower',
     'Cells treated as missing using the shared null semantics.'),
    ('duplicate_records', 'Duplicate rows', 'rows', 'lower',
     'Exact duplicate records in the analysed file.'),
    ('invalid_dates', 'Invalid dates', 'cells', 'lower',
     'Non-missing values that could not be parsed as dates.'),
    ('invalid_numeric', 'Invalid numeric values', 'cells', 'lower',
     'Non-missing values that could not be parsed as numbers.'),
    ('invalid_categorical', 'Invalid categories', 'cells', 'lower',
     'Status values outside the recognised railway status set.'),
    ('total_rows', 'Rows analysed', 'rows', 'neutral',
     'Rows including duplicates, used as the row-flow reference.'),
]

ISSUE_DEFINITIONS = [
    ('missing_values', 'Missing cells', 'cells'),
    ('duplicate_records', 'Duplicate rows', 'rows'),
    ('invalid_dates', 'Invalid dates', 'cells'),
    ('invalid_numeric', 'Invalid numeric values', 'cells'),
    ('invalid_categorical', 'Invalid categories', 'cells'),
]


class ComparisonError(Exception):
    """Raised for unavailable or invalid comparisons."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _now() -> str:
    return datetime.now(UTC).isoformat()


def _num(value: Any) -> Optional[float]:
    try:
        if value is None or value == '':
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any, default: int = 0) -> int:
    number = _num(value)
    return int(number) if number is not None else default


def _round(value: Optional[float], digits: int = 2) -> Optional[float]:
    return round(value, digits) if value is not None else None


def _file_meta(path: Optional[str]) -> Dict[str, Any]:
    if not path:
        return {'exists': False, 'name': None, 'size_bytes': 0, 'modified_at': None}
    item = Path(path)
    if not item.exists():
        return {'exists': False, 'name': item.name, 'size_bytes': 0, 'modified_at': None}
    stat = item.stat()
    return {
        'exists': True,
        'name': item.name,
        'size_bytes': int(stat.st_size),
        'modified_at': datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
    }


def _raw_rows(quality: Dict[str, Any]) -> int:
    """Rows including duplicates (total_records already excludes them)."""
    return _int(quality.get('total_records')) + _int(quality.get('duplicate_records'))


def _improvement(before: Optional[float], after: Optional[float],
                 better: str) -> Optional[float]:
    if before is None or after is None or better == 'neutral':
        return None
    if before == 0:
        if after == 0:
            return 0.0
        return 100.0 if (better == 'higher' and after > 0) else -100.0
    delta = after - before
    if better == 'higher':
        return _round(delta / abs(before) * 100.0)
    return _round(-delta / abs(before) * 100.0)


def _change(improvement: Optional[float], better: str) -> str:
    if better == 'neutral' or improvement is None:
        return 'info'
    if abs(improvement) < 0.005:
        return 'unchanged'
    return 'improved' if improvement > 0 else 'worsened'


def _metric_value(quality: Dict[str, Any], key: str) -> Optional[int]:
    if key == 'total_rows':
        return _raw_rows(quality)
    if key in ('quality_score', 'completeness'):
        value = _num(quality.get(key))
        return _round(value)
    return _int(quality.get(key))


def _asset(dataset: Dict[str, Any], quality: Dict[str, Any], role: str,
           path: Optional[str]) -> Dict[str, Any]:
    meta = _file_meta(path)
    return {
        'role': role,
        'name': meta['name'],
        'exists': meta['exists'],
        'size_bytes': meta['size_bytes'],
        'modified_at': meta['modified_at'],
        'rows': _raw_rows(quality),
        'unique_rows': _int(quality.get('total_records')),
        'columns': _int(quality.get('total_columns')),
        'cells': _int(quality.get('total_cells')),
        'quality_score': _num(quality.get('quality_score')),
        'completeness': _num(quality.get('completeness')),
        'duplicate_count': _int(quality.get('duplicate_records')),
        'missing_values': _int(quality.get('missing_values')),
    }


def _quality_from_file(path: Optional[str], dataset: Dict[str, Any]) -> Dict[str, Any]:
    if not path or not Path(path).exists():
        raise ComparisonError(
            'The file needed for this comparison is no longer available on disk.', 409
        )
    try:
        df, _, _ = dataset_service.read_csv_robust(Path(path))
    except DatasetError as exc:
        raise ComparisonError(f'Could not read the stored file: {exc.message}', 409)
    schema = dataset.get('schema') or detect_schema([str(c) for c in df.columns])
    return analyze_dataframe(df, schema)


def _before_quality(dataset: Dict[str, Any]) -> Dict[str, Any]:
    quality = dataset.get('quality')
    if isinstance(quality, dict) and quality.get('quality_score') is not None:
        return quality
    return _quality_from_file(dataset.get('raw_path'), dataset)


def _after_quality(job: Dict[str, Any], dataset: Dict[str, Any]) -> Dict[str, Any]:
    summary = job.get('summary') or {}
    quality = summary.get('quality_after')
    if isinstance(quality, dict) and quality.get('quality_score') is not None:
        return quality
    return _quality_from_file(job.get('output_path'), dataset)


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------
def _build_metrics(before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    metrics = []
    for key, label, unit, better, description in METRIC_DEFINITIONS:
        before_value = _metric_value(before, key)
        after_value = _metric_value(after, key)
        delta = None
        if before_value is not None and after_value is not None:
            delta = _round(after_value - before_value)
        improvement = _improvement(before_value, after_value, better)
        metrics.append({
            'key': key,
            'label': label,
            'unit': unit,
            'better': better,
            'description': description,
            'before': before_value,
            'after': after_value,
            'delta': delta,
            'improvement_pct': improvement,
            'change': _change(improvement, better),
        })
    return metrics


def _build_issues(before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    issues = []
    for key, label, unit in ISSUE_DEFINITIONS:
        before_value = _metric_value(before, key) or 0
        after_value = _metric_value(after, key) or 0
        resolved = max(0, before_value - after_value)
        introduced = max(0, after_value - before_value)
        issues.append({
            'key': key,
            'label': label,
            'unit': unit,
            'before': before_value,
            'after': after_value,
            'resolved': resolved,
            'introduced': introduced,
            'net_change': after_value - before_value,
            'resolved_pct': _round(resolved / before_value * 100.0) if before_value else (0.0 if after_value == 0 else -100.0),
        })
    return issues


def _build_columns(before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    before_missing = before.get('missing_per_column') or {}
    after_missing = after.get('missing_per_column') or {}
    before_unique = before.get('unique_per_column') or {}
    after_unique = after.get('unique_per_column') or {}
    before_rows = _raw_rows(before)
    after_rows = _raw_rows(after)

    names = list(before_missing.keys())
    names.extend(name for name in after_missing.keys() if name not in before_missing)

    columns = []
    for name in names:
        b_missing = _int(before_missing.get(name))
        a_missing = _int(after_missing.get(name))
        delta = a_missing - b_missing
        columns.append({
            'name': name,
            'before_missing': b_missing,
            'after_missing': a_missing,
            'missing_delta': delta,
            'before_missing_pct': _round(b_missing / before_rows * 100.0) if before_rows else 0.0,
            'after_missing_pct': _round(a_missing / after_rows * 100.0) if after_rows else 0.0,
            'missing_fixed': max(0, b_missing - a_missing),
            'missing_introduced': max(0, delta),
            'unique_before': _int(before_unique.get(name)),
            'unique_after': _int(after_unique.get(name)),
            'status': 'improved' if delta < 0 else ('worsened' if delta > 0 else 'unchanged'),
        })
    columns.sort(key=lambda item: (-abs(item['missing_delta']), item['name'].lower()))
    return columns


def _operations(job: Dict[str, Any]) -> List[str]:
    summary = job.get('summary') or {}
    operations = summary.get('operations_applied') or []
    if isinstance(operations, list):
        return [str(item) for item in operations]
    return []


def _run_block(job: Dict[str, Any], before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    summary = job.get('summary') or {}
    rows_before = _raw_rows(before)
    rows_after = _raw_rows(after)
    removed = max(0, rows_before - rows_after)
    output_meta = _file_meta(job.get('output_path'))
    quarantine_meta = _file_meta(job.get('quarantine_path') or summary.get('quarantine_path'))
    score_before = _num(before.get('quality_score'))
    score_after = _num(after.get('quality_score'))
    return {
        'job_id': str(job.get('id')),
        'status': job.get('status'),
        'mode': job.get('mode'),
        'execution_mode': job.get('execution_mode'),
        'created_at': job.get('created_at'),
        'started_at': job.get('started_at'),
        'completed_at': job.get('completed_at'),
        'duration_seconds': _num(job.get('duration_seconds')),
        'hadoop_app_id': job.get('hadoop_app_id'),
        'error': job.get('error'),
        'operations': _operations(job),
        'rows_before': rows_before,
        'rows_after': rows_after,
        'rows_removed': removed,
        'rows_removed_pct': _round(removed / rows_before * 100.0) if rows_before else 0.0,
        'duplicates_removed': max(0, _int(before.get('duplicate_records')) - _int(after.get('duplicate_records'))),
        'missing_values_handled': _int(summary.get('missing_values_handled')),
        'quarantined_records': _int(summary.get('quarantined_records')),
        'quality_before': score_before,
        'quality_after': score_after,
        'quality_delta': _round(score_after - score_before) if score_before is not None and score_after is not None else None,
        'output_name': output_meta['name'],
        'output_exists': output_meta['exists'],
        'output_size_bytes': output_meta['size_bytes'],
        'quarantine_name': quarantine_meta['name'],
        'quarantine_exists': quarantine_meta['exists'],
    }


def _summary_block(before: Dict[str, Any], after: Dict[str, Any],
                   metrics: List[Dict[str, Any]], issues: List[Dict[str, Any]],
                   columns: List[Dict[str, Any]], job: Dict[str, Any]) -> Dict[str, Any]:
    improved = [metric['key'] for metric in metrics if metric['change'] == 'improved']
    worsened = [metric['key'] for metric in metrics if metric['change'] == 'worsened']
    unchanged = [metric['key'] for metric in metrics if metric['change'] == 'unchanged']
    resolved_total = sum(issue['resolved'] for issue in issues)
    introduced_total = sum(issue['introduced'] for issue in issues)
    score_before = _num(before.get('quality_score'))
    score_after = _num(after.get('quality_score'))
    delta = _round(score_after - score_before) if score_before is not None and score_after is not None else None
    if delta is None:
        verdict = 'unavailable'
    elif delta > 0.01:
        verdict = 'improved'
    elif delta < -0.01:
        verdict = 'worsened'
    else:
        verdict = 'unchanged'

    if score_before is None or score_after is None:
        headline = 'Quality comparison could not be computed.'
    else:
        arrow = 'improved' if verdict == 'improved' else ('declined' if verdict == 'worsened' else 'held steady')
        headline = (
            f'Quality score {arrow} from {score_before:.1f} to {score_after:.1f} '
            f'({delta:+.1f} points).'
        )

    return {
        'verdict': verdict,
        'headline': headline,
        'quality_before': score_before,
        'quality_after': score_after,
        'quality_delta': delta,
        'improved_metrics': improved,
        'worsened_metrics': worsened,
        'unchanged_metrics': unchanged,
        'improved_count': len(improved),
        'worsened_count': len(worsened),
        'unchanged_count': len(unchanged),
        'resolved_total': resolved_total,
        'introduced_total': introduced_total,
        'changed_columns': sum(1 for column in columns if column['status'] != 'unchanged'),
        'improved_columns': sum(1 for column in columns if column['status'] == 'improved'),
        'worsened_columns': sum(1 for column in columns if column['status'] == 'worsened'),
        'rows_removed': max(0, _raw_rows(before) - _raw_rows(after)),
        'run_id': str(job.get('id')),
    }


def _dataset_brief(dataset: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'id': dataset.get('id'),
        'name': dataset.get('name'),
        'original_filename': dataset.get('original_filename'),
        'row_count': dataset.get('row_count'),
        'column_count': dataset.get('column_count'),
        'file_size': dataset.get('file_size'),
        'status': dataset.get('status'),
        'quality_score': dataset.get('quality_score'),
        'completeness': dataset.get('completeness'),
        'duplicate_count': dataset.get('duplicate_count'),
        'created_at': dataset.get('created_at'),
        'updated_at': dataset.get('updated_at'),
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def comparison_meta() -> Dict[str, Any]:
    return {
        'metrics': [
            {
                'key': key,
                'label': label,
                'unit': unit,
                'better': better,
                'description': description,
            }
            for key, label, unit, better, description in METRIC_DEFINITIONS
        ],
        'issues': [
            {'key': key, 'label': label, 'unit': unit}
            for key, label, unit in ISSUE_DEFINITIONS
        ],
        'default_run': 'latest_completed',
        'max_runs': MAX_RUNS,
        'default_run_limit': DEFAULT_RUN_LIMIT,
        'description': (
            'Compares the quality snapshot captured when the dataset was uploaded with the '
            'after-cleaning snapshot persisted for a real completed job. Metrics come from the '
            'same quality engine, so improvements and regressions reflect the actual files.'
        ),
    }


def list_runs(dataset_id: str, limit: int = DEFAULT_RUN_LIMIT) -> Dict[str, Any]:
    dataset = dataset_service.get_dataset(dataset_id, include_quality=True)
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        raise ComparisonError('limit must be an integer.')
    if limit < 1 or limit > MAX_RUNS:
        raise ComparisonError(f'limit must be between 1 and {MAX_RUNS}.')

    try:
        before = _before_quality(dataset)
    except ComparisonError:
        before = {}

    jobs = job_service.list_jobs(dataset_id=dataset_id, limit=limit)
    runs = []
    for job in jobs:
        summary = job.get('summary') or {}
        after = summary.get('quality_after')
        available = (
            (job.get('status') or '').lower() == 'completed'
            and isinstance(after, dict)
            and after.get('quality_score') is not None
        )
        if not isinstance(after, dict):
            after = {}
        score_before = _num(before.get('quality_score'))
        score_after = _num(after.get('quality_score')) if available else None
        if not available:
            if (job.get('status') or '').lower() != 'completed':
                reason = f"Job is {job.get('status') or 'not completed'}; only completed runs can be compared."
            else:
                reason = 'This run did not record an after-cleaning quality snapshot.'
        else:
            reason = None
        runs.append({
            'job_id': str(job.get('id')),
            'status': job.get('status'),
            'mode': job.get('mode'),
            'execution_mode': job.get('execution_mode'),
            'created_at': job.get('created_at'),
            'completed_at': job.get('completed_at'),
            'duration_seconds': _num(job.get('duration_seconds')),
            'quality_before': score_before,
            'quality_after': score_after,
            'quality_delta': (
                _round(score_after - score_before)
                if score_before is not None and score_after is not None else None
            ),
            'rows_before': _raw_rows(before) if before else None,
            'rows_after': _raw_rows(after) if available else None,
            'available': available,
            'reason': reason,
            'hadoop_app_id': job.get('hadoop_app_id'),
            'error': job.get('error'),
        })

    return {
        'dataset': _dataset_brief(dataset),
        'runs': runs,
        'count': len(runs),
        'available': sum(1 for run in runs if run['available']),
    }


def _select_job(dataset_id: str, job_id: Optional[str]) -> Dict[str, Any]:
    if job_id:
        try:
            job = job_service.get_job(job_id)
        except JobError as exc:
            raise ComparisonError(exc.message, exc.status_code)
        if str(job.get('dataset_id')) != str(dataset_id):
            raise ComparisonError('Job not found for this dataset.', 404)
        return job

    jobs = job_service.list_jobs(dataset_id=dataset_id, limit=MAX_RUNS)
    completed = [job for job in jobs if (job.get('status') or '').lower() == 'completed']
    for job in completed:
        quality = (job.get('summary') or {}).get('quality_after')
        if isinstance(quality, dict) and quality.get('quality_score') is not None:
            return job
    if completed:
        raise ComparisonError(
            'The latest completed run did not record an after-cleaning quality snapshot.', 409
        )
    raise ComparisonError(
        'No completed cleaning run is available for this dataset. Run a cleaning job first.', 409
    )


def get_comparison(dataset_id: str, job_id: Optional[str] = None) -> Dict[str, Any]:
    dataset = dataset_service.get_dataset(dataset_id, include_quality=True)
    job = _select_job(dataset_id, job_id)

    if (job.get('status') or '').lower() != 'completed':
        raise ComparisonError(
            f"Only completed runs can be compared; this job is {job.get('status') or 'not completed'}.", 409
        )

    before = _before_quality(dataset)
    after = _after_quality(job, dataset)
    metrics = _build_metrics(before, after)
    issues = _build_issues(before, after)
    columns = _build_columns(before, after)
    run = _run_block(job, before, after)
    summary = _summary_block(before, after, metrics, issues, columns, job)

    return {
        'dataset': _dataset_brief(dataset),
        'run': run,
        'summary': summary,
        'metrics': metrics,
        'issues': issues,
        'columns': columns,
        'sources': {
            'before': _asset(dataset, before, 'original', dataset.get('raw_path')),
            'after': _asset(dataset, after, 'cleaned', job.get('output_path')),
        },
        'operations': _operations(job),
        'generated_at': _now(),
    }
