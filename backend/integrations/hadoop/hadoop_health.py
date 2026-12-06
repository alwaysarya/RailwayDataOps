"""Real Hadoop / HDFS / YARN health detection.

Nothing is assumed: every status below comes from actually probing the host.
On Windows the project usually talks to Hadoop inside WSL2, so the probes are
routed through :mod:`backend.integrations.hadoop.wsl_adapter` instead of trying
to execute Linux binaries directly. When a component is not installed or not
running the status is reported as unavailable rather than being faked.
"""
from __future__ import annotations

import glob
import os
import shutil
import socket
import subprocess  # Hadoop/WSL adapter; argument arrays, never shell=True  # nosec B404
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.core.config import BaseConfig
from backend.integrations.hadoop.wsl_adapter import (
    environment_diagnostics,
    find_linux_files,
    is_windows,
    linux_file_exists,
    run_wsl,
    short_error,
    tcp_check,
    which_linux,
    wsl_available,
)

# Native (non-WSL) install locations. Never add Windows paths for a WSL install
# here: WSL paths are handled through the adapter and WSL_HADOOP_HOME.
_COMMON_HADOOP_HOMES = [
    '/usr/local/hadoop',
    '/opt/hadoop',
    '/usr/hadoop',
]

_STATUS_TTL = 90.0
_STATUS_CACHE: Optional[tuple] = None

_PROBE_LOCK = threading.Lock()
_REFRESH_LOCK = threading.Lock()
_REFRESH_THREAD: Optional[threading.Thread] = None

_BIN_TTL = 30.0
_BIN_CACHE: Dict[str, tuple] = {}


def _mode() -> str:
    """Return ``wsl`` or ``native`` for the current configuration."""
    return BaseConfig.effective_execution_mode()


def _native_homes() -> List[str]:
    homes = [BaseConfig.HADOOP_HOME, os.environ.get('HADOOP_HOME', '')]
    homes.extend(_COMMON_HADOOP_HOMES)
    seen: List[str] = []
    for home in homes:
        if home and home not in seen:
            seen.append(home)
    return seen


def _run(cmd: List[str], timeout: int = 15) -> Dict[str, Any]:
    """Run a native command and normalise the result."""
    try:
        result = subprocess.run(  # fixed command plus argument array, no shell  # nosec B603
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
        )
        return {
            'ok': result.returncode == 0,
            'stdout': (result.stdout or '').strip(),
            'stderr': (result.stderr or '').strip(),
            'returncode': result.returncode,
        }
    except FileNotFoundError:
        return {'ok': False, 'stdout': '', 'stderr': 'not found', 'returncode': None}
    except subprocess.TimeoutExpired:
        return {'ok': False, 'stdout': '', 'stderr': 'timeout', 'returncode': None}
    except Exception as exc:  # noqa: BLE001
        return {'ok': False, 'stdout': '', 'stderr': str(exc), 'returncode': None}


def _run_linux(cmd: List[str], timeout: Optional[int] = None) -> Dict[str, Any]:
    """Run a command inside WSL and normalise the result."""
    timeout = timeout or BaseConfig.HADOOP_PROBE_TIMEOUT
    result = run_wsl(cmd, timeout=timeout)
    return {
        'ok': bool(result.get('ok')),
        'stdout': (result.get('stdout') or '').strip(),
        'stderr': (result.get('stderr') or '').strip(),
        'returncode': result.get('returncode'),
    }


def _tcp_probe(address: str, timeout: float = 2.0) -> Dict[str, Any]:
    """Fast reachability check before running a potentially slow CLI probe."""
    if not address:
        return {'reachable': True, 'detail': 'no address configured'}
    if _mode() == 'wsl':
        return tcp_check(address, timeout=timeout)

    host, _, port = address.partition(':')
    host = host.strip() or '127.0.0.1'
    port = port.strip() or '0'
    if host in ('0.0.0.0', '*'):  # normalising a probe address, not binding a socket  # nosec B104
        host = '127.0.0.1'
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return {'reachable': True, 'detail': 'listening'}
    except Exception as exc:  # noqa: BLE001
        return {'reachable': False, 'detail': str(exc)}


