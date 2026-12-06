"""Genuine Hadoop Streaming execution runner.

This module only performs real distributed processing. If Hadoop/HDFS/YARN are
not available it raises ``HadoopUnavailable`` so the caller can fail the job
honestly instead of silently falling back to local mode.

On Windows the Hadoop client lives inside WSL2, so every command is executed
through the WSL adapter and local Windows files are translated to ``/mnt/...``
paths before they are handed to ``hdfs``.
"""
from __future__ import annotations

import os
import re
import subprocess  # Hadoop/WSL adapter; argument arrays, never shell=True  # nosec B404
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from backend.core.config import BaseConfig
from backend.integrations.hadoop.hadoop_health import (
    find_hadoop_bin,
    find_streaming_jar,
    full_status,
)
from backend.integrations.hadoop.wsl_adapter import (
    run_wsl,
    short_error,
    windows_to_wsl_path,
)
from data_engine.mapreduce.job_config import build_cmdenv

_JOB_ID_RE = re.compile(r'job_\d+_\d+')
_TRACKING_URL_RE = re.compile(r'The url to track the job:\s*(\S+)')
_COUNTER_LINE_RE = re.compile(
    r'^\s+([A-Za-z][A-Za-z0-9 :()._/\-]*?)\s*=\s*(-?\d+(?:\.\d+)?)\s*$'
)
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_MAPREDUCE_DIR = _PROJECT_ROOT / 'data_engine' / 'mapreduce'


class HadoopUnavailable(Exception):
    """Raised when Hadoop cannot be used on this host."""


class HadoopJobError(Exception):
    """Raised when a submitted Hadoop job fails."""


def _normalise_counter(name: str) -> str:
    """Turn ``Map input records`` / ``CPU time spent (ms)`` into snake_case."""
    key = re.sub(r'[^a-z0-9]+', '_', name.strip().lower()).strip('_')
    return key or 'counter'


def _parse_counters(output: str) -> Dict[str, int]:
    """Parse the real MapReduce counter table printed by ``hadoop jar``.

    Hadoop prints counters as indented ``Name=value`` lines after the job
    finishes. Nothing is inferred: the returned values are exactly the numbers
    the cluster reported. Values are integers; a fractional counter would be
    rounded because the UI displays whole counts.
    """
    counters: Dict[str, int] = {}
    for line in (output or '').splitlines():
        match = _COUNTER_LINE_RE.match(line)
        if not match:
            continue
        key = _normalise_counter(match.group(1))
        try:
            counters[key] = int(float(match.group(2)))
        except ValueError:  # pragma: no cover - regex already constrains this
            continue
    return counters


def _parse_tracking_url(output: str) -> Optional[str]:
    match = _TRACKING_URL_RE.search(output or '')
    return match.group(1) if match else None


def _python_bin() -> str:
    if BaseConfig.effective_execution_mode() == 'wsl':
        return BaseConfig.WSL_PYTHON or 'python3'
    return os.environ.get('RAILGUARD_PYTHON', 'python3')


