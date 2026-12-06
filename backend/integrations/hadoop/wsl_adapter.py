"""Safe execution adapter for Hadoop running inside WSL2.

The Flask backend runs on Windows while Hadoop runs in Ubuntu WSL. This module
is the single place that knows how to cross that boundary:

* ``wsl.exe -d <distro> -u <user> -e env KEY=VALUE ... <command> [args...]``
* every argument is passed as a separate argv entry (no shell interpolation)
* output is decoded as UTF-8 with replacement instead of crashing on Windows
* every call has a timeout and returns structured diagnostics

Windows and Linux paths are deliberately kept separate. Use
:func:`windows_to_wsl_path` before handing a Windows file to a WSL command.
"""
from __future__ import annotations

import os
import shutil
import subprocess  # Hadoop/WSL adapter; argument arrays, never shell=True  # nosec B404
import time
from typing import Any, Dict, List, Optional, Sequence

from backend.core.config import BaseConfig

_WSL_FLAG_CACHE: Optional[bool] = None
_WSL_FLAG_AT = 0.0
_WSL_FLAG_TTL = 30.0

_TCP_PROBE = """
import socket
import sys

host = sys.argv[1]
port = int(sys.argv[2])
timeout = float(sys.argv[3])
try:
    with socket.create_connection((host, port), timeout=timeout):
        print('open')
except Exception as exc:  # noqa: BLE001
    print('closed: %s' % exc)
    sys.exit(1)
"""


def is_windows() -> bool:
    return os.name == 'nt'


def wsl_executable() -> Optional[str]:
    """Return the path to ``wsl.exe`` when running on Windows."""
    if not is_windows():
        return None
    return shutil.which('wsl.exe') or shutil.which('wsl')


def wsl_available(force: bool = False) -> bool:
    """Return True when the configured WSL distribution can be reached."""
    global _WSL_FLAG_CACHE, _WSL_FLAG_AT
    now = time.monotonic()
    if not force and _WSL_FLAG_CACHE is not None and (now - _WSL_FLAG_AT) < _WSL_FLAG_TTL:
        return _WSL_FLAG_CACHE

    exe = wsl_executable()
    if not exe:
        _WSL_FLAG_CACHE = False
        _WSL_FLAG_AT = now
        return False
    try:
        cmd = [exe]
        if BaseConfig.WSL_DISTRO:
            cmd += ['-d', BaseConfig.WSL_DISTRO]
        if BaseConfig.WSL_USER:
            cmd += ['-u', BaseConfig.WSL_USER]
        cmd += ['-e', 'true']
        result = subprocess.run(  # wsl.exe argument array, no shell  # nosec B603
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=15,
        )
        available = result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        available = False
    _WSL_FLAG_CACHE = available
    _WSL_FLAG_AT = now
    return available


def windows_to_wsl_path(path: Any) -> str:
    """Translate ``C:\\Users\\x`` into ``/mnt/c/Users/x`` (idempotent)."""
    value = str(path or '')
    if not value:
        return value
    value = value.replace('\\', '/')
    if value.startswith('/'):
        return value
    if len(value) >= 2 and value[1] == ':':
        drive = value[0].lower()
        rest = value[2:].lstrip('/')
        return f'/mnt/{drive}/{rest}'
    return value


def wsl_to_windows_path(path: Any) -> str:
    """Translate ``/mnt/c/Users/x`` back into ``C:\\Users\\x``.

    Linux paths that are not mounted Windows drives are returned unchanged;
    callers must not assume every WSL path has a Windows equivalent.
    """
    value = str(path or '')
    if not value:
        return value
    if value.startswith('/mnt/') and len(value) >= 6 and value[5].isalpha():
        drive = value[5]
        rest = value[6:].lstrip('/').replace('/', '\\')
        return f'{drive.upper()}:\\{rest}'
    return value


