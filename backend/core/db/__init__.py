"""Database adapter seam.

``get_adapter`` selects the backend from configuration: an unset
``DATABASE_URL`` keeps the existing SQLite adapter, while a configured
PostgreSQL DSN selects the bounded-pool PostgreSQL adapter. A malformed or
unreachable PostgreSQL configuration never falls back to SQLite.

The adapter is a process-local singleton. ``reset_adapter`` exists so tests and
shutdown code can release the pool when configuration changes.
"""
import threading
from typing import Optional

from backend.core.config import BaseConfig
from backend.core.db.base import DatabaseAdapter
from backend.core.db.dialect import Dialect, POSTGRES_DIALECT, SQLITE_DIALECT
from backend.core.db.sqlite_adapter import SQLiteAdapter

_ADAPTER: Optional[DatabaseAdapter] = None
_ADAPTER_KEY: Optional[str] = None
_ADAPTER_LOCK = threading.Lock()


def _configured_url() -> str:
    return str(getattr(BaseConfig, 'DATABASE_URL', '') or '').strip()


def get_adapter() -> DatabaseAdapter:
    """Return the active adapter for the configured backend.

    The singleton is created under a lock so the first concurrent requests
    cannot build two connection pools and close the one in use.
    """
    global _ADAPTER, _ADAPTER_KEY
    url = _configured_url()
    key = url or 'sqlite'
    adapter = _ADAPTER
    if adapter is not None and _ADAPTER_KEY == key:
        return adapter

    with _ADAPTER_LOCK:
        if _ADAPTER is None or _ADAPTER_KEY != key:
            if url:
                from backend.core.db.postgres_adapter import PostgreSQLAdapter
                adapter = PostgreSQLAdapter(url)
            else:
                adapter = SQLiteAdapter()
            previous, _ADAPTER, _ADAPTER_KEY = _ADAPTER, adapter, key
            if previous is not None:
                previous.close()
        return _ADAPTER


def reset_adapter() -> None:
    """Close and forget the current adapter (used by tests and shutdown)."""
    global _ADAPTER, _ADAPTER_KEY
    with _ADAPTER_LOCK:
        previous, _ADAPTER, _ADAPTER_KEY = _ADAPTER, None, None
        if previous is not None:
            previous.close()


__all__ = [
    'DatabaseAdapter',
    'Dialect',
    'POSTGRES_DIALECT',
    'SQLITE_DIALECT',
    'SQLiteAdapter',
    'get_adapter',
    'reset_adapter',
]
