"""Application health and readiness checks.

Health endpoints must report what is actually true: the database is queried and
the storage directories are inspected instead of returning a hard-coded "ok".
This module deliberately contains no Flask imports so the HTTP layer stays a
thin adapter and the checks can be reused by scripts and tests.
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any, Dict

from backend.core import database
from backend.core.config import BaseConfig
from backend.core.version import version_info

_SERVICE_NAME = 'railway-data-quality-system'
_LOGGER = logging.getLogger(__name__)


def _timed(check) -> Dict[str, Any]:
    started = time.perf_counter()
    try:
        detail, ok = check()
    except Exception:  # noqa: BLE001 - a health probe must never raise
        # Full traceback goes to the server log; public payloads stay generic.
        _LOGGER.exception('Health probe failed')
        return {
            'ok': False,
            'detail': 'probe failed',
            'latency_ms': round((time.perf_counter() - started) * 1000, 2),
        }
    return {
        'ok': bool(ok),
        'detail': detail,
        'latency_ms': round((time.perf_counter() - started) * 1000, 2),
    }


def _check_database():
    row = database.query_one('SELECT 1 AS ok')
    if not row or row.get('ok') != 1:
        return 'database did not answer the probe query', False
    return 'ok', True


def _check_storage():
    required = {
        'uploads': BaseConfig.UPLOAD_DIR,
        'processed': BaseConfig.PROCESSED_DIR,
        'quarantine': BaseConfig.QUARANTINE_DIR,
        'reports': BaseConfig.OUTPUT_DIR,
    }
    missing = []
    readonly = []
    for label, directory in required.items():
        path = Path(directory)
        if not path.exists():
            missing.append(label)
        elif not os.access(str(path), os.W_OK):
            readonly.append(label)
    if missing or readonly:
        parts = []
        if missing:
            parts.append(f'missing: {", ".join(missing)}')
        if readonly:
            parts.append(f'not writable: {", ".join(readonly)}')
        return '; '.join(parts), False
    return 'ok', True


def health_status() -> Dict[str, Any]:
    """Basic health payload: process is up and the database answers."""
    db = _timed(_check_database)
    healthy = db['ok']
    return {
        'status': 'healthy' if healthy else 'degraded',
        'service': _SERVICE_NAME,
        'version': version_info()['version'],
        'build': version_info()['build'],
        'database': 'ok' if db['ok'] else 'error',
        'database_backend': BaseConfig.database_backend(),
        'checks': {'database': db},
        'ok': healthy,
    }


def readiness_status() -> Dict[str, Any]:
    """Readiness payload: every dependency needed to serve writes is usable."""
    checks = {
        'database': _timed(_check_database),
        'storage': _timed(_check_storage),
    }
    ready = all(check['ok'] for check in checks.values())
    return {
        'status': 'ready' if ready else 'not_ready',
        'service': _SERVICE_NAME,
        'version': version_info()['version'],
        'build': version_info()['build'],
        'database_backend': BaseConfig.database_backend(),
        'checks': checks,
        'ok': ready,
    }


def liveness_status() -> Dict[str, Any]:
    """Liveness payload: the process can answer HTTP and is not deadlocked."""
    return {
        'status': 'alive',
        'service': _SERVICE_NAME,
        'version': version_info()['version'],
        'build': version_info()['build'],
        'ok': True,
    }