def is_linux_path(path: Any) -> bool:
    """True when ``path`` looks like an absolute Linux path."""
    value = str(path or '')
    return value.startswith('/') and not value.startswith('/mnt/')


def _env_items(
    hadoop_home: Optional[str] = None,
    java_home: Optional[str] = None,
    overrides: Optional[Dict[str, str]] = None,
    include_hadoop_env: bool = True,
) -> List[str]:
    items: List[str] = []
    if include_hadoop_env:
        hh = BaseConfig.WSL_HADOOP_HOME if hadoop_home is None else hadoop_home
        jh = BaseConfig.WSL_JAVA_HOME if java_home is None else java_home
        conf = BaseConfig.WSL_HADOOP_CONF_DIR or (f'{hh}/etc/hadoop' if hh else '')
        if hh:
            items += [
                f'HADOOP_HOME={hh}',
                f'HADOOP_COMMON_HOME={hh}',
                f'HADOOP_HDFS_HOME={hh}',
                f'HADOOP_MAPRED_HOME={hh}',
                f'HADOOP_YARN_HOME={hh}',
            ]
        if conf:
            items.append(f'HADOOP_CONF_DIR={conf}')
        if jh:
            items.append(f'JAVA_HOME={jh}')

        path_parts: List[str] = []
        if hh:
            path_parts.append(f'{hh}/bin')
        if jh:
            path_parts.append(f'{jh}/bin')
        path_parts += [
            '/usr/local/sbin', '/usr/local/bin', '/usr/sbin', '/usr/bin',
            '/sbin', '/bin',
        ]
        items.append('PATH=' + ':'.join(path_parts))

    for key, value in (overrides or {}).items():
        items.append(f'{key}={value}')
    return items


def _base_command(distro: Optional[str], user: Optional[str]) -> List[str]:
    exe = wsl_executable()
    if not exe:
        raise RuntimeError('wsl.exe is not available on this host')
    cmd = [exe]
    chosen_distro = BaseConfig.WSL_DISTRO if distro is None else distro
    chosen_user = BaseConfig.WSL_USER if user is None else user
    if chosen_distro:
        cmd += ['-d', chosen_distro]
    if chosen_user:
        cmd += ['-u', chosen_user]
    return cmd


