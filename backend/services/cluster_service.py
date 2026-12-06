"""Real Hadoop cluster monitoring (Feature 07).

Everything reported here is read from the live cluster with read-only Hadoop
commands. When HDFS or YARN is unreachable the payload says so and contains no
invented metrics. Results are cached briefly because every probe launches a
Hadoop client JVM (through WSL on Windows).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import re
import threading
import time
from typing import Any, Dict, List, Optional

from backend.core.config import BaseConfig
from backend.integrations.hadoop.hadoop_command import run_hadoop_command
from backend.integrations.hadoop.hadoop_health import find_hadoop_bin
from backend.integrations.hadoop.wsl_adapter import short_error

CACHE_TTL_SECONDS = 20
PROBE_TIMEOUT = 60
MAX_APPLICATIONS = 100
DEFAULT_APPLICATIONS = 25
ACTIVE_STATES = {'NEW', 'NEW_SAVING', 'SUBMITTED', 'ACCEPTED', 'RUNNING'}
NODE_STATES = {
    'NEW', 'RUNNING', 'UNHEALTHY', 'DECOMMISSIONED', 'LOST', 'REBOOTED',
    'SHUTDOWN', 'DECOMMISSIONING',
}
_SIZE_RE = re.compile(r'^(-?\d+(?:\.\d+)?)\s*([KMGTP]?B)?$', re.IGNORECASE)
_UNITS = {'B': 1, 'KB': 1024, 'MB': 1024 ** 2, 'GB': 1024 ** 3,
          'TB': 1024 ** 4, 'PB': 1024 ** 5}

_CACHE_LOCK = threading.Lock()
_CACHE: Optional[tuple] = None


class ClusterError(Exception):
    """Raised for an invalid cluster-monitoring request."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def clear_cache() -> None:
    global _CACHE
    with _CACHE_LOCK:
        _CACHE = None


