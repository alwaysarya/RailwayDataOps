"""Database adapter seam.

Phase 2.1 exposes exactly one backend, SQLite. ``get_adapter`` returns a
stateless singleton; the database path is resolved by the adapter on every
call, so configuration changes and explicit ``db_path`` arguments keep working.
"""
from typing import Optional

from backend.core.db.base import DatabaseAdapter
from backend.core.db.dialect import Dialect, SQLITE_DIALECT
from backend.core.db.sqlite_adapter import SQLiteAdapter

_ADAPTER: Optional[DatabaseAdapter] = None


def get_adapter() -> DatabaseAdapter:
    """Return the active database adapter (SQLite in Phase 2.1)."""
    global _ADAPTER
    if _ADAPTER is None:
        _ADAPTER = SQLiteAdapter()
    return _ADAPTER


__all__ = [
    'DatabaseAdapter',
    'Dialect',
    'SQLITE_DIALECT',
    'SQLiteAdapter',
    'get_adapter',
]
