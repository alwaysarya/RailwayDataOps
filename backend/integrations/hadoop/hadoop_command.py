"""Execute read-only Hadoop CLI binaries in the active execution mode.

The service layer must not spawn processes itself (enforced by
``tests/architecture/test_layering.py``). Cluster monitoring and other services
call this adapter instead, which keeps argument-array execution and WSL
translation in one reviewed place.
"""
from __future__ import annotations

import subprocess  # nosec B404 - Hadoop adapter; fixed binary plus argument array, no shell
from typing import Any, Dict, List

from backend.core.config import BaseConfig
from backend.integrations.hadoop.hadoop_health import find_hadoop_bin
from backend.integrations.hadoop.wsl_adapter import run_wsl


def run_hadoop_command(
    binary: str,
    args: List[str],
    timeout: int = 60,
) -> Dict[str, Any]:
    """Run ``<binary> <args...>`` in native or WSL mode.

    Returns a normalised result with ``ok``, ``stdout``, ``stderr`` and
    ``returncode``. Missing binaries and timeouts are reported, never raised, so
    a monitoring probe can degrade honestly instead of crashing a request.
    """
    executable = find_hadoop_bin(binary)
    if not executable:
        return {
            'ok': False,
            'stdout': '',
            'stderr': f'{binary} binary not found',
            'returncode': None,
        }

    command = [executable, *args]
    if BaseConfig.effective_execution_mode() == 'wsl':
        return run_wsl(command, timeout=timeout, include_hadoop_env=True)

    try:
        result = subprocess.run(  # nosec B603 - fixed binary plus argument array, no shell
            command,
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
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'ok': False, 'stdout': '', 'stderr': str(exc), 'returncode': None}