# ---------------------------------------------------------------------------
# Value parsers
# ---------------------------------------------------------------------------
def _to_bytes(value: Any) -> Optional[int]:
    """Parse ``7496354 (7.15 MB)`` or ``946.74 GB`` into bytes."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    token = text.split()[0]
    match = _SIZE_RE.match(token)
    if not match:
        return None
    try:
        number = float(match.group(1))
    except ValueError:
        return None
    unit = (match.group(2) or 'B').upper()
    return int(number * _UNITS.get(unit, 1))


def _to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(str(value).strip().rstrip('%'))
    except ValueError:
        return None


def _to_int(value: Any) -> Optional[int]:
    number = _to_float(value)
    return int(number) if number is not None else None


def _field(block: str, name: str) -> Optional[str]:
    pattern = re.compile(
        r'^\s*' + re.escape(name) + r'\s*:\s*(.+?)\s*$', re.MULTILINE
    )
    match = pattern.search(block or '')
    return match.group(1).strip() if match else None


def _size_field(block: str, name: str) -> Optional[int]:
    return _to_bytes(_field(block, name))


def _percent_field(block: str, name: str) -> Optional[float]:
    return _to_float(_field(block, name))


# ---------------------------------------------------------------------------
# HDFS parsers
# ---------------------------------------------------------------------------
def _empty_hdfs(detail: Optional[str] = None) -> Dict[str, Any]:
    return {
        'available': False,
        'detail': detail,
        'safe_mode': None,
        'capacity_bytes': None,
        'present_capacity_bytes': None,
        'used_bytes': None,
        'remaining_bytes': None,
        'used_percent': None,
        'remaining_percent': None,
        'blocks': {
            'under_replicated': None,
            'corrupt_replicas': None,
            'missing': None,
            'missing_with_replication_1': None,
            'pending_deletion': None,
        },
        'live_count': 0,
        'dead_count': 0,
        'datanodes': [],
    }


def _parse_datanode(block: str) -> Dict[str, Any]:
    return {
        'name': _field(block, 'Name'),
        'hostname': _field(block, 'Hostname'),
        'decommission_status': _field(block, 'Decommission Status'),
        'capacity_bytes': _size_field(block, 'Configured Capacity'),
        'used_bytes': _size_field(block, 'DFS Used'),
        'non_dfs_used_bytes': _size_field(block, 'Non DFS Used'),
        'remaining_bytes': _size_field(block, 'DFS Remaining'),
        'used_percent': _percent_field(block, 'DFS Used%'),
        'remaining_percent': _percent_field(block, 'DFS Remaining%'),
        'blocks': _to_int(_field(block, 'Num of Blocks')),
        'last_contact': _field(block, 'Last contact'),
    }


def parse_dfsadmin_report(text: str) -> Dict[str, Any]:
    """Parse ``hdfs dfsadmin -report`` into real cluster capacity and nodes."""
    text = text or ''
    header = text.split('Live datanodes', 1)[0]
    result = _empty_hdfs()
    result['capacity_bytes'] = _size_field(header, 'Configured Capacity')
    result['present_capacity_bytes'] = _size_field(header, 'Present Capacity')
    result['used_bytes'] = _size_field(header, 'DFS Used')
    result['remaining_bytes'] = _size_field(header, 'DFS Remaining')
    result['used_percent'] = _percent_field(header, 'DFS Used%')
    if result['remaining_bytes'] and result['present_capacity_bytes']:
        result['remaining_percent'] = round(
            result['remaining_bytes'] / result['present_capacity_bytes'] * 100, 2
        )

    result['blocks'] = {
        'under_replicated': _to_int(_field(header, 'Under replicated blocks')),
        'corrupt_replicas': _to_int(_field(header, 'Blocks with corrupt replicas')),
        'missing': _to_int(_field(header, 'Missing blocks')),
        'missing_with_replication_1': _to_int(
            _field(header, 'Missing blocks (with replication factor 1)')
        ),
        'pending_deletion': _to_int(_field(header, 'Pending deletion blocks')),
    }

    live = re.search(r'Live datanodes \((\d+)\)', text)
    dead = re.search(r'Dead datanodes \((\d+)\)', text)
    result['live_count'] = int(live.group(1)) if live else 0
    result['dead_count'] = int(dead.group(1)) if dead else 0

    starts = [match.start() for match in re.finditer(r'^Name:\s*', text, re.MULTILINE)]
    datanodes: List[Dict[str, Any]] = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(text)
        block = text[start:end].split('Dead datanodes', 1)[0]
        node = _parse_datanode(block)
        if node['name']:
            datanodes.append(node)
    result['datanodes'] = datanodes
    result['parsed'] = result['capacity_bytes'] is not None or bool(datanodes)
    return result


def parse_safemode(text: str) -> Optional[str]:
    match = re.search(r'Safe mode is\s+(ON|OFF)', text or '', re.IGNORECASE)
    return match.group(1).upper() if match else None


# ---------------------------------------------------------------------------
# YARN parsers
# ---------------------------------------------------------------------------
def _parse_resources(value: Optional[str]) -> tuple:
    match = re.search(r'<memory:(\d+),\s*vCores:(\d+)>', value or '')
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))


def parse_yarn_nodes(text: str) -> Dict[str, Any]:
    """Parse ``yarn node -list -showDetails`` into NodeManager rows."""
    text = text or ''
    total_match = re.search(r'Total Nodes:\s*(\d+)', text)
    nodes: List[Dict[str, Any]] = []
    lines = text.splitlines()
    header_index = next(
        (i for i, line in enumerate(lines)
         if 'Node-Id' in line and 'Node-State' in line),
        None,
    )
    if header_index is not None:
        for line in lines[header_index + 1:]:
            if line.strip().startswith('Detailed Node Information'):
                break
            parts = line.split()
            if len(parts) < 4 or parts[1] not in NODE_STATES:
                continue
            nodes.append({
                'id': parts[0],
                'state': parts[1],
                'http_address': parts[2],
                'containers': _to_int(parts[3]) or 0,
                'memory_configured_mb': None,
                'vcores_configured': None,
                'memory_allocated_mb': None,
                'vcores_allocated': None,
                'labels': None,
            })

    details = text.split('Detailed Node Information', 1)
    detail_text = details[1] if len(details) > 1 else ''
    configured = re.findall(r'Configured Resources\s*:\s*(.+)', detail_text)
    allocated = re.findall(r'Allocated Resources\s*:\s*(.+)', detail_text)
    labels = re.findall(r'Node-Labels\s*:\s*(.*)', detail_text)
    if len(configured) == len(nodes):
        for index, node in enumerate(nodes):
            memory, vcores = _parse_resources(configured[index])
            node['memory_configured_mb'] = memory
            node['vcores_configured'] = vcores
            if index < len(allocated):
                memory, vcores = _parse_resources(allocated[index])
                node['memory_allocated_mb'] = memory
                node['vcores_allocated'] = vcores
            if index < len(labels):
                node['labels'] = labels[index].strip() or None

    states = [node['state'] for node in nodes]
    return {
        'total_nodes': int(total_match.group(1)) if total_match else len(nodes),
        'nodes': nodes,
        'running_nodes': states.count('RUNNING'),
        'unhealthy_nodes': states.count('UNHEALTHY'),
        'decommissioned_nodes': states.count('DECOMMISSIONED'),
        'lost_nodes': states.count('LOST'),
    }


def parse_yarn_apps(text: str) -> List[Dict[str, Any]]:
    """Parse ``yarn application -list`` rows, keeping names with spaces."""
    apps: List[Dict[str, Any]] = []
    for line in (text or '').splitlines():
        match = re.match(r'^\s*(application_\d+_\d+)\s+(.+?)\s*$', line)
        if not match:
            continue
        application_id = match.group(1)
        parts = match.group(2).split()
        if len(parts) < 8:
            continue
        # name (may contain spaces), type, user, queue, state, final, progress, url
        tail = parts[-4:]
        head = parts[:-4]
        if len(head) < 4:
            continue
        name = ' '.join(head[:-3])
        apps.append({
            'id': application_id,
            'name': name,
            'type': head[-3],
            'user': head[-2],
            'queue': head[-1],
            'state': tail[0].upper(),
            'final_state': tail[1].upper(),
            'progress': _to_int(tail[2]),
            'tracking_url': None if tail[3] in ('N/A', 'n/a', '-') else tail[3],
        })
    apps.sort(key=_app_sort_key, reverse=True)
    return apps


def _app_sort_key(app: Dict[str, Any]) -> tuple:
    match = re.search(r'_(\d+)$', app.get('id') or '')
    return (int(match.group(1)) if match else 0, app.get('id') or '')


def count_apps(apps: List[Dict[str, Any]]) -> Dict[str, int]:
    states = [str(app.get('state') or '').upper() for app in apps]
    return {
        'total': len(apps),
        'active': sum(1 for state in states if state in ACTIVE_STATES),
        'running': states.count('RUNNING'),
        'accepted': states.count('ACCEPTED'),
        'submitted': states.count('SUBMITTED'),
        'finished': states.count('FINISHED'),
        'failed': states.count('FAILED'),
        'killed': states.count('KILLED'),
    }


def parse_queue_status(text: str) -> Dict[str, Any]:
    """Parse ``yarn queue -status default``."""
    text = text or ''
    if not text.strip():
        return {'available': False, 'detail': 'queue status unavailable'}
    return {
        'available': True,
        'detail': None,
        'scheduler': _field(text, 'Scheduler Name'),
        'name': _field(text, 'Queue Name'),
        'path': _field(text, 'Queue Path'),
        'state': _field(text, 'State'),
        'capacity_percent': _percent_field(text, 'Capacity'),
        'current_capacity_percent': _percent_field(text, 'Current Capacity'),
        'maximum_capacity_percent': _percent_field(text, 'Maximum Capacity'),
        'preemption': _field(text, 'Preemption'),
    }


# ---------------------------------------------------------------------------
# Live probes
# ---------------------------------------------------------------------------
def _run_hadoop(binary: str, args: List[str], timeout: int = PROBE_TIMEOUT) -> Dict[str, Any]:
    """Run a read-only Hadoop client command in the active execution mode."""
    # Process execution stays inside the Hadoop integration; the service layer
    # never imports subprocess (enforced by tests/architecture).
    return run_hadoop_command(binary, args, timeout=timeout)


def _hdfs_snapshot() -> Dict[str, Any]:
    try:
        report = _run_hadoop('hdfs', ['dfsadmin', '-report'])
        safe = _run_hadoop('hdfs', ['dfsadmin', '-safemode', 'get'], timeout=30)
        if not report.get('ok'):
            return _empty_hdfs(short_error(report))
        parsed = parse_dfsadmin_report(report.get('stdout') or '')
        if not parsed.get('parsed'):
            return _empty_hdfs('HDFS report was empty')
        parsed['available'] = True
        parsed['detail'] = 'HDFS NameNode reachable'
        parsed['safe_mode'] = (
            parse_safemode(safe.get('stdout') or '') if safe.get('ok') else None
        )
        parsed['safe_mode_detail'] = None if safe.get('ok') else short_error(safe)
        return parsed
    except Exception as exc:  # noqa: BLE001 - a probe must never crash the endpoint
        return _empty_hdfs(f'HDFS probe failed: {exc}')


def _empty_yarn(detail: Optional[str] = None) -> Dict[str, Any]:
    return {
        'available': False,
        'detail': detail,
        'total_nodes': 0,
        'running_nodes': 0,
        'unhealthy_nodes': 0,
        'decommissioned_nodes': 0,
        'lost_nodes': 0,
        'nodes': [],
        'queue': {'available': False, 'detail': 'queue status unavailable'},
        'applications': [],
        'application_counts': count_apps([]),
        'application_detail': None,
    }


def _yarn_snapshot() -> Dict[str, Any]:
    try:
        nodes = _run_hadoop('yarn', ['node', '-list', '-showDetails'])
        apps = _run_hadoop('yarn', ['application', '-list', '-appStates', 'ALL'])
        queue = _run_hadoop('yarn', ['queue', '-status', 'default'], timeout=45)
        if not nodes.get('ok'):
            result = _empty_yarn(short_error(nodes))
            if apps.get('ok'):
                parsed_apps = parse_yarn_apps(apps.get('stdout') or '')
                result['applications'] = parsed_apps[:50]
                result['application_counts'] = count_apps(parsed_apps)
            return result

        result = _empty_yarn()
        result.update(parse_yarn_nodes(nodes.get('stdout') or ''))
        result['available'] = True
        result['detail'] = 'YARN ResourceManager reachable'
        if apps.get('ok'):
            parsed_apps = parse_yarn_apps(apps.get('stdout') or '')
            result['applications'] = parsed_apps[:50]
            result['application_counts'] = count_apps(parsed_apps)
        else:
            result['application_detail'] = short_error(apps)
        if queue.get('ok'):
            result['queue'] = parse_queue_status(queue.get('stdout') or '')
        else:
            result['queue'] = {'available': False, 'detail': short_error(queue)}
        return result
    except Exception as exc:  # noqa: BLE001
        return _empty_yarn(f'YARN probe failed: {exc}')


# ---------------------------------------------------------------------------
# Warnings
# ---------------------------------------------------------------------------
def _warnings(hdfs: Dict[str, Any], yarn: Dict[str, Any]) -> List[Dict[str, str]]:
    warnings: List[Dict[str, str]] = []
    if not hdfs.get('available'):
        warnings.append({
            'level': 'danger',
            'code': 'hdfs_unavailable',
            'message': f"HDFS is unavailable: {hdfs.get('detail') or 'not reachable'}",
        })
    else:
        if hdfs.get('safe_mode') == 'ON':
            warnings.append({
                'level': 'warning',
                'code': 'safe_mode',
                'message': 'HDFS is in safe mode; writes are blocked until it leaves safe mode.',
            })
        blocks = hdfs.get('blocks') or {}
        missing = blocks.get('missing') or 0
        corrupt = blocks.get('corrupt_replicas') or 0
        under = blocks.get('under_replicated') or 0
        if missing:
            warnings.append({
                'level': 'danger',
                'code': 'missing_blocks',
                'message': f'{missing:,} HDFS block(s) are missing.',
            })
        if corrupt:
            warnings.append({
                'level': 'danger',
                'code': 'corrupt_blocks',
                'message': f'{corrupt:,} HDFS block(s) have corrupt replicas.',
            })
        if under:
            warnings.append({
                'level': 'warning',
                'code': 'under_replicated_blocks',
                'message': f'{under:,} HDFS block(s) are under-replicated.',
            })
        if (hdfs.get('dead_count') or 0) > 0:
            warnings.append({
                'level': 'danger',
                'code': 'dead_datanodes',
                'message': f"{hdfs['dead_count']:,} DataNode(s) are dead.",
            })
        remaining = hdfs.get('remaining_percent')
        if remaining is not None and remaining < 10:
            warnings.append({
                'level': 'warning',
                'code': 'low_capacity',
                'message': f'HDFS has only {remaining:.1f}% capacity remaining.',
            })

    if not yarn.get('available'):
        warnings.append({
            'level': 'danger',
            'code': 'yarn_unavailable',
            'message': f"YARN is unavailable: {yarn.get('detail') or 'not reachable'}",
        })
    else:
        if (yarn.get('unhealthy_nodes') or 0) > 0:
            warnings.append({
                'level': 'warning',
                'code': 'unhealthy_nodes',
                'message': f"{yarn['unhealthy_nodes']:,} NodeManager(s) are unhealthy.",
            })
        if (yarn.get('decommissioned_nodes') or 0) > 0:
            warnings.append({
                'level': 'warning',
                'code': 'decommissioned_nodes',
                'message': f"{yarn['decommissioned_nodes']:,} NodeManager(s) are decommissioned.",
            })
        if (yarn.get('total_nodes') or 0) == 0:
            warnings.append({
                'level': 'warning',
                'code': 'no_nodemanagers',
                'message': 'The ResourceManager reports no NodeManagers.',
            })
    return warnings


# ---------------------------------------------------------------------------
# Public payloads
# ---------------------------------------------------------------------------
def overview(refresh: bool = False) -> Dict[str, Any]:
    """Return a live, read-only snapshot of HDFS and YARN."""
    global _CACHE
    with _CACHE_LOCK:
        now = time.monotonic()
        if not refresh and _CACHE and (now - _CACHE[0]) < CACHE_TTL_SECONDS:
            return _CACHE[1]

        with ThreadPoolExecutor(max_workers=2) as pool:
            hdfs_future = pool.submit(_hdfs_snapshot)
            yarn_future = pool.submit(_yarn_snapshot)
            hdfs = hdfs_future.result()
            yarn = yarn_future.result()

        warnings = _warnings(hdfs, yarn)
        available = bool(hdfs.get('available') and yarn.get('available'))
        if available:
            detail = 'HDFS and YARN are reachable'
        else:
            reasons = [warning['message'] for warning in warnings
                       if warning['code'] in ('hdfs_unavailable', 'yarn_unavailable')]
            detail = '; '.join(reasons) or 'Hadoop cluster is not reachable'

        data = {
            'available': available,
            'detail': detail,
            'execution_mode': BaseConfig.effective_execution_mode(),
            'checked_at': _now(),
            'cache_ttl_seconds': CACHE_TTL_SECONDS,
            'binaries': {
                'hadoop': bool(find_hadoop_bin('hadoop')),
                'hdfs': bool(find_hadoop_bin('hdfs')),
                'yarn': bool(find_hadoop_bin('yarn')),
            },
            'hdfs': hdfs,
            'yarn': yarn,
            'warnings': warnings,
        }
        _CACHE = (time.monotonic(), data)
        return data


def nodes(refresh: bool = False) -> Dict[str, Any]:
    snapshot = overview(refresh=refresh)
    hdfs = snapshot['hdfs']
    yarn = snapshot['yarn']
    return {
        'available': snapshot['available'],
        'detail': snapshot['detail'],
        'checked_at': snapshot['checked_at'],
        'cache_ttl_seconds': snapshot['cache_ttl_seconds'],
        'hdfs': {
            'available': hdfs['available'],
            'detail': hdfs['detail'],
            'safe_mode': hdfs.get('safe_mode'),
            'live_count': hdfs.get('live_count', 0),
            'dead_count': hdfs.get('dead_count', 0),
            'datanodes': hdfs.get('datanodes', []),
        },
        'yarn': {
            'available': yarn['available'],
            'detail': yarn['detail'],
            'total_nodes': yarn.get('total_nodes', 0),
            'running_nodes': yarn.get('running_nodes', 0),
            'unhealthy_nodes': yarn.get('unhealthy_nodes', 0),
            'decommissioned_nodes': yarn.get('decommissioned_nodes', 0),
            'lost_nodes': yarn.get('lost_nodes', 0),
            'nodes': yarn.get('nodes', []),
        },
        'warnings': snapshot['warnings'],
    }


def applications(
    limit: int = DEFAULT_APPLICATIONS,
    state: str = 'all',
    refresh: bool = False,
) -> Dict[str, Any]:
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        raise ClusterError('limit must be an integer.')
    if limit < 1 or limit > MAX_APPLICATIONS:
        raise ClusterError(f'limit must be between 1 and {MAX_APPLICATIONS}.')
    state = (state or 'all').strip().lower()
    if state not in ('all', 'active'):
        raise ClusterError("state must be 'all' or 'active'.")

    snapshot = overview(refresh=refresh)
    yarn = snapshot['yarn']
    parsed = list(yarn.get('applications') or [])
    if state == 'active':
        parsed = [app for app in parsed if app.get('state') in ACTIVE_STATES]
    selected = parsed[:limit]
    return {
        'available': yarn.get('available'),
        'detail': yarn.get('detail'),
        'checked_at': snapshot['checked_at'],
        'cache_ttl_seconds': snapshot['cache_ttl_seconds'],
        'state': state,
        'count': len(selected),
        'total': len(parsed),
        'counts': count_apps(parsed),
        'applications': selected,
    }


def meta() -> Dict[str, Any]:
    return {
        'name': 'Hadoop Cluster Monitoring',
        'description': (
            'Read-only live monitoring of the Hadoop cluster. HDFS capacity, block '
            'health, safe mode and DataNodes come from hdfs dfsadmin -report. YARN '
            'NodeManagers, queue state and applications come from the ResourceManager '
            'client commands. Nothing is simulated and no write command is used.'
        ),
        'read_only': True,
        'cache_ttl_seconds': CACHE_TTL_SECONDS,
        'probe_timeout_seconds': PROBE_TIMEOUT,
        'execution_mode': BaseConfig.effective_execution_mode(),
        'endpoints': [
            {'method': 'GET', 'path': '/api/v1/cluster/meta',
             'purpose': 'Capabilities, probe commands and cache policy'},
            {'method': 'GET', 'path': '/api/v1/cluster/overview',
             'purpose': 'HDFS + YARN snapshot with warnings (`refresh=1` bypasses cache)'},
            {'method': 'GET', 'path': '/api/v1/cluster/nodes',
             'purpose': 'DataNodes and NodeManagers with live state'},
            {'method': 'GET', 'path': '/api/v1/cluster/applications',
             'purpose': 'YARN applications (`limit`, `state=all|active`)'},
        ],
        'probes': [
            {'id': 'hdfs_report', 'binary': 'hdfs',
             'command': 'hdfs dfsadmin -report',
             'purpose': 'Capacity, block health, live/dead DataNodes'},
            {'id': 'hdfs_safemode', 'binary': 'hdfs',
             'command': 'hdfs dfsadmin -safemode get',
             'purpose': 'Current HDFS safe-mode state'},
            {'id': 'yarn_nodes', 'binary': 'yarn',
             'command': 'yarn node -list -showDetails',
             'purpose': 'NodeManager state, containers and resources'},
            {'id': 'yarn_apps', 'binary': 'yarn',
             'command': 'yarn application -list -appStates ALL',
             'purpose': 'Application state, progress and tracking URL'},
            {'id': 'yarn_queue', 'binary': 'yarn',
             'command': 'yarn queue -status default',
             'purpose': 'Scheduler and queue capacity'},
        ],
        'warning_levels': ['warning', 'danger'],
        'notes': [
            'Every value is read from the cluster at request time and cached briefly.',
            'Unreachable components are reported as unavailable with a reason.',
            'No HDFS or YARN write/administration command is used.',
        ],
    }