def _cached_bin(name: str) -> tuple:
    """Return ``(hit, value)`` for a cached lookup.

    A negative result (``None``) is cached too, so ``hit`` distinguishes "not
    found recently" from "never looked up" while the TTL lets a transient WSL
    outage recover on its own instead of sticking until a restart.
    """
    cached = _BIN_CACHE.get(name)
    if cached and (time.monotonic() - cached[1]) < _BIN_TTL:
        return True, cached[0]
    _BIN_CACHE.pop(name, None)
    return False, None


def _store_bin(name: str, value: Optional[str]) -> Optional[str]:
    _BIN_CACHE[name] = (value, time.monotonic())
    return value


def _wsl_hadoop_bin(name: str) -> Optional[str]:
    cache_key = f'wsl:{name}'
    hit, cached = _cached_bin(cache_key)
    if hit:
        return cached
    home = BaseConfig.WSL_HADOOP_HOME
    if not home:
        return _store_bin(cache_key, None)
    candidate = f'{home.rstrip("/")}/bin/{name}'
    if linux_file_exists(candidate):
        return _store_bin(cache_key, candidate)
    found = which_linux(name)
    return _store_bin(cache_key, found)


def find_hadoop_bin(name: str) -> Optional[str]:
    """Locate a Hadoop binary (hadoop/hdfs/yarn) in the active execution mode."""
    if _mode() == 'wsl':
        return _wsl_hadoop_bin(name)

    found = shutil.which(name)
    if found:
        return found
    for home in _native_homes():
        for candidate in (Path(home) / 'bin' / name,
                          Path(home) / 'bin' / f'{name}.cmd',
                          Path(home) / 'bin' / f'{name}.bat'):
            if candidate.exists():
                return str(candidate)
    return None


def _wsl_streaming_jar() -> Optional[str]:
    cache_key = 'wsl:streaming_jar'
    hit, cached = _cached_bin(cache_key)
    if hit:
        return cached
    home = BaseConfig.WSL_HADOOP_HOME
    if not home:
        return _store_bin(cache_key, None)
    home = home.rstrip('/')
    directories = [
        f'{home}/share/hadoop/tools/lib',
        f'{home}/share/hadoop/mapreduce',
    ]
    matches: List[str] = []
    for directory in directories:
        matches.extend(find_linux_files(directory, 'hadoop-streaming-*.jar'))
    matches = sorted(set(matches))
    return _store_bin(cache_key, matches[-1] if matches else None)


def find_streaming_jar() -> Optional[str]:
    """Locate the hadoop-streaming jar in the active execution mode."""
    if _mode() == 'wsl':
        explicit = BaseConfig.HADOOP_STREAMING_JAR
        if explicit and linux_file_exists(explicit):
            return explicit
        return _wsl_streaming_jar()

    explicit = BaseConfig.HADOOP_STREAMING_JAR or os.environ.get('HADOOP_STREAMING_JAR', '')
    if explicit and Path(explicit).exists():
        return explicit
    for home in _native_homes():
        pattern = str(Path(home) / 'share' / 'hadoop' / 'tools' / 'lib' / 'hadoop-streaming-*.jar')
        matches = sorted(glob.glob(pattern))
        if matches:
            return matches[-1]
    return None


