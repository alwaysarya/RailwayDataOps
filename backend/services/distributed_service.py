"""Real Hadoop distributed processing (Feature 06).

The application already submits genuine Hadoop Streaming jobs. This service is
the read/inspection layer around them: it reports whether a real cluster can run
a job, exposes the MapReduce counters, YARN application id, HDFS staging paths
and output verification that the cluster actually produced, and keeps local
fallbacks explicit instead of pretending a distributed run happened.

Every value comes from a live probe, the persisted job row/summary or a real
HDFS command. When the cluster is unavailable the payload says so.
"""
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.core.config import BaseConfig
from backend.integrations.hadoop.hadoop_health import full_status
from backend.integrations.hadoop.hdfs_client import HDFSClient
from backend.integrations.hadoop.wsl_adapter import short_error
from backend.services import dataset_service, job_service
from backend.services.dataset_service import DatasetError

MAX_LIMIT = 100
DEFAULT_LIMIT = 25
HDFS_NAMESPACE = '/railguard/jobs'
DEFAULT_BLOCK_BYTES = 128 * 1024 * 1024

# Counter keys we surface with a readable label, in a useful order.
COUNTER_LABELS = [
    ('launched_map_tasks', 'Map tasks launched'),
    ('launched_reduce_tasks', 'Reduce tasks launched'),
    ('map_input_records', 'Map input records'),
    ('map_output_records', 'Map output records'),
    ('reduce_input_records', 'Reduce input records'),
    ('reduce_output_records', 'Reduce output records'),
    ('bytes_read', 'HDFS bytes read'),
    ('bytes_written', 'HDFS bytes written'),
    ('input_split_bytes', 'Input split bytes'),
    ('reduce_shuffle_bytes', 'Reduce shuffle bytes'),
    ('spilled_records', 'Spilled records'),
    ('cpu_time_spent_ms', 'CPU time (ms)'),
]