def run_wsl(
    args: Sequence[str],
    timeout: float = 30,
    *,
    hadoop_home: Optional[str] = None,
    java_home: Optional[str] = None,
    overrides: Optional[Dict[str, str]] = None,
    distro: Optional[str] = None,
    user: Optional[str] = None,
    include_hadoop_env: bool = True,
    log=None,
) -> Dict[str, Any]:
    """Run a Linux command inside WSL and return a structured result."""
    if not is_windows():
        return {
            'ok': False, 'returncode': None, 'stdout': '', 'stderr': 'WSL is only available on Windows',
            'command': list(args),
        }

    try:
        cmd = _base_command(distro, user)
    except RuntimeError as exc:
        return {'ok': False, 'returncode': None, 'stdout': '', 'stderr': str(exc), 'command': list(args)}

    env_items = _env_items(hadoop_home, java_home, overrides, include_hadoop_env)
    cmd += ['-e', 'env', *env_items, *args]

    if log:
        log('$ wsl ' + ' '.join(args))

    try:
        result = subprocess.run(  # wsl.exe argument array, no shell  # nosec B603
            cmd,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {
            'ok': False, 'returncode': None, 'stdout': '',
            'stderr': f'Command timed out after {timeout}s', 'command': list(args),
        }
    except FileNotFoundError:
        return {
            'ok': False, 'returncode': None, 'stdout': '',
            'stderr': 'wsl.exe not found', 'command': list(args),
        }
    except OSError as exc:
        return {
            'ok': False, 'returncode': None, 'stdout': '',
            'stderr': f'Failed to launch WSL: {exc}', 'command': list(args),
        }

    stdout = result.stdout or ''
    stderr = result.stderr or ''
    if log:
        for line in stdout.splitlines()[-20:]:
            log(line)
        for line in stderr.splitlines()[-20:]:
            log(line)
    return {
        'ok': result.returncode == 0,
        'returncode': result.returncode,
        'stdout': stdout.strip(),
        'stderr': stderr.strip(),
        'command': list(args),
    }


def tcp_check(address: str, timeout: float = 2.0) -> Dict[str, Any]:
    """Check whether a TCP endpoint is reachable from inside WSL."""
    if not wsl_available():
        return {'reachable': False, 'host': None, 'port': None,
                'detail': 'WSL is not reachable'}
    host, _, port = address.partition(':')
    host = host.strip() or '127.0.0.1'
    port = port.strip() or '0'
    if host in ('0.0.0.0', '*'):  # normalising a probe address, not binding a socket  # nosec B104
        host = '127.0.0.1'
    result = run_wsl(
        ['python3', '-c', _TCP_PROBE, host, port, str(timeout)],
        timeout=timeout + 5,
        include_hadoop_env=False,
    )
    reachable = result['ok'] and 'open' in result['stdout']
    detail = 'listening' if reachable else (result['stderr'] or result['stdout'] or 'connection refused')
    return {'reachable': reachable, 'host': host, 'port': port, 'detail': detail}


def linux_file_exists(path: str) -> bool:
    if not path or not wsl_available():
        return False
    return run_wsl(['test', '-e', path], timeout=10, include_hadoop_env=False)['ok']


def which_linux(name: str) -> Optional[str]:
    if not wsl_available():
        return None
    result = run_wsl(['sh', '-c', 'command -v "$0"', name], timeout=15, include_hadoop_env=False)
    if result['ok'] and result['stdout']:
        return result['stdout'].splitlines()[0].strip()
    return None


def find_linux_files(directory: str, pattern: str) -> List[str]:
    if not directory or not wsl_available():
        return []
    result = run_wsl(
        ['find', directory, '-maxdepth', '1', '-name', pattern, '-print'],
        timeout=15,
        include_hadoop_env=False,
    )
    if not result['ok']:
        return []
    return [line.strip() for line in result['stdout'].splitlines() if line.strip()]


def environment_diagnostics(force: bool = False) -> Dict[str, Any]:
    """Return a non-secret snapshot of the configured WSL Hadoop environment.

    This is used by the Settings screen and by health detection so an operator
    can see *why* a command could not run (wrong distro, missing path, ...).
    """
    available = wsl_available(force=force)
    hh = BaseConfig.WSL_HADOOP_HOME
    jh = BaseConfig.WSL_JAVA_HOME
    conf = BaseConfig.effective_hadoop_conf_dir()
    diagnostics: Dict[str, Any] = {
        'available': available,
        'executable': wsl_executable(),
        'distro': BaseConfig.WSL_DISTRO or None,
        'user': BaseConfig.WSL_USER or None,
        'hadoop_home': hh or None,
        'java_home': jh or None,
        'conf_dir': conf or None,
        'python': BaseConfig.WSL_PYTHON,
        'warnings': BaseConfig.wsl_path_warnings(),
    }
    if not available:
        return diagnostics
    diagnostics['hadoop_home_exists'] = linux_file_exists(hh) if hh else False
    diagnostics['java_home_exists'] = linux_file_exists(jh) if jh else False
    diagnostics['conf_dir_exists'] = linux_file_exists(conf) if conf else False
    return diagnostics


def short_error(result: Dict[str, Any], limit: int = 300) -> str:
    """Extract a concise, user-facing error from a WSL command result."""
    text = result.get('stderr') or result.get('stdout') or 'command failed'
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    interesting = [
        line for line in lines
        if not line.startswith(('INFO ', 'WARN ', 'DEBUG ', 'log4j:'))
    ]
    chosen = interesting or lines
    return (' | '.join(chosen))[:limit]