def _run_command(cmd, timeout: int, log: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Run a Hadoop CLI command natively or through WSL."""
    if BaseConfig.effective_execution_mode() == 'wsl':
        result = run_wsl(cmd, timeout=timeout, log=log)
        return {
            'returncode': result.get('returncode'),
            'stdout': result.get('stdout') or '',
            'stderr': result.get('stderr') or '',
            'ok': bool(result.get('ok')),
        }

    if log:
        log('$ ' + ' '.join(cmd))
    try:
        result = subprocess.run(  # fixed command plus argument array, no shell  # nosec B603
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise HadoopJobError(f'Hadoop command timed out after {timeout}s: {cmd[0]}') from exc
    except OSError as exc:
        raise HadoopJobError(f'Failed to launch Hadoop command {cmd[0]}: {exc}') from exc

    if log:
        for line in (result.stdout or '').splitlines()[-20:]:
            log(line)
        for line in (result.stderr or '').splitlines()[-20:]:
            log(line)
    return {
        'returncode': result.returncode,
        'stdout': result.stdout or '',
        'stderr': result.stderr or '',
        'ok': result.returncode == 0,
    }


def _hdfs(hdfs_bin: str, args, timeout: int, log=None) -> Dict[str, Any]:
    res = _run_command([hdfs_bin, 'dfs', *args], timeout, log)
    if res['returncode'] != 0:
        detail = (res['stderr'] or res['stdout'] or '').strip()
        raise HadoopJobError(f'HDFS command failed: {args} :: {detail[:400]}')
    return res


def _stage_scripts(job_id: str, timeout: int, log=None) -> list:
    """Copy the streaming scripts into a space-free WSL directory.

    The project path contains spaces, which Hadoop's ``-files`` option does not
    handle reliably. Staging under ``/tmp`` keeps the submitted arguments simple.
    """
    staging = f'/tmp/railguard_jobs/{job_id}'  # Linux path inside WSL; job_id is a generated UUID  # nosec B108
    res = _run_command(['mkdir', '-p', staging], timeout, log)
    if res['returncode'] != 0:
        raise HadoopJobError(f'Could not create WSL staging directory: {res["stderr"][:300]}')

    staged = []
    for script in ('mapper.py', 'reducer.py', 'protocols.py'):
        source = windows_to_wsl_path(_MAPREDUCE_DIR / script)
        destination = f'{staging}/{script}'
        copy = _run_command(['cp', source, destination], timeout, log)
        if copy['returncode'] != 0:
            raise HadoopJobError(
                f'Could not stage {script} in WSL: {short_error(copy, 300)}'
            )
        staged.append(destination)
    return staged


def _stage_input(job_id: str, raw_path: str, timeout: int, log=None) -> str:
    """Copy the dataset into a space-free WSL path before uploading to HDFS.

    ``hdfs dfs -put`` cannot open a local source whose path contains spaces,
    even when every argument is passed as a separate argv entry. The project
    lives under ``...\\project\\...`` on Windows, so the source is staged in
    ``/tmp/railguard_jobs/<job>`` first and the space-free copy is uploaded.
    """
    source = windows_to_wsl_path(raw_path)
    destination = f'/tmp/railguard_jobs/{job_id}/input.csv'  # Linux path inside WSL; job_id is a generated UUID  # nosec B108
    copy = _run_command(['cp', source, destination], timeout, log)
    if copy['returncode'] != 0:
        raise HadoopJobError(
            f'Could not stage input dataset in WSL: {short_error(copy, 300)}'
        )
    return destination


def kill_hadoop_job(hadoop_job_id: str, log: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Ask YARN to kill a job using the same execution mode as submission."""
    if not hadoop_job_id:
        raise HadoopJobError('No Hadoop job id supplied')
    hadoop = find_hadoop_bin('hadoop')
    if not hadoop:
        raise HadoopUnavailable('hadoop binary not found')
    return _run_command([hadoop, 'job', '-kill', hadoop_job_id], 30, log)


def run_hadoop_cleaning(
    dataset: Dict[str, Any],
    cleaning_config: Optional[Dict[str, Any]] = None,
    job_id: str = 'job',
    num_reducers: Optional[int] = None,
    log: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Submit a real Hadoop Streaming job and retrieve the cleaned CSV."""
    cleaning_config = cleaning_config or {}
    status = full_status()
    if not status['available']:
        raise HadoopUnavailable(status.get('detail') or 'Hadoop is not available')

    mode = status.get('execution_mode') or BaseConfig.effective_execution_mode()
    hadoop_bin = status.get('hadoop_bin') or find_hadoop_bin('hadoop')
    hdfs_bin = status.get('hdfs_bin') or find_hadoop_bin('hdfs')
    jar = find_streaming_jar()
    if not hadoop_bin or not hdfs_bin or not jar:
        raise HadoopUnavailable('Hadoop client binaries or streaming jar are missing')

    num_reducers = num_reducers or BaseConfig.MAPREDUCE_REDUCERS
    configured_reducers = num_reducers
    timeout = BaseConfig.HADOOP_JOB_TIMEOUT

    header = dataset.get('columns') or []
    schema = dataset.get('schema') or {}
    base = f"/railguard/jobs/{job_id}"
    input_dir = f'{base}/input'
    output_dir = f'{base}/output'

    # Ship scripts to the cluster nodes. On WSL we stage them in /tmp first so
    # spaces in the Windows project path never reach Hadoop's option parser.
    if mode == 'wsl':
        script_files = _stage_scripts(job_id, min(timeout, 60), log)
        local_input = _stage_input(job_id, dataset['raw_path'],
                                   min(timeout, 60), log)
    else:
        script_files = [
            str(_MAPREDUCE_DIR / 'mapper.py'),
            str(_MAPREDUCE_DIR / 'reducer.py'),
            str(_MAPREDUCE_DIR / 'protocols.py'),
        ]
        local_input = str(dataset['raw_path'])

    if log:
        log(f'Hadoop available via {mode}: {status["hadoop"].get("version")}')
    # Prepare HDFS locations. ``-rm -r -f`` is idempotent and removes a previous
    # attempt for the same job id only.
    _hdfs(hdfs_bin, ['-rm', '-r', '-f', base], timeout, log)
    _hdfs(hdfs_bin, ['-mkdir', '-p', input_dir], timeout, log)
    _hdfs(hdfs_bin, ['-put', '-f', local_input, f'{input_dir}/input.csv'], timeout, log)
    if log:
        log(f'Uploaded input to HDFS: {input_dir}/input.csv')

    cmdenv = build_cmdenv(header, schema, cleaning_config)
    cmd = [hadoop_bin, 'jar', jar]

    # YARN containers do not always inherit HADOOP_MAPRED_HOME, which makes the
    # ApplicationMaster unable to load MRAppMaster. Pass it explicitly so the
    # job works on a stock single-node WSL install that only sets HADOOP_HOME.
    if mode == 'wsl' and BaseConfig.WSL_HADOOP_HOME:
        mapred_home = BaseConfig.WSL_HADOOP_HOME.rstrip('/')
        for env_key in ('yarn.app.mapreduce.am.env',
                        'mapreduce.map.env',
                        'mapreduce.reduce.env'):
            cmd.extend(['-D', f'{env_key}=HADOOP_MAPRED_HOME={mapred_home}'])

    cmd.extend([
        '-files', ','.join(script_files),
        '-mapper', f'{_python_bin()} mapper.py',
        '-reducer', f'{_python_bin()} reducer.py',
        '-input', input_dir,
        '-output', output_dir,
        '-jobconf', f'mapreduce.job.reduces={num_reducers}',
    ])
    for key, val in cmdenv.items():
        cmd.extend(['-cmdenv', f'{key}={val}'])

    result = _run_command(cmd, timeout, log)
    combined = (result['stdout'] or '') + (result['stderr'] or '')
    match = _JOB_ID_RE.search(combined)
    hadoop_job_id = match.group(0) if match else None
    counters = _parse_counters(combined)
    tracking_url = _parse_tracking_url(combined)

    if result['returncode'] != 0:
        raise HadoopJobError(
            f'Hadoop Streaming job failed (exit {result["returncode"]}). '
            f'{(result["stderr"] or "").strip()[:800]}'
        )

    # Retrieve output. Hadoop's FsShell cannot write to paths containing spaces,
    # so on WSL we merge into a space-free /tmp location and copy it back.
    BaseConfig.ensure_dirs()
    interim = Path(BaseConfig.INTERIM_DIR) / f'{job_id}_mroutput.csv'
    try:
        interim.unlink()
    except FileNotFoundError:
        pass
    if mode == 'wsl':
        staged_output = f'/tmp/railguard_jobs/{job_id}/mroutput.csv'  # Linux path inside WSL; job_id is a generated UUID  # nosec B108
        _hdfs(hdfs_bin, ['-getmerge', output_dir, staged_output], timeout, log)
        copy = _run_command(
            ['cp', staged_output, windows_to_wsl_path(interim)], timeout, log
        )
        if copy['returncode'] != 0:
            raise HadoopJobError(
                f'Could not copy Hadoop output back to Windows: '
                f'{short_error(copy, 300)}'
            )
    else:
        _hdfs(hdfs_bin, ['-getmerge', output_dir, str(interim)], timeout, log)

    if not interim.exists() or interim.stat().st_size == 0:
        raise HadoopJobError('Hadoop job produced no output.')

    # Prepend the validated header to produce a valid CSV file.
    import csv
    rows = []
    with open(interim, 'r', encoding='utf-8', newline='') as fh:
        reader = csv.reader(fh)
        for row in reader:
            if not row:
                continue
            # Hadoop Streaming emits reducer stdout through TextOutputFormat,
            # which appends its key/value separator (a tab by default) even when
            # the reducer writes plain CSV. Cleaning collapses whitespace, so a
            # trailing tab here is always that artifact, never real data.
            if row[-1].endswith('\t'):
                row[-1] = row[-1].rstrip('\t')
            rows.append(row)
    if not rows:
        raise HadoopJobError('Hadoop output contained no data rows.')

    cleaned_path = Path(BaseConfig.PROCESSED_DIR) / f'{dataset["id"]}_cleaned.csv'
    with open(cleaned_path, 'w', encoding='utf-8', newline='') as fh:
        writer = csv.writer(fh, lineterminator='\n')
        writer.writerow(header)
        for row in rows:
            writer.writerow(row[:len(header)] + [''] * max(0, len(header) - len(row)))

    if log:
        log(f'Retrieved {len(rows)} cleaned rows from HDFS.')

    return {
        'mode': 'hadoop',
        'execution_mode': mode,
        'hadoop_job_id': hadoop_job_id,
        'cleaned_path': str(cleaned_path),
        'output_rows': len(rows),
        'tracking_url': tracking_url,
        'counters': counters,
        'num_mappers': counters.get('launched_map_tasks'),
        'num_reducers': counters.get('launched_reduce_tasks'),
        'configured_reducers': configured_reducers,
        'input_bytes': counters.get('bytes_read'),
        'output_bytes': counters.get('bytes_written'),
        'hdfs': {
            'base': base,
            'input': input_dir,
            'input_file': f'{input_dir}/input.csv',
            'output': output_dir,
        },
        'logs': '\n'.join([ln for ln in combined.splitlines() if ln.strip()])[-4000:],
    }