def java_status() -> Dict[str, Any]:
    """Probe Java in the active execution mode."""
    timeout = BaseConfig.HADOOP_PROBE_TIMEOUT
    if _mode() == 'wsl':
        if not wsl_available():
            return {'available': False, 'version': None, 'path': None,
                    'detail': 'WSL is not reachable'}
        candidates: List[str] = []
        if BaseConfig.WSL_JAVA_HOME:
            candidates.append(f'{BaseConfig.WSL_JAVA_HOME.rstrip("/")}/bin/java')
        found = which_linux('java')
        if found:
            candidates.append(found)
        if not candidates:
            return {'available': False, 'version': None, 'path': None,
                    'detail': 'java not found in WSL'}
        last_error = 'java not found in WSL'
        for java in candidates:
            res = _run_linux([java, '-version'], timeout=timeout)
            text = (res['stderr'] or res['stdout']).splitlines()
            if res['ok'] and text:
                return {'available': True, 'version': text[0].strip(), 'path': java}
            last_error = short_error(res) if not res['ok'] else 'no version output'
        return {'available': False, 'version': None, 'path': candidates[0],
                'detail': last_error}

    java = shutil.which('java')
    if not java and BaseConfig.JAVA_HOME:
        candidate = Path(BaseConfig.JAVA_HOME) / 'bin' / 'java'
        java = str(candidate) if candidate.exists() else None
    if not java:
        return {'available': False, 'version': None, 'path': None}
    res = _run([java, '-version'])
    text = (res['stderr'] or res['stdout']).splitlines()
    version = text[0] if text else None
    return {'available': res['ok'], 'version': version, 'path': java}


def hadoop_version() -> Dict[str, Any]:
    """Probe the Hadoop client in the active execution mode."""
    hadoop = find_hadoop_bin('hadoop')
    if not hadoop:
        detail = ('hadoop binary not found in WSL' if _mode() == 'wsl'
                  else 'hadoop binary not found')
        return {'available': False, 'version': None, 'path': None, 'detail': detail}
    res = (_run_linux([hadoop, 'version']) if _mode() == 'wsl'
           else _run([hadoop, 'version']))
    text = (res['stdout'] or res['stderr'])
    version = None
    for line in text.splitlines():
        if 'Hadoop' in line:
            version = line.strip()
            break
    return {
        'available': res['ok'],
        'version': version,
        'path': hadoop,
        'detail': None if res['ok'] else short_error(res),
    }


def hdfs_status() -> Dict[str, Any]:
    """Probe HDFS connectivity in the active execution mode."""
    hdfs = find_hadoop_bin('hdfs')
    if not hdfs:
        return {'available': False, 'detail': 'hdfs binary not found'}
    probe = _tcp_probe(BaseConfig.HDFS_NAMENODE_ADDRESS)
    if not probe['reachable']:
        return {
            'available': False,
            'detail': f"NameNode {BaseConfig.HDFS_NAMENODE_ADDRESS} not reachable: {probe['detail']}",
        }
    timeout = BaseConfig.HADOOP_PROBE_TIMEOUT
    # A cheap connectivity probe: list root of the filesystem.
    res = (_run_linux([hdfs, 'dfs', '-ls', '/'], timeout=timeout) if _mode() == 'wsl'
           else _run([hdfs, 'dfs', '-ls', '/'], timeout=timeout))
    return {
        'available': res['ok'],
        'detail': 'HDFS reachable' if res['ok'] else short_error(res),
    }


def yarn_status() -> Dict[str, Any]:
    """Probe YARN ResourceManager connectivity in the active execution mode."""
    yarn = find_hadoop_bin('yarn')
    if not yarn:
        return {'available': False, 'detail': 'yarn binary not found'}
    probe = _tcp_probe(BaseConfig.YARN_RM_ADDRESS)
    if not probe['reachable']:
        return {
            'available': False,
            'detail': f"ResourceManager {BaseConfig.YARN_RM_ADDRESS} not reachable: {probe['detail']}",
        }
    timeout = BaseConfig.HADOOP_PROBE_TIMEOUT
    res = (_run_linux([yarn, 'application', '-list'], timeout=timeout) if _mode() == 'wsl'
           else _run([yarn, 'application', '-list'], timeout=timeout))
    return {
        'available': res['ok'],
        'detail': 'ResourceManager reachable' if res['ok'] else short_error(res),
    }


def _status_signature() -> tuple:
    return (
        _mode(),
        BaseConfig.WSL_DISTRO,
        BaseConfig.WSL_USER,
        BaseConfig.WSL_HADOOP_HOME,
        BaseConfig.WSL_JAVA_HOME,
        BaseConfig.WSL_HADOOP_CONF_DIR,
        BaseConfig.HADOOP_HOME,
        BaseConfig.HADOOP_STREAMING_JAR,
        BaseConfig.HDFS_NAMENODE_ADDRESS,
        BaseConfig.YARN_RM_ADDRESS,
        BaseConfig.ENABLE_HADOOP_INTEGRATION,
    )


