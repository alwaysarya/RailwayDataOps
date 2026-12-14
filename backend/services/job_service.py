"""Persistent, real processing-job management.

Jobs are stored in SQLite so history survives restarts. Execution happens in a
background thread. A requested Hadoop job uses real Hadoop only when an actual
Hadoop job runs; if Hadoop is unavailable the job falls back to local processing
and records both the requested mode and the actual execution mode.
"""
import threading
import time
import uuid
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.core import database, metrics, tenancy
from backend.core.config import BaseConfig
from backend.integrations.hadoop.hadoop_runner import (
    HadoopJobError,
    HadoopUnavailable,
    kill_hadoop_job,
    run_hadoop_cleaning,
)
from backend.services import dataset_service, cleaning_service
from backend.services.dataset_service import DatasetError, read_csv_robust
from backend.services.quality_service import analyze_dataframe, detect_schema

_ACTIVE: Dict[str, threading.Thread] = {}
_CANCEL: Dict[str, bool] = {}
_LOCK = threading.Lock()


class JobError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _deserialize(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not record:
        return None
    out = dict(record)
    out['summary'] = database.json_load(record.get('summary_json'), {})
    out['config'] = database.json_load(record.get('config_json'), {})
    out.pop('summary_json', None)
    out.pop('config_json', None)
    return out


def _assert_job_access(job: Dict[str, Any]) -> None:
    try:
        dataset_service.assert_dataset_access(job.get('dataset_id'))
    except DatasetError:
        # Same response as a missing job; do not reveal that it exists.
        raise JobError('Job not found', 404) from None


def get_job(job_id: str) -> Dict[str, Any]:
    record = database.query_one('SELECT * FROM jobs WHERE id = ?', (job_id,))
    if not record:
        raise JobError('Job not found', 404)
    job = _deserialize(record)
    _assert_job_access(job)
    return job


def list_jobs(dataset_id: Optional[str] = None, status: Optional[str] = None,
              limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
    sql = 'SELECT * FROM jobs WHERE 1=1'
    params: List[Any] = []
    scope_sql, scope_params = tenancy.dataset_scope_clause('dataset_id')
    sql += scope_sql
    params.extend(scope_params)
    if dataset_id:
        # Validate explicit dataset filters before returning any rows.
        try:
            dataset_service.assert_dataset_access(dataset_id)
        except DatasetError:
            raise JobError('Dataset not found', 404) from None
        sql += ' AND dataset_id = ?'
        params.append(dataset_id)
    if status and status != 'all':
        sql += ' AND status = ?'
        params.append(status)
    sql += ' ORDER BY created_at DESC LIMIT ? OFFSET ?'
    params.extend([max(0, int(limit)), max(0, int(offset or 0))])
    return [_deserialize(r) for r in database.query_all(sql, params)]


def active_job_for_dataset(dataset_id: str) -> Optional[Dict[str, Any]]:
    record = database.query_one(
        "SELECT * FROM jobs WHERE dataset_id = ? AND status IN ('queued','running') "
        "ORDER BY created_at DESC LIMIT 1",
        (dataset_id,),
    )
    return _deserialize(record) if record else None


def active_jobs_count() -> int:
    """Return instance-wide number of queued/running jobs (DB source of truth)."""
    row = database.query_one(
        "SELECT COUNT(*) AS count FROM jobs WHERE status IN ('queued','running')"
    )
    return int((row or {}).get('count') or 0)


def recover_interrupted_jobs() -> int:
    """Mark queued/running jobs as failed after restart/crash.

    DB adapters already perform this during init_db(); this is an explicit,
    idempotent safety net so startup paths can make recovery visible and so
    operators/tests can invoke it directly. Interrupted jobs are never marked
    successful.
    """
    return int(database.execute(
        "UPDATE jobs SET status='failed', "
        "error=COALESCE(error, 'Interrupted by application restart'), "
        "completed_at=COALESCE(completed_at, ?) "
        "WHERE status IN ('running','queued')",
        (_now(),),
    ) or 0)


def create_job(dataset_id: str, mode: str = 'local', config: Optional[Dict[str, Any]] = None,
               background: bool = True) -> Dict[str, Any]:
    """Create and (optionally) launch a job.

    Repeated submissions for a dataset that already has an active job are
    rejected to prevent accidental duplicate processing.
    """
    try:
        dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
    except DatasetError:
        raise JobError('Dataset not found', 404) from None
    mode = (mode or 'local').lower()
    if mode not in ('local', 'hadoop'):
        raise JobError("Processing mode must be 'local' or 'hadoop'.", 400)

    existing = active_job_for_dataset(dataset_id)
    if existing:
        raise JobError(
            f"A job is already {existing['status']} for this dataset "
            f"({existing['id']}). Please wait for it to finish.", 409,
        )

    max_jobs = int(getattr(BaseConfig, 'MAX_CONCURRENT_JOBS', 0) or 0)
    if max_jobs > 0:
        active = active_jobs_count()
        if active >= max_jobs:
            raise JobError(
                f'Processing capacity is limited to {max_jobs} active job(s). '
                'Please wait for the current job to finish before starting another.',
                409,
            )

    job_id = uuid.uuid4().hex
    record = {
        'id': job_id,
        'dataset_id': dataset_id,
        'job_type': 'cleaning',
        'mode': mode,
        'execution_mode': mode,
        'status': 'queued',
        'progress': None,
        'created_at': _now(),
        'logs': f'Job {job_id} created for dataset {dataset_id} (mode={mode}).\n',
        'config_json': config or {},
        'summary_json': {},
    }
    database.insert_json_row('jobs', record)
    metrics.inc('railguard_jobs_created_total', {'mode': mode})

    if background:
        thread = threading.Thread(target=run_job, args=(job_id,), daemon=True)
        with _LOCK:
            _ACTIVE[job_id] = thread
            _CANCEL[job_id] = False
        thread.start()
    else:
        run_job(job_id)

    return get_job(job_id)


def _append_log(job_id: str, line: str) -> None:
    record = database.query_one('SELECT logs FROM jobs WHERE id = ?', (job_id,))
    prev = (record or {}).get('logs') or ''
    new = (prev + line.rstrip('\n') + '\n')[-20000:]
    database.update_json_row('jobs', job_id, {'logs': new})


def _is_cancelled(job_id: str) -> bool:
    with _LOCK:
        return _CANCEL.get(job_id, False)


def _hadoop_summary(dataset: Dict[str, Any], cleaned_path: str, hadoop_result: Dict[str, Any]) -> Dict[str, Any]:
    """Derive an honest summary from the real input and Hadoop output."""
    raw_df, _, _ = read_csv_robust(Path(dataset['raw_path']))
    schema = dataset.get('schema') or detect_schema([str(c) for c in raw_df.columns])
    before = analyze_dataframe(raw_df, schema)
    try:
        cleaned_df, _, _ = read_csv_robust(Path(cleaned_path))
        after = analyze_dataframe(cleaned_df, schema)
    except Exception:  # noqa: BLE001
        cleaned_df = None
        after = {}
    cleaned_records = len(cleaned_df) if cleaned_df is not None else hadoop_result.get('output_rows', 0)
    counters = hadoop_result.get('counters') or {}
    hdfs = hadoop_result.get('hdfs') or {}
    return {
        'original_records': before['total_records'],
        'cleaned_records': cleaned_records,
        'duplicates_removed': max(0, before['total_records'] - cleaned_records),
        'empty_rows_removed': 0,
        'missing_cells_before': before['missing_values'],
        'missing_values_handled': before['missing_values'],
        'invalid_dates': before['invalid_dates'],
        'invalid_numeric': before['invalid_numeric'],
        'invalid_categorical': before['invalid_categorical'],
        'quarantined_records': 0,
        'operations_applied': [
            'Hadoop Streaming distributed de-duplication',
            'Whitespace normalisation',
            'Missing-value normalisation',
            'Date/numeric/status validation',
        ],
        'quality_after': after,
        'mode': 'hadoop',
        'execution_mode': hadoop_result.get('execution_mode') or 'hadoop',
        'hadoop_job_id': hadoop_result.get('hadoop_job_id'),
        'output_rows': hadoop_result.get('output_rows'),
        'tracking_url': hadoop_result.get('tracking_url'),
        'counters': counters,
        'hadoop_run': {
            'requested_mode': 'hadoop',
            'executed': True,
            'engine': 'hadoop_streaming',
            'execution_mode': hadoop_result.get('execution_mode') or 'hadoop',
            'hadoop_job_id': hadoop_result.get('hadoop_job_id'),
            'tracking_url': hadoop_result.get('tracking_url'),
            'configured_reducers': hadoop_result.get('configured_reducers'),
            'num_mappers': hadoop_result.get('num_mappers'),
            'num_reducers': hadoop_result.get('num_reducers'),
            'input_bytes': hadoop_result.get('input_bytes'),
            'output_bytes': hadoop_result.get('output_bytes'),
            'output_rows': hadoop_result.get('output_rows'),
            'hdfs': hdfs,
            'counters': counters,
            'fallback_reason': None,
        },
    }


def run_job(job_id: str) -> None:
    """Execute a job. Called by the background thread or inline in tests."""
    started = time.time()
    job = get_job(job_id)
    dataset_id = job['dataset_id']
    mode = job['mode']
    config = job.get('config') or {}

    database.update_json_row('jobs', job_id, {
        'status': 'running', 'started_at': _now(), 'progress': None,
    })
    dataset_service.set_status(dataset_id, 'processing')
    _append_log(job_id, f'Started processing in {mode} mode.')

    try:
        dataset = dataset_service.get_dataset(dataset_id, include_quality=True)

        if _is_cancelled(job_id):
            raise RuntimeError('Job cancelled by user.')

        fallback_reason: Optional[str] = None
        if mode == 'hadoop':
            if not BaseConfig.ENABLE_HADOOP_INTEGRATION:
                raise HadoopUnavailable('Hadoop integration is disabled by configuration.')
            _append_log(job_id, 'Submitting Hadoop Streaming job...')
            try:
                result = run_hadoop_cleaning(
                    dataset, config, job_id,
                    log=lambda line: _append_log(job_id, line),
                )
            except HadoopUnavailable as exc:
                # Fall back to local mode when Hadoop is not available on this host
                if not BaseConfig.ALLOW_LOCAL_FALLBACK:
                    raise
                fallback_reason = str(exc) or 'Hadoop is not available on this host.'
                database.update_json_row('jobs', job_id, {'execution_mode': 'local'})
                _append_log(job_id, f'Falling back to local mode: {fallback_reason}')
                cleaned_path = None
                summary = cleaning_service.run_local_cleaning(dataset_id, config)
                cleaned_path = summary.get('cleaned_path')
                _append_log(job_id, 'Local cleaning completed.')
                result = None
            if _is_cancelled(job_id):
                raise RuntimeError('Job cancelled by user.')
            if result is not None:
                cleaned_path = result['cleaned_path']
                summary = _hadoop_summary(dataset, cleaned_path, result)
                dataset_service.set_cleaned_path(dataset_id, cleaned_path, status='completed')
                database.update_json_row('jobs', job_id, {
                    'hadoop_app_id': result.get('hadoop_job_id'),
                    'output_path': cleaned_path,
                    'execution_mode': 'hadoop',
                })
            else:
                summary = cleaning_service.run_local_cleaning(dataset_id, config) if summary is None else summary
                dataset_service.set_cleaned_path(dataset_id, cleaned_path, status='completed')
                database.update_json_row('jobs', job_id, {
                    'output_path': cleaned_path,
                    'execution_mode': 'local',
                })
        else:
            cleaned_path = None
            summary = cleaning_service.run_local_cleaning(dataset_id, config)
            cleaned_path = summary.get('cleaned_path')
            database.update_json_row('jobs', job_id, {'execution_mode': 'local'})
            _append_log(job_id, 'Local cleaning completed.')

        if fallback_reason:
            summary['execution_mode'] = 'local'
            summary['fallback_reason'] = fallback_reason
            summary['hadoop_run'] = {
                'requested_mode': 'hadoop',
                'executed': False,
                'engine': 'local_pandas',
                'execution_mode': 'local',
                'hadoop_job_id': None,
                'tracking_url': None,
                'configured_reducers': None,
                'num_mappers': None,
                'num_reducers': None,
                'input_bytes': None,
                'output_bytes': None,
                'output_rows': summary.get('cleaned_records'),
                'hdfs': None,
                'counters': {},
                'fallback_reason': fallback_reason,
            }

        duration = round(time.time() - started, 3)
        database.update_json_row('jobs', job_id, {
            'status': 'completed',
            'completed_at': _now(),
            'duration_seconds': duration,
            'output_path': cleaned_path,
            'quarantine_path': summary.get('quarantine_path'),
            'summary_json': summary,
            'progress': 100,
        })
        metrics.inc('railguard_jobs_completed_total', {'mode': mode})
        _append_log(job_id, f'Job completed in {duration}s.')

    except Exception as exc:  # noqa: BLE001 - report all failures honestly
        duration = round(time.time() - started, 3)
        message = str(exc)
        metrics.inc('railguard_jobs_failed_total', {'mode': mode})
        database.update_json_row('jobs', job_id, {
            'status': 'cancelled' if 'cancel' in message.lower() else 'failed',
            'completed_at': _now(),
            'duration_seconds': duration,
            'error': message,
            'progress': None,
        })
        # Do not overwrite an already-completed cleaned dataset.
        ds = database.query_one('SELECT cleaned_path FROM datasets WHERE id = ?', (dataset_id,))
        if not (ds and ds.get('cleaned_path')):
            dataset_service.set_status(dataset_id, 'failed')
        _append_log(job_id, f'Job failed: {message}')
    finally:
        with _LOCK:
            _ACTIVE.pop(job_id, None)


def active_job_count() -> int:
    """Return the number of job worker threads that are still running."""
    with _LOCK:
        return sum(1 for thread in _ACTIVE.values() if thread.is_alive())


def wait_for_active_jobs(timeout: float = 30.0) -> int:
    """Wait for in-flight job threads to finish during graceful shutdown.

    Returns the number of threads that were still running when the deadline
    expired. Jobs are persisted, so a forced exit is recovered to ``failed`` on
    the next startup; waiting simply lets healthy work finish cleanly.
    """
    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        with _LOCK:
            threads = [thread for thread in _ACTIVE.values() if thread.is_alive()]
        if not threads:
            return 0
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return len(threads)
        for thread in threads:
            thread.join(timeout=min(remaining, 0.25))
            if time.monotonic() >= deadline:
                break


def cancel_job(job_id: str) -> Dict[str, Any]:
    """Request cancellation of a running job.

    Local jobs are flagged and stop at the next checkpoint. Hadoop jobs are
    killed through YARN when the job id and tools are available.
    """
    job = get_job(job_id)
    if job['status'] not in ('queued', 'running'):
        raise JobError('Only queued or running jobs can be cancelled.', 409)

    with _LOCK:
        _CANCEL[job_id] = True

    # Best-effort real Hadoop kill (native or through WSL).
    if job['mode'] == 'hadoop' and job.get('hadoop_app_id'):
        try:
            kill_hadoop_job(job['hadoop_app_id'])
            _append_log(job_id, f'Requested Hadoop kill for {job["hadoop_app_id"]}.')
        except Exception as exc:  # noqa: BLE001
            _append_log(job_id, f'Failed to kill Hadoop job: {exc}')

    _append_log(job_id, 'Cancellation requested.')
    # If the job never started a thread (e.g. queued), mark it cancelled now.
    with _LOCK:
        running = job_id in _ACTIVE
    if not running:
        database.update_json_row('jobs', job_id, {
            'status': 'cancelled', 'completed_at': _now(),
            'error': 'Cancelled by user before execution.', 'progress': None,
        })
        dataset_service.set_status(job['dataset_id'], 'uploaded')
    return get_job(job_id)