class DistributedError(Exception):
    """Raised for invalid or unavailable distributed-processing requests."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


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
        'duplicate_count': dataset.get('duplicate_count'),
        'created_at': dataset.get('created_at'),
        'updated_at': dataset.get('updated_at'),
    }


def _cluster_block() -> Dict[str, Any]:
    status = full_status()
    return {
        'available': bool(status.get('available')),
        'detail': status.get('detail'),
        'execution_mode': status.get('execution_mode'),
        'java': status.get('java') or {},
        'hadoop': status.get('hadoop') or {},
        'streaming_jar': status.get('streaming_jar') or {},
        'hdfs': status.get('hdfs') or {},
        'yarn': status.get('yarn') or {},
        'checked_at': status.get('checked_at'),
    }


# ---------------------------------------------------------------------------
# HDFS helpers (real commands only)
# ---------------------------------------------------------------------------
def _hdfs_command(args: List[str], timeout: int = 30) -> Dict[str, Any]:
    # Process execution stays inside the Hadoop integration; the service layer
    # never spawns commands itself (enforced by tests/architecture).
    return HDFSClient()._run(*args, timeout=timeout)


def _parse_ls_line(line: str) -> Optional[Dict[str, Any]]:
    """Parse one ``hdfs dfs -ls`` line into a real entry."""
    parts = line.split(None, 7)
    if len(parts) < 8:
        return None
    permissions, replication, owner, group, size, date, clock, path = parts
    return {
        'path': path,
        'name': Path(path).name,
        'type': 'directory' if permissions.startswith('d') else 'file',
        'permissions': permissions,
        'replication': None if replication == '-' else _int(replication),
        'owner': owner,
        'group': group,
        'size_bytes': _int(size) or 0,
        'modified': f'{date} {clock}',
    }


def hdfs_inventory(path: str = HDFS_NAMESPACE) -> Dict[str, Any]:
    """List a real HDFS path (restricted to the RailGuard namespace)."""
    path = (path or HDFS_NAMESPACE).strip()
    if not path.startswith('/railguard'):
        raise DistributedError('Only paths inside /railguard can be inspected.', 400)
    status = full_status()
    base = {
        'path': path,
        'namespace': HDFS_NAMESPACE,
        'available': bool(status.get('available') and status.get('hdfs', {}).get('available')),
        'detail': status.get('detail'),
        'entries': [],
        'count': 0,
        'file_count': 0,
        'total_bytes': 0,
        'checked_at': _now(),
    }
    if not base['available']:
        base['detail'] = (
            status.get('hdfs', {}).get('detail')
            or status.get('detail')
            or 'HDFS is not reachable'
        )
        return base

    result = _hdfs_command(['-ls', '-R', path], timeout=30)
    if not result['ok']:
        base['available'] = False
        base['detail'] = short_error(result, 400)
        return base

    entries = []
    for line in (result['stdout'] or '').splitlines():
        if not line.strip() or line.startswith('Found '):
            continue
        parsed = _parse_ls_line(line)
        if parsed:
            entries.append(parsed)
    base['entries'] = entries
    base['count'] = len(entries)
    base['file_count'] = sum(1 for entry in entries if entry['type'] == 'file')
    base['total_bytes'] = sum(entry['size_bytes'] for entry in entries)
    return base


# ---------------------------------------------------------------------------
# Readiness / metadata
# ---------------------------------------------------------------------------
def meta() -> Dict[str, Any]:
    cluster = _cluster_block()
    return {
        'engine': 'Hadoop Streaming (MapReduce)',
        'description': (
            'Submits the RailGuard mapper and reducer as a genuine Hadoop Streaming job: '
            'the input is staged in HDFS, YARN schedules map/reduce containers and the '
            'merged output is written back to the cleaned dataset. If the cluster is not '
            'reachable the job falls back to local pandas and records that honestly.'
        ),
        'namespace': HDFS_NAMESPACE,
        'execution_modes': [
            {'id': 'local', 'label': 'Local pandas', 'distributed': False},
            {'id': 'hadoop', 'label': 'Hadoop Streaming', 'distributed': True},
        ],
        'cluster': cluster,
        'settings': {
            'integration_enabled': BaseConfig.ENABLE_HADOOP_INTEGRATION,
            'allow_local_fallback': BaseConfig.ALLOW_LOCAL_FALLBACK,
            'configured_reducers': BaseConfig.MAPREDUCE_REDUCERS,
            'job_timeout_seconds': BaseConfig.HADOOP_JOB_TIMEOUT,
            'hdfs_namespace': HDFS_NAMESPACE,
        },
        'capabilities': [
            'HDFS input staging per job',
            'YARN-scheduled map and reduce tasks',
            'Real MapReduce counters persisted with the run',
            'Merged cleaned output retrieved from HDFS',
            'Honest local fallback when the cluster is unreachable',
        ],
        'counter_labels': [
            {'key': key, 'label': label} for key, label in COUNTER_LABELS
        ],
    }


def readiness(dataset_id: str) -> Dict[str, Any]:
    dataset = dataset_service.get_dataset(dataset_id, include_quality=True)
    cluster = _cluster_block()
    blockers: List[str] = []

    if not BaseConfig.ENABLE_HADOOP_INTEGRATION:
        blockers.append('Hadoop integration is disabled by configuration.')
    if not cluster['available']:
        blockers.append(cluster.get('detail') or 'The Hadoop cluster is not reachable.')
    raw_meta = _file_meta(dataset.get('raw_path'))
    if not raw_meta['exists']:
        blockers.append('The original dataset file is no longer on disk.')
    columns = dataset.get('columns') or []
    if not columns:
        blockers.append('The dataset has no detected columns to process.')

    active = job_service.active_job_for_dataset(dataset_id)
    if active:
        blockers.append(
            f"A job is already {active['status']} for this dataset "
            f"({str(active['id'])[:10]}); wait for it to finish."
        )

    size = raw_meta['size_bytes']
    estimated_mappers = max(1, ceil(size / DEFAULT_BLOCK_BYTES)) if size else None
    return {
        'dataset': _dataset_brief(dataset),
        'ready': not blockers,
        'blockers': blockers,
        'cluster': cluster,
        'input': {
            'name': raw_meta['name'],
            'exists': raw_meta['exists'],
            'size_bytes': size,
            'rows': dataset.get('row_count'),
            'columns': len(columns),
        },
        'plan': {
            'mode': 'hadoop',
            'engine': 'hadoop_streaming',
            'hdfs_namespace': HDFS_NAMESPACE,
            'configured_reducers': BaseConfig.MAPREDUCE_REDUCERS,
            'estimated_mappers': estimated_mappers,
            'estimated_mappers_note': (
                'Estimate from the default 128 MB HDFS block size; YARN decides the '
                'real split count, which is then reported from the job counters.'
            ),
            'fallback_available': BaseConfig.ALLOW_LOCAL_FALLBACK,
        },
        'checked_at': _now(),
    }


# ---------------------------------------------------------------------------
# Run inspection
# ---------------------------------------------------------------------------
def _counter_rows(counters: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    seen = set()
    for key, label in COUNTER_LABELS:
        if key in counters:
            rows.append({'key': key, 'label': label, 'value': counters[key]})
            seen.add(key)
    for key in sorted(counters):
        if key in seen:
            continue
        rows.append({
            'key': key,
            'label': key.replace('_', ' ').capitalize(),
            'value': counters[key],
        })
    return rows


def _run_block(job: Dict[str, Any], dataset: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    summary = job.get('summary') or {}
    hadoop = summary.get('hadoop_run') or {}
    requested = (job.get('mode') or summary.get('mode') or 'local').lower()
    execution = (job.get('execution_mode') or summary.get('execution_mode') or requested).lower()
    distributed = execution == 'hadoop'
    counters = hadoop.get('counters') or summary.get('counters') or {}
    output_meta = _file_meta(job.get('output_path'))
    hdfs = hadoop.get('hdfs')
    return {
        'job_id': str(job.get('id')),
        'dataset_id': job.get('dataset_id'),
        'dataset_name': (dataset or {}).get('name'),
        'status': job.get('status'),
        'requested_mode': requested,
        'execution_mode': execution,
        'distributed': distributed,
        'engine': hadoop.get('engine') or ('hadoop_streaming' if distributed else 'local_pandas'),
        'hadoop_job_id': job.get('hadoop_app_id') or hadoop.get('hadoop_job_id'),
        'tracking_url': hadoop.get('tracking_url'),
        'configured_reducers': _int(hadoop.get('configured_reducers')),
        'num_mappers': _int(hadoop.get('num_mappers')) or _int(counters.get('launched_map_tasks')),
        'num_reducers': _int(hadoop.get('num_reducers')) or _int(counters.get('launched_reduce_tasks')),
        'input_bytes': _int(hadoop.get('input_bytes')) or _int(counters.get('bytes_read')),
        'output_bytes': _int(hadoop.get('output_bytes')) or _int(counters.get('bytes_written')),
        'rows_in': summary.get('original_records'),
        'rows_out': summary.get('cleaned_records'),
        'duplicates_removed': summary.get('duplicates_removed'),
        'duration_seconds': _num(job.get('duration_seconds')),
        'created_at': job.get('created_at'),
        'started_at': job.get('started_at'),
        'completed_at': job.get('completed_at'),
        'fallback_reason': summary.get('fallback_reason') or hadoop.get('fallback_reason'),
        'error': job.get('error'),
        'hdfs': hdfs,
        'output': {
            **output_meta,
            'rows': summary.get('cleaned_records'),
            'quality_after': summary.get('quality_after') or {},
        },
        'counter_rows': _counter_rows(counters),
        'counters': counters,
    }


def list_runs(dataset_id: Optional[str] = None, limit: int = DEFAULT_LIMIT) -> Dict[str, Any]:
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        raise DistributedError('limit must be an integer.')
    if limit < 1 or limit > MAX_LIMIT:
        raise DistributedError(f'limit must be between 1 and {MAX_LIMIT}.')
    if dataset_id:
        dataset_service.get_dataset(dataset_id, include_quality=False)

    jobs = job_service.list_jobs(dataset_id=dataset_id, limit=min(limit * 4, MAX_LIMIT))
    hadoop_jobs = [
        job for job in jobs
        if (job.get('mode') or '').lower() == 'hadoop'
        or (job.get('execution_mode') or '').lower() == 'hadoop'
    ][:limit]

    datasets: Dict[str, Dict[str, Any]] = {}
    if dataset_id:
        try:
            datasets[dataset_id] = dataset_service.get_dataset(dataset_id, include_quality=False)
        except DatasetError:
            datasets[dataset_id] = {}
    for job in hadoop_jobs:
        key = job.get('dataset_id')
        if key and key not in datasets:
            try:
                datasets[key] = dataset_service.get_dataset(key, include_quality=False)
            except DatasetError:
                datasets[key] = {}

    runs = [_run_block(job, datasets.get(job.get('dataset_id'))) for job in hadoop_jobs]
    return {
        'dataset': _dataset_brief(datasets[dataset_id]) if dataset_id and datasets.get(dataset_id) else None,
        'runs': runs,
        'count': len(runs),
        'distributed': sum(1 for run in runs if run['distributed']),
        'fallback': sum(1 for run in runs if run['requested_mode'] == 'hadoop' and not run['distributed']),
        'limit': limit,
    }


def _log_excerpt(logs: Optional[str], max_lines: int = 40) -> List[str]:
    lines = [line for line in (logs or '').splitlines() if line.strip()]
    excerpt = lines[-max_lines:]
    return [line[:400] for line in excerpt]


def job_detail(job_id: str, live: bool = False) -> Dict[str, Any]:
    job = job_service.get_job(job_id)
    try:
        dataset = dataset_service.get_dataset(job['dataset_id'], include_quality=False)
    except DatasetError:
        dataset = None
    run = _run_block(job, dataset)
    detail = {
        'run': run,
        'dataset': _dataset_brief(dataset) if dataset else None,
        'logs': _log_excerpt(job.get('logs')),
        'hdfs_live': None,
        'generated_at': _now(),
    }
    if live:
        base = (run.get('hdfs') or {}).get('base') or f"{HDFS_NAMESPACE}/{job_id}"
        detail['hdfs_live'] = hdfs_inventory(base)
    return detail
