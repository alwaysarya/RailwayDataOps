#!/usr/bin/env python3
"""Manage the single-node Hadoop cluster that runs inside WSL2.

Why this script exists
----------------------
Hadoop 3.5.0 is installed in Ubuntu WSL2 while the Flask backend runs on
Windows. Starting the daemons with ``sbin/start-dfs.sh`` / ``sbin/start-yarn.sh``
from a transient ``wsl.exe`` session makes them children of that session. When
the session exits, the daemons receive ``SIGHUP`` and die, so the next health
probe reports ``Connection refused`` for both HDFS and YARN.

This helper launches every daemon with ``setsid`` so it owns a new session and
survives the launching ``wsl.exe`` call. It is idempotent, waits for the RPC
ports, leaves HDFS safe mode when a single-node cluster gets stuck waiting for
replicas, and verifies the result.

Usage (from the project root on Windows)::

    python scripts/hadoop_cluster.py start
    python scripts/hadoop_cluster.py status
    python scripts/hadoop_cluster.py stop
    python scripts/hadoop_cluster.py restart
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.core.config import BaseConfig  # noqa: E402
from backend.integrations.hadoop.wsl_adapter import (  # noqa: E402
    is_windows,
    run_wsl,
    short_error,
    tcp_check,
)

# (daemon name, Hadoop family, jps class suffix, RPC address)
DAEMONS: Tuple[Tuple[str, str, str, str], ...] = (
    ('namenode', 'hdfs', 'NameNode', 'localhost:9000'),
    ('datanode', 'hdfs', 'DataNode', 'localhost:9866'),
    ('resourcemanager', 'yarn', 'ResourceManager', 'localhost:8032'),
    ('nodemanager', 'yarn', 'NodeManager', 'localhost:8042'),
)

STOP_ORDER = tuple(reversed(DAEMONS))


def _hadoop_home() -> str:
    home = (BaseConfig.WSL_HADOOP_HOME or '').rstrip('/')
    if not home:
        raise SystemExit('WSL_HADOOP_HOME is not configured.')
    return home


def _java_home() -> str:
    return (BaseConfig.WSL_JAVA_HOME or '').rstrip('/')


def _bin(family: str) -> str:
    return f'{_hadoop_home()}/bin/{family}'


def _jps() -> str:
    java_home = _java_home()
    return f'{java_home}/bin/jps' if java_home else 'jps'


def _run(args: List[str], timeout: float = 60, **kwargs: Any) -> Dict[str, Any]:
    return run_wsl(args, timeout=timeout, **kwargs)


def _processes() -> List[str]:
    """Return the main class of every running JVM inside WSL."""
    result = _run([_jps(), '-l'], timeout=30)
    if not result['ok']:
        return []
    classes: List[str] = []
    for line in result['stdout'].splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            classes.append(parts[1].strip())
    return classes


def _is_running(classes: Iterable[str], class_suffix: str) -> bool:
    return any(name == class_suffix or name.endswith('.' + class_suffix)
               for name in classes)


def _wait_for_port(address: str, timeout: float = 90) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if tcp_check(address, timeout=1.0)['reachable']:
            return True
        time.sleep(1.0)
    return False


def _wait_for_port_closed(address: str, timeout: float = 30) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not tcp_check(address, timeout=1.0)['reachable']:
            return True
        time.sleep(1.0)
    return False


def _safemode() -> Optional[str]:
    result = _run([_bin('hdfs'), 'dfsadmin', '-safemode', 'get'], timeout=45)
    if not result['ok']:
        return None
    text = (result['stdout'] or result['stderr']).lower()
    if 'safe mode is off' in text:
        return 'OFF'
    if 'safe mode is on' in text:
        return 'ON'
    return None


def _ensure_safemode_off(attempts: int = 20, pause: float = 2.0) -> bool:
    """Wait for safe mode to clear, then leave it explicitly if needed.

    A fresh single-node cluster can stay in safe mode while the NameNode waits
    for the block report / replica threshold. For a one-DataNode development
    cluster it is safe and expected to leave safe mode manually.
    """
    for _ in range(attempts):
        if _safemode() == 'OFF':
            return True
        time.sleep(pause)
    result = _run([_bin('hdfs'), 'dfsadmin', '-safemode', 'leave'], timeout=45)
    if not result['ok']:
        print(f'  safe mode: could not leave ({short_error(result)})')
        return False
    return _wait_for_safemode_off()


def _wait_for_safemode_off(timeout: float = 20) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _safemode() == 'OFF':
            return True
        time.sleep(1.0)
    return _safemode() == 'OFF'


def _port_status(address: str) -> str:
    return 'listening' if tcp_check(address, timeout=2.0)['reachable'] else 'closed'


def status(verbose: bool = True) -> int:
    if not is_windows():
        raise SystemExit('This helper is for the Windows + WSL2 setup.')
    classes = _processes()
    print('Hadoop cluster inside WSL2')
    print(f'  distro : {BaseConfig.WSL_DISTRO or "(default)"}')
    print(f'  user   : {BaseConfig.WSL_USER or "(default)"}')
    print(f'  home   : {_hadoop_home()}')
    print('')
    healthy = True
    for name, _family, class_suffix, address in DAEMONS:
        running = _is_running(classes, class_suffix)
        port = _port_status(address)
        if not running or port != 'listening':
            healthy = False
        mark = 'UP  ' if running and port == 'listening' else 'DOWN'
        print(f'  [{mark}] {name:<16} rpc {address:<16} {port}')
    safe = _safemode()
    print(f'  [{"OK  " if safe == "OFF" else "WARN"}] HDFS safe mode : {safe or "unknown"}')
    if verbose and any(_is_running(classes, cls) for _n, _f, cls, _a in DAEMONS):
        report = _run([_bin('hdfs'), 'dfsadmin', '-report'], timeout=60)
        if report['ok']:
            seen = set()
            for line in report['stdout'].splitlines():
                stripped = line.strip()
                key = stripped.split(':', 1)[0]
                if stripped.startswith(('Live datanodes', 'Configured Capacity',
                                        'DFS Remaining')) and key not in seen:
                    seen.add(key)
                    print(f'  {stripped}')
    print('')
    if healthy and safe == 'OFF':
        print('Cluster is healthy and the Flask backend should report '
              'hadoop_available: true.')
        return 0
    print('Cluster is not healthy. Run: python scripts/hadoop_cluster.py start')
    return 1


def start() -> int:
    if not is_windows():
        raise SystemExit('This helper is for the Windows + WSL2 setup.')
    _hadoop_home()  # fail fast with a clear message
    print('Starting the Hadoop cluster inside WSL2 (detached with setsid)...')
    classes = _processes()
    for name, family, class_suffix, address in DAEMONS:
        if _is_running(classes, class_suffix):
            print(f'  {name:<16} already running')
            continue
        print(f'  {name:<16} starting ...', end='', flush=True)
        result = _run(['setsid', _bin(family), '--daemon', 'start', name],
                      timeout=120)
        if not result['ok']:
            print(' failed')
            print(f'    {short_error(result)}')
            return 1
        if not _wait_for_port(address, timeout=120):
            print(' failed')
            print(f'    {name} did not open {address}. Recent log lines:')
            _print_log_tail(family, name)
            return 1
        print(' up')
        classes = _processes()

    if not _ensure_safemode_off():
        print('HDFS did not leave safe mode; YARN jobs may fail.')
        return 1

    print('')
    return status(verbose=False)


def _print_log_tail(family: str, daemon: str, lines: int = 20) -> None:
    logs = f'{_hadoop_home()}/logs'
    pattern = f'{logs}/hadoop-*-{daemon}-*.log'
    result = _run(['sh', '-c',
                   f'ls -t {pattern} 2>/dev/null | head -1 | xargs -r tail -n {lines}'],
                  timeout=30, include_hadoop_env=False)
    if result['ok'] and result['stdout']:
        for line in result['stdout'].splitlines():
            print(f'    {line}')
    else:
        print(f'    (no log found for {daemon} in {logs})')


def stop() -> int:
    if not is_windows():
        raise SystemExit('This helper is for the Windows + WSL2 setup.')
    print('Stopping the Hadoop cluster inside WSL2...')
    classes = _processes()
    for name, family, class_suffix, address in STOP_ORDER:
        if not _is_running(classes, class_suffix):
            print(f'  {name:<16} not running')
            continue
        print(f'  {name:<16} stopping ...', end='', flush=True)
        result = _run([_bin(family), '--daemon', 'stop', name], timeout=90)
        if not result['ok']:
            print(' command failed, forcing')
            _run(['pkill', '-f', class_suffix], timeout=30, include_hadoop_env=False)
        if not _wait_for_port_closed(address, timeout=30):
            print(' still listening, forcing')
            _run(['pkill', '-f', class_suffix], timeout=30, include_hadoop_env=False)
            _wait_for_port_closed(address, timeout=15)
        print(' stopped')
        classes = _processes()
    print('')
    still_open = [name for name, _f, _c, address in DAEMONS
                  if tcp_check(address, timeout=2.0)['reachable']]
    if still_open:
        print('Still listening: ' + ', '.join(still_open))
        return 1
    print('All Hadoop daemons are stopped.')
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description='Start, stop or inspect the single-node Hadoop cluster in WSL2.',
    )
    parser.add_argument('command', choices=('start', 'stop', 'restart', 'status'),
                        nargs='?', default='status')
    args = parser.parse_args(argv)
    if args.command == 'start':
        return start()
    if args.command == 'stop':
        return stop()
    if args.command == 'restart':
        code = stop()
        return start() if code == 0 else code
    return status()


if __name__ == '__main__':
    raise SystemExit(main())
