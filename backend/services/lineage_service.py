"""Data lineage and processing history (Feature 04).

The lineage graph and the processing timeline are derived from the records the
application already persists for real work — uploaded datasets, cleaning jobs,
profiles, rule evaluations, anomaly runs and reports. Nothing is duplicated into
a parallel "events" table, so the history shown here cannot drift away from what
actually happened. File existence and sizes are read from disk at request time.
"""
import csv
import io
import json
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.core import database
from backend.core.csv_safety import sanitize_spreadsheet_row
from backend.services import dataset_service
from backend.services.dataset_service import DatasetError

NODE_TYPES = [
    'source_file',
    'job',
    'cleaned_file',
    'quarantine_file',
    'analysis',
    'report',
]
CATEGORIES = ['upload', 'processing', 'analysis', 'report']
EVENT_TYPES = [
    'dataset_uploaded',
    'job_queued',
    'job_started',
    'job_completed',
    'job_failed',
    'job_cancelled',
    'profile_generated',
    'rules_evaluated',
    'anomaly_run',
    'report_generated',
]
EXPORT_FORMATS = ['json', 'csv']
MAX_HISTORY_LIMIT = 200
DEFAULT_HISTORY_LIMIT = 50


class LineageError(Exception):
    """Raised for invalid lineage requests."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _now() -> str:
    return datetime.now(UTC).isoformat()


def _ts_key(value: Optional[str]) -> float:
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError):
        return 0.0


def _num(value: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if value is None or value == '':
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value: Any, default: Optional[int] = None) -> Optional[int]:
    number = _num(value)
    return int(number) if number is not None else default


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


def _summary(row: Dict[str, Any], key: str = 'summary_json') -> Dict[str, Any]:
    return database.json_load(row.get(key), {})


def _dataset_brief(dataset: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'id': dataset.get('id'),
        'name': dataset.get('name'),
        'original_filename': dataset.get('original_filename'),
        'row_count': dataset.get('row_count'),
        'column_count': dataset.get('column_count'),
        'file_size': dataset.get('file_size'),
        'encoding': dataset.get('encoding'),
        'delimiter': dataset.get('delimiter'),
        'status': dataset.get('status'),
        'quality_score': dataset.get('quality_score'),
        'completeness': dataset.get('completeness'),
        'duplicate_count': dataset.get('duplicate_count'),
        'created_at': dataset.get('created_at'),
        'updated_at': dataset.get('updated_at'),
        'has_cleaned': bool(dataset.get('cleaned_path')),
    }


# ---------------------------------------------------------------------------
# Record loading
# ---------------------------------------------------------------------------
def _load_records(dataset_id: str) -> Dict[str, List[Dict[str, Any]]]:
    jobs = database.query_all(
        'SELECT * FROM jobs WHERE dataset_id = ? ORDER BY created_at ASC',
        (dataset_id,),
    )
    profiles = database.query_all(
        'SELECT * FROM dataset_profiles WHERE dataset_id = ? ORDER BY generated_at ASC',
        (dataset_id,),
    )
    evaluations = database.query_all(
        """
        SELECT id, dataset_id, source, rows, rules_total, rules_passed, rules_failed,
               rules_skipped, overall_score, summary_json, created_at
        FROM rule_evaluations
        WHERE dataset_id = ?
        ORDER BY created_at ASC
        """,
        (dataset_id,),
    )
    anomalies = database.query_all(
        """
        SELECT id, dataset_id, source, method, sensitivity, rows, columns,
               anomaly_count, summary_json, created_at
        FROM anomaly_runs
        WHERE dataset_id = ?
        ORDER BY created_at ASC
        """,
        (dataset_id,),
    )
    reports = database.query_all(
        """
        SELECT id, dataset_id, job_id, report_type, format, path, summary_json, created_at
        FROM reports
        WHERE dataset_id = ?
        ORDER BY created_at ASC
        """,
        (dataset_id,),
    )
    return {
        'jobs': jobs,
        'profiles': profiles,
        'evaluations': evaluations,
        'anomalies': anomalies,
        'reports': reports,
    }


# ---------------------------------------------------------------------------
# Timeline events
# ---------------------------------------------------------------------------
def _event(
    dataset: Dict[str, Any],
    *,
    event_id: str,
    event_type: str,
    category: str,
    title: str,
    description: str,
    status: str,
    timestamp: Optional[str],
    entity_id: str,
    node_id: Optional[str],
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        'id': event_id,
        'type': event_type,
        'category': category,
        'title': title,
        'description': description,
        'status': status,
        'timestamp': timestamp,
        'dataset_id': dataset.get('id'),
        'dataset_name': dataset.get('name') or dataset.get('original_filename'),
        'entity_id': entity_id,
        'node_id': node_id,
        'metadata': metadata or {},
    }


def _dataset_events(dataset: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        _event(
            dataset,
            event_id=f"dataset:{dataset.get('id')}:uploaded",
            event_type='dataset_uploaded',
            category='upload',
            title='Dataset uploaded',
            description=(
                f"{dataset.get('original_filename')} · "
                f"{_int(dataset.get('row_count'), 0):,} rows × "
                f"{_int(dataset.get('column_count'), 0):,} columns"
            ),
            status='completed',
            timestamp=dataset.get('created_at'),
            entity_id=str(dataset.get('id')),
            node_id=f"file:original:{dataset.get('id')}",
            metadata={
                'rows': dataset.get('row_count'),
                'columns': dataset.get('column_count'),
                'file_size': dataset.get('file_size'),
                'encoding': dataset.get('encoding'),
                'delimiter': dataset.get('delimiter'),
            },
        )
    ]


def _job_events(dataset: Dict[str, Any], job: Dict[str, Any], index: int) -> List[Dict[str, Any]]:
    summary = _summary(job)
    job_id = str(job.get('id'))
    node_id = f'job:{job_id}'
    run_label = f'Cleaning run {index}'
    events: List[Dict[str, Any]] = []

    if job.get('created_at'):
        events.append(_event(
            dataset,
            event_id=f'job:{job_id}:queued',
            event_type='job_queued',
            category='processing',
            title=f'{run_label} queued',
            description=f"Requested mode: {job.get('mode') or 'local'}",
            status='queued',
            timestamp=job.get('created_at'),
            entity_id=job_id,
            node_id=node_id,
            metadata={'mode': job.get('mode')},
        ))

    if job.get('started_at'):
        events.append(_event(
            dataset,
            event_id=f'job:{job_id}:started',
            event_type='job_started',
            category='processing',
            title=f'{run_label} started',
            description=f"Executing in {job.get('execution_mode') or job.get('mode') or 'local'} mode",
            status='running',
            timestamp=job.get('started_at'),
            entity_id=job_id,
            node_id=node_id,
            metadata={
                'mode': job.get('mode'),
                'execution_mode': job.get('execution_mode'),
            },
        ))

    status = (job.get('status') or '').lower()
    terminal = status in ('completed', 'failed', 'cancelled')
    if terminal:
        rows_in = _int(summary.get('original_records'))
        rows_out = _int(summary.get('cleaned_records'))
        if status == 'completed':
            description = (
                f'{rows_in:,} → {rows_out:,} rows in {job.get("duration_seconds") or 0}s'
                if rows_in is not None and rows_out is not None
                else 'Cleaning finished'
            )
            event_type = 'job_completed'
            title = f'{run_label} completed'
        elif status == 'cancelled':
            description = job.get('error') or 'Cancelled by user'
            event_type = 'job_cancelled'
            title = f'{run_label} cancelled'
        else:
            description = job.get('error') or 'Processing failed'
            event_type = 'job_failed'
            title = f'{run_label} failed'
        events.append(_event(
            dataset,
            event_id=f'job:{job_id}:{status}',
            event_type=event_type,
            category='processing',
            title=title,
            description=description,
            status=status,
            timestamp=job.get('completed_at') or job.get('created_at'),
            entity_id=job_id,
            node_id=node_id,
            metadata={
                'mode': job.get('mode'),
                'execution_mode': job.get('execution_mode'),
                'duration_seconds': job.get('duration_seconds'),
                'rows_in': rows_in,
                'rows_out': rows_out,
                'duplicates_removed': summary.get('duplicates_removed'),
                'quarantined_records': summary.get('quarantined_records'),
                'hadoop_app_id': job.get('hadoop_app_id'),
                'error': job.get('error'),
            },
        ))
    return events


def _profile_events(dataset: Dict[str, Any], profiles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    events = []
    for profile in profiles:
        events.append(_event(
            dataset,
            event_id=f"profile:{profile.get('id')}:generated",
            event_type='profile_generated',
            category='analysis',
            title='Data profile generated',
            description=(
                f"{profile.get('source')} source · "
                f"{_int(profile.get('rows'), 0):,} rows × "
                f"{_int(profile.get('columns'), 0):,} columns"
            ),
            status='completed',
            timestamp=profile.get('generated_at'),
            entity_id=str(profile.get('id')),
            node_id=f"profile:{profile.get('id')}",
            metadata={
                'source': profile.get('source'),
                'rows': profile.get('rows'),
                'columns': profile.get('columns'),
            },
        ))
    return events


def _evaluation_events(dataset: Dict[str, Any], evaluations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    events = []
    for evaluation in evaluations:
        passed = _int(evaluation.get('rules_passed'), 0)
        total = _int(evaluation.get('rules_total'), 0)
        score = _num(evaluation.get('overall_score'))
        events.append(_event(
            dataset,
            event_id=f"evaluation:{evaluation.get('id')}:evaluated",
            event_type='rules_evaluated',
            category='analysis',
            title='Quality rules evaluated',
            description=(
                f"{passed}/{total} rules passed"
                + (f" · score {score:.1f}" if score is not None else '')
            ),
            status='completed',
            timestamp=evaluation.get('created_at'),
            entity_id=str(evaluation.get('id')),
            node_id=f"evaluation:{evaluation.get('id')}",
            metadata={
                'source': evaluation.get('source'),
                'rules_total': total,
                'rules_passed': passed,
                'rules_failed': _int(evaluation.get('rules_failed'), 0),
                'rules_skipped': _int(evaluation.get('rules_skipped'), 0),
                'overall_score': score,
            },
        ))
    return events


def _anomaly_events(dataset: Dict[str, Any], anomalies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    events = []
    for run in anomalies:
        summary = _summary(run)
        flagged = _int(run.get('anomaly_count'), 0)
        percentage = _num(summary.get('anomaly_percentage'), 0.0)
        events.append(_event(
            dataset,
            event_id=f"anomaly:{run.get('id')}:run",
            event_type='anomaly_run',
            category='analysis',
            title='Anomaly detection run',
            description=(
                f"{run.get('method')} · {run.get('sensitivity')} sensitivity · "
                f"{flagged:,} flagged ({percentage:.1f}%)"
            ),
            status='completed',
            timestamp=run.get('created_at'),
            entity_id=str(run.get('id')),
            node_id=f"anomaly:{run.get('id')}",
            metadata={
                'source': run.get('source'),
                'method': run.get('method'),
                'sensitivity': run.get('sensitivity'),
                'rows': run.get('rows'),
                'anomaly_count': flagged,
                'anomaly_percentage': percentage,
            },
        ))
    return events


def _report_events(dataset: Dict[str, Any], reports: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    events = []
    for report in reports:
        meta = _file_meta(report.get('path'))
        events.append(_event(
            dataset,
            event_id=f"report:{report.get('id')}:generated",
            event_type='report_generated',
            category='report',
            title='Report generated',
            description=(
                f"{(report.get('report_type') or 'quality').title()} report · "
                f"{(report.get('format') or 'json').upper()}"
            ),
            status='completed' if meta['exists'] else 'missing',
            timestamp=report.get('created_at'),
            entity_id=str(report.get('id')),
            node_id=f"report:{report.get('id')}",
            metadata={
                'report_type': report.get('report_type'),
                'format': report.get('format'),
                'job_id': report.get('job_id'),
                'file_exists': meta['exists'],
                'size_bytes': meta['size_bytes'],
            },
        ))
    return events


def _build_events(dataset: Dict[str, Any], records: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    events = _dataset_events(dataset)
    for index, job in enumerate(records['jobs'], start=1):
        events.extend(_job_events(dataset, job, index))
    events.extend(_profile_events(dataset, records['profiles']))
    events.extend(_evaluation_events(dataset, records['evaluations']))
    events.extend(_anomaly_events(dataset, records['anomalies']))
    events.extend(_report_events(dataset, records['reports']))
    events.sort(key=lambda event: (_ts_key(event.get('timestamp')), event.get('id') or ''), reverse=True)
    return events


# ---------------------------------------------------------------------------
# Lineage graph
# ---------------------------------------------------------------------------
def _make_node(
    node_id: str,
    node_type: str,
    category: str,
    label: str,
    subtitle: str,
    status: str,
    timestamp: Optional[str],
    depth: int,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        'id': node_id,
        'type': node_type,
        'category': category,
        'label': label,
        'subtitle': subtitle,
        'status': status,
        'timestamp': timestamp,
        'depth': depth,
        'metadata': metadata or {},
    }


def _add_edge(
    edges: List[Dict[str, Any]],
    seen: set,
    source: str,
    target: str,
    label: str,
) -> None:
    key = (source, target, label)
    if key in seen:
        return
    seen.add(key)
    edges.append({
        'id': f'{source}->{target}:{label}',
        'source': source,
        'target': target,
        'label': label,
    })


def _cleaned_parent(
    outputs: List[Dict[str, Any]],
    source: str,
    timestamp: Optional[str],
    source_node: str,
) -> str:
    """Pick the cleaned output that existed when an analysis ran."""
    if source != 'cleaned':
        return source_node
    if not outputs:
        return source_node
    moment = _ts_key(timestamp)
    earlier = [node for node in outputs if _ts_key(node.get('timestamp')) <= moment]
    chosen = (earlier or outputs)[-1]
    return str(chosen['id'])


def get_lineage(dataset_id: str) -> Dict[str, Any]:
    dataset = dataset_service.get_dataset(dataset_id, include_quality=True)
    records = _load_records(dataset_id)

    dataset_id = str(dataset.get('id'))
    source_node = f'file:original:{dataset_id}'
    source_meta = _file_meta(dataset.get('raw_path'))
    nodes: List[Dict[str, Any]] = [
        _make_node(
            source_node,
            'source_file',
            'source',
            dataset.get('original_filename') or 'Original dataset',
            f"{_int(dataset.get('row_count'), 0):,} rows × "
            f"{_int(dataset.get('column_count'), 0):,} columns",
            'available' if source_meta['exists'] else 'missing',
            dataset.get('created_at'),
            0,
            {
                'role': 'original',
                'rows': dataset.get('row_count'),
                'columns': dataset.get('column_count'),
                'file_size': dataset.get('file_size'),
                'encoding': dataset.get('encoding'),
                'delimiter': dataset.get('delimiter'),
                **source_meta,
            },
        )
    ]
    edges: List[Dict[str, Any]] = []
    seen_edges: set = set()
    files: List[Dict[str, Any]] = [{
        'id': source_node,
        'kind': 'original',
        'role': 'original',
        'name': dataset.get('original_filename'),
        'exists': source_meta['exists'],
        'rows': dataset.get('row_count'),
        'columns': dataset.get('column_count'),
        'size_bytes': source_meta['size_bytes'],
        'modified_at': source_meta['modified_at'],
        'created_at': dataset.get('created_at'),
        'job_id': None,
    }]
    outputs: List[Dict[str, Any]] = []

    jobs = records['jobs']
    for index, job in enumerate(jobs, start=1):
        job_id = str(job.get('id'))
        summary = _summary(job)
        job_node = f'job:{job_id}'
        rows_in = _int(summary.get('original_records'))
        rows_out = _int(summary.get('cleaned_records'))
        execution_mode = job.get('execution_mode') or job.get('mode') or 'local'
        requested_mode = job.get('mode') or 'local'
        subtitle_bits = []
        if rows_in is not None and rows_out is not None:
            subtitle_bits.append(f'{rows_in:,} → {rows_out:,} rows')
        elif rows_out is not None:
            subtitle_bits.append(f'{rows_out:,} rows out')
        if requested_mode != execution_mode:
            subtitle_bits.append(f'Hadoop requested · ran {execution_mode}')
        if job.get('duration_seconds') is not None:
            subtitle_bits.append(f'{job.get("duration_seconds")}s')
        nodes.append(_make_node(
            job_node,
            'job',
            'processing',
            f'Cleaning run {index} · {execution_mode}',
            ' · '.join(subtitle_bits) or 'Processing job',
            job.get('status') or 'queued',
            job.get('started_at') or job.get('completed_at') or job.get('created_at'),
            1,
            {
                'job_id': job_id,
                'mode': job.get('mode'),
                'execution_mode': job.get('execution_mode'),
                'rows_in': rows_in,
                'rows_out': rows_out,
                'duration_seconds': job.get('duration_seconds'),
                'operations': summary.get('operations_applied') or [],
                'hadoop_app_id': job.get('hadoop_app_id'),
                'error': job.get('error'),
            },
        ))
        _add_edge(edges, seen_edges, source_node, job_node, 'input')

        output_path = job.get('output_path') or summary.get('cleaned_path')
        if rows_out is not None or output_path:
            out_node = f'file:cleaned:{job_id}'
            out_meta = _file_meta(output_path)
            nodes.append(_make_node(
                out_node,
                'cleaned_file',
                'output',
                f'Cleaned output · run {index}',
                f"{_int(rows_out, 0):,} rows · {_int(dataset.get('column_count'), 0):,} columns"
                if rows_out is not None
                else 'Cleaned dataset file',
                'available' if out_meta['exists'] else 'missing',
                job.get('completed_at') or job.get('created_at'),
                2,
                {
                    'role': 'cleaned',
                    'rows': rows_out,
                    'columns': dataset.get('column_count'),
                    'job_id': job_id,
                    **out_meta,
                },
            ))
            outputs.append({'id': out_node, 'timestamp': job.get('completed_at') or job.get('created_at')})
            _add_edge(edges, seen_edges, job_node, out_node, 'output')
            files.append({
                'id': out_node,
                'kind': 'cleaned',
                'role': 'cleaned',
                'name': out_meta['name'],
                'exists': out_meta['exists'],
                'rows': rows_out,
                'columns': dataset.get('column_count'),
                'size_bytes': out_meta['size_bytes'],
                'modified_at': out_meta['modified_at'],
                'created_at': job.get('completed_at') or job.get('created_at'),
                'job_id': job_id,
            })

        quarantined = _int(summary.get('quarantined_records'), 0) or 0
        quarantine_path = summary.get('quarantine_path') or job.get('quarantine_path')
        if quarantined or quarantine_path:
            q_node = f'file:quarantine:{job_id}'
            q_meta = _file_meta(quarantine_path)
            nodes.append(_make_node(
                q_node,
                'quarantine_file',
                'output',
                f'Quarantine · run {index}',
                f'{quarantined:,} invalid rows',
                'available' if q_meta['exists'] else 'missing',
                job.get('completed_at') or job.get('created_at'),
                2,
                {
                    'role': 'quarantine',
                    'rows': quarantined,
                    'columns': dataset.get('column_count'),
                    'job_id': job_id,
                    **q_meta,
                },
            ))
            _add_edge(edges, seen_edges, job_node, q_node, 'quarantine')
            files.append({
                'id': q_node,
                'kind': 'quarantine',
                'role': 'quarantine',
                'name': q_meta['name'],
                'exists': q_meta['exists'],
                'rows': quarantined,
                'columns': dataset.get('column_count'),
                'size_bytes': q_meta['size_bytes'],
                'modified_at': q_meta['modified_at'],
                'created_at': job.get('completed_at') or job.get('created_at'),
                'job_id': job_id,
            })

    # A cleaned file can exist without a matching job record (for example data
    # produced before lineage tracking). Show it honestly rather than hiding it.
    if dataset.get('cleaned_path') and not outputs:
        out_meta = _file_meta(dataset.get('cleaned_path'))
        out_node = f'file:cleaned:{dataset_id}'
        nodes.append(_make_node(
            out_node,
            'cleaned_file',
            'output',
            'Cleaned dataset',
            'Output present without a matching job record',
            'available' if out_meta['exists'] else 'missing',
            dataset.get('updated_at'),
            1,
            {'role': 'cleaned', 'job_id': None, **out_meta},
        ))
        _add_edge(edges, seen_edges, source_node, out_node, 'cleaned copy')
        outputs.append({'id': out_node, 'timestamp': dataset.get('updated_at')})
        files.append({
            'id': out_node,
            'kind': 'cleaned',
            'role': 'cleaned',
            'name': out_meta['name'],
            'exists': out_meta['exists'],
            'rows': dataset.get('row_count'),
            'columns': dataset.get('column_count'),
            'size_bytes': out_meta['size_bytes'],
            'modified_at': out_meta['modified_at'],
            'created_at': dataset.get('updated_at'),
            'job_id': None,
        })

    analyses: List[Dict[str, Any]] = []

    for profile in records['profiles']:
        node_id = f"profile:{profile.get('id')}"
        parent = _cleaned_parent(outputs, profile.get('source') or 'original', profile.get('generated_at'), source_node)
        parent_node = next(node for node in nodes if node['id'] == parent)
        profile_json = _summary(profile, 'profile_json')
        missing_percentage = _num(profile_json.get('missing_percentage'))
        nodes.append(_make_node(
            node_id,
            'analysis',
            'analysis',
            f"Data profile · {profile.get('source')}",
            f"{_int(profile.get('rows'), 0):,} rows × {_int(profile.get('columns'), 0):,} columns",
            'completed',
            profile.get('generated_at'),
            int(parent_node.get('depth', 0)) + 1,
            {
                'kind': 'profile',
                'source': profile.get('source'),
                'rows': profile.get('rows'),
                'columns': profile.get('columns'),
                'missing_percentage': missing_percentage,
                'sampled': profile_json.get('sampled'),
            },
        ))
        _add_edge(edges, seen_edges, parent, node_id, 'profiled')
        analyses.append({
            'id': str(profile.get('id')),
            'kind': 'profile',
            'source': profile.get('source'),
            'title': f"Data profile · {profile.get('source')}",
            'timestamp': profile.get('generated_at'),
            'node_id': node_id,
            'summary': {
                'rows': profile.get('rows'),
                'columns': profile.get('columns'),
                'missing_percentage': missing_percentage,
                'sampled': profile_json.get('sampled'),
            },
        })

    for evaluation in records['evaluations']:
        node_id = f"evaluation:{evaluation.get('id')}"
        parent = _cleaned_parent(outputs, evaluation.get('source') or 'original', evaluation.get('created_at'), source_node)
        parent_node = next(node for node in nodes if node['id'] == parent)
        passed = _int(evaluation.get('rules_passed'), 0)
        total = _int(evaluation.get('rules_total'), 0)
        score = _num(evaluation.get('overall_score'))
        nodes.append(_make_node(
            node_id,
            'analysis',
            'analysis',
            f"Quality rules · {evaluation.get('source')}",
            f'{passed}/{total} rules passed' + (f' · score {score:.1f}' if score is not None else ''),
            'completed',
            evaluation.get('created_at'),
            int(parent_node.get('depth', 0)) + 1,
            {
                'kind': 'rules',
                'source': evaluation.get('source'),
                'rules_total': total,
                'rules_passed': passed,
                'rules_failed': _int(evaluation.get('rules_failed'), 0),
                'rules_skipped': _int(evaluation.get('rules_skipped'), 0),
                'overall_score': score,
            },
        ))
        _add_edge(edges, seen_edges, parent, node_id, 'evaluated')
        analyses.append({
            'id': str(evaluation.get('id')),
            'kind': 'rules',
            'source': evaluation.get('source'),
            'title': f"Quality rules · {evaluation.get('source')}",
            'timestamp': evaluation.get('created_at'),
            'node_id': node_id,
            'summary': {
                'rules_total': total,
                'rules_passed': passed,
                'rules_failed': _int(evaluation.get('rules_failed'), 0),
                'rules_skipped': _int(evaluation.get('rules_skipped'), 0),
                'overall_score': score,
            },
        })

    for run in records['anomalies']:
        node_id = f"anomaly:{run.get('id')}"
        parent = _cleaned_parent(outputs, run.get('source') or 'original', run.get('created_at'), source_node)
        parent_node = next(node for node in nodes if node['id'] == parent)
        summary = _summary(run)
        flagged = _int(run.get('anomaly_count'), 0)
        percentage = _num(summary.get('anomaly_percentage'), 0.0)
        nodes.append(_make_node(
            node_id,
            'analysis',
            'analysis',
            f"Anomaly detection · {run.get('method')}",
            f'{flagged:,} flagged ({percentage:.1f}%) · {run.get("sensitivity")} sensitivity',
            'completed',
            run.get('created_at'),
            int(parent_node.get('depth', 0)) + 1,
            {
                'kind': 'anomaly',
                'source': run.get('source'),
                'method': run.get('method'),
                'sensitivity': run.get('sensitivity'),
                'rows': run.get('rows'),
                'anomaly_count': flagged,
                'anomaly_percentage': percentage,
            },
        ))
        _add_edge(edges, seen_edges, parent, node_id, 'scored')
        analyses.append({
            'id': str(run.get('id')),
            'kind': 'anomaly',
            'source': run.get('source'),
            'title': f"Anomaly detection · {run.get('method')}",
            'timestamp': run.get('created_at'),
            'node_id': node_id,
            'summary': {
                'method': run.get('method'),
                'sensitivity': run.get('sensitivity'),
                'rows': run.get('rows'),
                'anomaly_count': flagged,
                'anomaly_percentage': percentage,
            },
        })

    reports: List[Dict[str, Any]] = []
    for report in records['reports']:
        node_id = f"report:{report.get('id')}"
        if report.get('job_id') and any(node['id'] == f"file:cleaned:{report.get('job_id')}" for node in nodes):
            parent = f"file:cleaned:{report.get('job_id')}"
        else:
            parent = _cleaned_parent(outputs, 'cleaned', report.get('created_at'), source_node) if outputs else source_node
        parent_node = next(node for node in nodes if node['id'] == parent)
        meta = _file_meta(report.get('path'))
        nodes.append(_make_node(
            node_id,
            'report',
            'report',
            f"{(report.get('report_type') or 'quality').title()} report · {(report.get('format') or 'json').upper()}",
            (f'{meta["size_bytes"]:,} bytes' if meta['exists'] else 'File missing on disk'),
            'available' if meta['exists'] else 'missing',
            report.get('created_at'),
            int(parent_node.get('depth', 0)) + 1,
            {
                'report_type': report.get('report_type'),
                'format': report.get('format'),
                'job_id': report.get('job_id'),
                **meta,
            },
        ))
        _add_edge(edges, seen_edges, parent, node_id, 'reported')
        reports.append({
            'id': str(report.get('id')),
            'report_type': report.get('report_type'),
            'format': report.get('format'),
            'job_id': report.get('job_id'),
            'created_at': report.get('created_at'),
            'node_id': node_id,
            'exists': meta['exists'],
            'size_bytes': meta['size_bytes'],
        })

    nodes.sort(key=lambda node: (int(node.get('depth', 0)), _ts_key(node.get('timestamp')), node.get('id') or ''))
    events = _build_events(dataset, records)
    transformations = _transformations(dataset, records['jobs'])
    summary = _summary_block(dataset, records, nodes, edges, events, files, analyses, reports, transformations)

    return {
        'dataset': _dataset_brief(dataset),
        'summary': summary,
        'nodes': nodes,
        'edges': edges,
        'events': events,
        'files': files,
        'transformations': transformations,
        'analyses': sorted(analyses, key=lambda item: _ts_key(item.get('timestamp')), reverse=True),
        'reports': sorted(reports, key=lambda item: _ts_key(item.get('created_at')), reverse=True),
        'generated_at': _now(),
    }


def _transformations(dataset: Dict[str, Any], jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    result = []
    for index, job in enumerate(jobs, start=1):
        summary = _summary(job)
        rows_in = _int(summary.get('original_records'))
        rows_out = _int(summary.get('cleaned_records'))
        quality_after = summary.get('quality_after') if isinstance(summary.get('quality_after'), dict) else {}
        after_score = _num(quality_after.get('quality_score'))
        before_score = _num(dataset.get('quality_score'))
        result.append({
            'job_id': str(job.get('id')),
            'run': index,
            'status': job.get('status'),
            'mode': job.get('mode'),
            'execution_mode': job.get('execution_mode'),
            'created_at': job.get('created_at'),
            'started_at': job.get('started_at'),
            'completed_at': job.get('completed_at'),
            'duration_seconds': job.get('duration_seconds'),
            'rows_in': rows_in,
            'rows_out': rows_out,
            'rows_removed': (rows_in - rows_out) if rows_in is not None and rows_out is not None else None,
            'duplicates_removed': _int(summary.get('duplicates_removed')),
            'empty_rows_removed': _int(summary.get('empty_rows_removed')),
            'missing_values_handled': _int(summary.get('missing_values_handled')),
            'invalid_dates': _int(summary.get('invalid_dates')),
            'invalid_numeric': _int(summary.get('invalid_numeric')),
            'invalid_categorical': _int(summary.get('invalid_categorical')),
            'quarantined_records': _int(summary.get('quarantined_records')),
            'operations': summary.get('operations_applied') or [],
            'quality_after': after_score,
            'quality_delta': (
                round(after_score - before_score, 2)
                if after_score is not None and before_score is not None else None
            ),
            'hadoop_app_id': job.get('hadoop_app_id'),
            'error': job.get('error'),
        })
    result.sort(key=lambda item: _ts_key(item.get('created_at')), reverse=True)
    return result


def _summary_block(
    dataset: Dict[str, Any],
    records: Dict[str, List[Dict[str, Any]]],
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    events: List[Dict[str, Any]],
    files: List[Dict[str, Any]],
    analyses: List[Dict[str, Any]],
    reports: List[Dict[str, Any]],
    transformations: List[Dict[str, Any]],
) -> Dict[str, Any]:
    jobs = records['jobs']
    completed = [job for job in jobs if (job.get('status') or '').lower() == 'completed']
    failed = [job for job in jobs if (job.get('status') or '').lower() == 'failed']
    latest = completed[-1] if completed else (jobs[-1] if jobs else None)
    latest_summary = _summary(latest) if latest else {}
    latest_out = _int(latest_summary.get('cleaned_records'))
    latest_in = _int(latest_summary.get('original_records'))
    input_rows = latest_in if latest_in is not None else _int(dataset.get('row_count'))
    quality_after = latest_summary.get('quality_after') if isinstance(latest_summary.get('quality_after'), dict) else {}
    after_score = _num(quality_after.get('quality_score'))
    before_score = _num(dataset.get('quality_score'))
    category_counts = {category: 0 for category in CATEGORIES}
    for event in events:
        category_counts[event.get('category', '')] = category_counts.get(event.get('category', ''), 0) + 1
    return {
        'events': len(events),
        'category_counts': category_counts,
        'processing_runs': len(jobs),
        'completed_runs': len(completed),
        'failed_runs': len(failed),
        'analysis_runs': len(analyses),
        'profiles': len(records['profiles']),
        'rule_evaluations': len(records['evaluations']),
        'anomaly_runs': len(records['anomalies']),
        'reports': len(reports),
        'transformations': len(transformations),
        'nodes': len(nodes),
        'edges': len(edges),
        'files': len(files),
        'input_rows': input_rows,
        'latest_output_rows': latest_out,
        'rows_removed': (
            input_rows - latest_out
            if latest_out is not None and input_rows is not None else None
        ),
        'quality_before': before_score,
        'quality_after': after_score,
        'quality_delta': (
            round(after_score - before_score, 2)
            if after_score is not None and before_score is not None else None
        ),
        'latest_job_id': latest.get('id') if latest else None,
        'latest_job_status': latest.get('status') if latest else None,
    }


# ---------------------------------------------------------------------------
# History, metadata and export
# ---------------------------------------------------------------------------
def _parse_limit(value: Any) -> int:
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise LineageError('limit must be an integer.')
    if limit < 1 or limit > MAX_HISTORY_LIMIT:
        raise LineageError(f'limit must be between 1 and {MAX_HISTORY_LIMIT}.')
    return limit


def _parse_category(value: Optional[str]) -> Optional[str]:
    if not value or value.strip().lower() in ('', 'all'):
        return None
    category = value.strip().lower()
    if category not in CATEGORIES:
        raise LineageError(f"Invalid category. Use one of: {', '.join(CATEGORIES)}.")
    return category


def get_history(dataset_id: str, limit: int = DEFAULT_HISTORY_LIMIT,
                category: Optional[str] = None) -> Dict[str, Any]:
    dataset_service.get_dataset(dataset_id, include_quality=False)
    category = _parse_category(category)
    limit = _parse_limit(limit)
    lineage = get_lineage(dataset_id)
    events = lineage['events']
    if category:
        events = [event for event in events if event.get('category') == category]
    return {
        'dataset': lineage['dataset'],
        'events': events[:limit],
        'count': len(events),
        'returned': min(limit, len(events)),
        'category': category or 'all',
    }


def global_history(limit: int = DEFAULT_HISTORY_LIMIT, category: Optional[str] = None,
                   dataset_id: Optional[str] = None) -> Dict[str, Any]:
    category = _parse_category(category)
    limit = _parse_limit(limit)
    if dataset_id:
        dataset_service.get_dataset(dataset_id, include_quality=False)
        rows = database.query_all(
            'SELECT * FROM datasets WHERE id = ?', (dataset_id,)
        )
    else:
        rows = database.query_all('SELECT * FROM datasets ORDER BY created_at DESC LIMIT 500')

    events: List[Dict[str, Any]] = []
    for row in rows:
        dataset = dataset_service._deserialize(row)  # noqa: SLF001 - reuse canonical decoding
        records = _load_records(str(dataset.get('id')))
        events.extend(_build_events(dataset, records))
    if category:
        events = [event for event in events if event.get('category') == category]
    events.sort(key=lambda event: (_ts_key(event.get('timestamp')), event.get('id') or ''), reverse=True)
    return {
        'events': events[:limit],
        'count': len(events),
        'returned': min(limit, len(events)),
        'category': category or 'all',
        'dataset_id': dataset_id,
    }


def lineage_meta() -> Dict[str, Any]:
    return {
        'categories': CATEGORIES,
        'node_types': NODE_TYPES,
        'event_types': EVENT_TYPES,
        'export_formats': EXPORT_FORMATS,
        'default_history_limit': DEFAULT_HISTORY_LIMIT,
        'max_history_limit': MAX_HISTORY_LIMIT,
        'description': (
            'Lineage and processing history are derived from the datasets, jobs, profiles, rule '
            'evaluations, anomaly runs and reports that RailGuard actually persisted, plus the '
            'real files those records reference. No synthetic events are generated.'
        ),
    }


def export_lineage(dataset_id: str, fmt: str = 'json') -> Tuple[str, str, str]:
    fmt = (fmt or 'json').strip().lower()
    if fmt not in EXPORT_FORMATS:
        raise LineageError(f"Invalid format. Use one of: {', '.join(EXPORT_FORMATS)}.")
    lineage = get_lineage(dataset_id)
    stem = f"railguard-lineage-{str(dataset_id)[:8]}"
    if fmt == 'json':
        return (
            json.dumps(lineage, indent=2, default=str),
            'application/json',
            f'{stem}.json',
        )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(['section', 'timestamp', 'type', 'title', 'status', 'description'])
    for event in sorted(lineage['events'], key=lambda item: _ts_key(item.get('timestamp'))):
        writer.writerow(sanitize_spreadsheet_row([
            'event',
            event.get('timestamp') or '',
            event.get('type') or '',
            event.get('title') or '',
            event.get('status') or '',
            event.get('description') or '',
        ]))
    for node in sorted(lineage['nodes'], key=lambda item: (int(item.get('depth', 0)), _ts_key(item.get('timestamp')))):
        writer.writerow(sanitize_spreadsheet_row([
            'node',
            node.get('timestamp') or '',
            node.get('type') or '',
            node.get('label') or '',
            node.get('status') or '',
            node.get('subtitle') or '',
        ]))
    for edge in lineage['edges']:
        writer.writerow(sanitize_spreadsheet_row([
            'edge', '', edge.get('label') or '', edge.get('source') or '',
            '', edge.get('target') or '',
        ]))
    return buffer.getvalue(), 'text/csv', f'{stem}.csv'