def clear_status_cache() -> None:
    """Forget cached probe results (used by the Settings refresh button/tests)."""
    global _STATUS_CACHE
    _STATUS_CACHE = None
    _BIN_CACHE.clear()


def full_status(force: bool = False) -> Dict[str, Any]:
    """Return an honest snapshot of the Hadoop environment."""
    global _STATUS_CACHE
    signature = _status_signature()
    now = time.monotonic()
    if (not force and _STATUS_CACHE is not None
            and _STATUS_CACHE[0] == signature
            and (now - _STATUS_CACHE[1]) < _STATUS_TTL):
        return _STATUS_CACHE[2]

    # Only one probe may run at a time. Concurrent WSL/JVM launches were slow
    # enough to make HDFS miss its own timeout, and there is nothing to gain
    # from probing the same host twice at once.
    with _PROBE_LOCK:
        now = time.monotonic()
        if (not force and _STATUS_CACHE is not None
                and _STATUS_CACHE[0] == signature
                and (now - _STATUS_CACHE[1]) < _STATUS_TTL):
            return _STATUS_CACHE[2]

        mode = _mode()
        wsl = environment_diagnostics() if mode == 'wsl' and is_windows() else None
        java = java_status()
        hadoop = hadoop_version()
        jar = find_streaming_jar()
        if hadoop['available']:
            hdfs = hdfs_status()
            yarn = yarn_status()
        else:
            hdfs = {'available': False, 'detail': 'hadoop not installed'}
            yarn = {'available': False, 'detail': 'hadoop not installed'}

        reasons: List[str] = []
        if not hadoop['available']:
            reasons.append(hadoop.get('detail') or 'hadoop unavailable')
        if not jar:
            reasons.append('hadoop-streaming jar not found')
        if not hdfs['available']:
            reasons.append(f"HDFS unavailable ({hdfs.get('detail')})")
        if not yarn['available']:
            reasons.append(f"YARN unavailable ({yarn.get('detail')})")

        result = {
            'available': bool(hadoop['available'] and jar and hdfs['available'] and yarn['available']),
            'execution_mode': mode,
            'wsl': wsl,
            'java': java,
            'hadoop': hadoop,
            'streaming_jar': {'available': bool(jar), 'path': jar},
            'hdfs': hdfs,
            'yarn': yarn,
            'hadoop_bin': find_hadoop_bin('hadoop'),
            'hdfs_bin': find_hadoop_bin('hdfs'),
            'yarn_bin': find_hadoop_bin('yarn'),
            'detail': '; '.join(reasons) if reasons else 'Hadoop cluster is available',
            'checked_at': time.time(),
        }
        _STATUS_CACHE = (signature, time.monotonic(), result)
        return result


def ensure_background_refresh(interval: float = 60.0) -> None:
    """Keep the status cache warm so web requests never wait on WSL.

    Probing Hadoop means launching WSL processes and, for the CLI checks, JVMs.
    Doing that inline makes the dashboard wait tens of seconds on a cold start.
    A daemon thread refreshes the cache in the background instead; requests get
    the most recent honest snapshot and the Settings page can still force a
    synchronous refresh.
    """
    global _REFRESH_THREAD
    with _REFRESH_LOCK:
        if _REFRESH_THREAD is not None and _REFRESH_THREAD.is_alive():
            return
        _REFRESH_THREAD = threading.Thread(
            target=_refresh_loop,
            args=(interval,),
            name='hadoop-status-refresh',
            daemon=True,
        )
        _REFRESH_THREAD.start()


def _refresh_loop(interval: float) -> None:
    while True:
        try:
            full_status(force=True)
        except Exception:  # noqa: BLE001  # a background probe must never crash the app  # nosec B110
            pass
        time.sleep(max(15.0, interval))


def is_available() -> bool:
    return full_status()['available']
