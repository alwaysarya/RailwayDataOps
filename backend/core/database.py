"""Public persistence API for the Railway Data Quality System.

The implementation now lives behind the adapter seam in :mod:`backend.core.db`.
SQLite remains the only active backend in Phase 2.1. This module keeps the
original public helper names, signatures, defaults and return types, so
services, routes, scripts and tests are unaffected.

``SCHEMA`` is re-exported from the schema module and ``json_load`` from the row
helpers. ``get_connection`` remains available as the documented SQLite
compatibility function: it returns an open connection that the caller closes.
"""
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from backend.core.db import get_adapter
from backend.core.db.rows import json_load
from backend.core.db.schema import SCHEMA

__all__ = [
    'SCHEMA',
    'execute',
    'get_connection',
    'init_db',
    'insert_json_row',
    'json_load',
    'query_all',
    'query_one',
    'update_json_row',
]


def get_connection(db_path: Optional[Path] = None) -> Any:
    """Return a new SQLite connection with row dict-like access."""
    return get_adapter().connect(db_path)


def init_db(db_path: Optional[Path] = None) -> None:
    """Create the schema and recover any jobs interrupted by a restart."""
    get_adapter().initialise(db_path)


def query_all(sql: str, params: Iterable[Any] = (),
              db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    return get_adapter().query_all(sql, params, db_path)


def query_one(sql: str, params: Iterable[Any] = (),
              db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    return get_adapter().query_one(sql, params, db_path)


def execute(sql: str, params: Iterable[Any] = (),
            db_path: Optional[Path] = None) -> int:
    """Execute a write statement and return lastrowid / affected count."""
    return get_adapter().execute(sql, params, db_path)


def insert_json_row(table: str, data: Dict[str, Any],
                    db_path: Optional[Path] = None) -> None:
    """Insert a row whose dict values may include JSON-serialisable structures.

    Lists/dicts are JSON-encoded automatically. None stays None.
    """
    get_adapter().insert_row(table, data, db_path)


def update_json_row(table: str, row_id: str, data: Dict[str, Any],
                    id_col: str = 'id', db_path: Optional[Path] = None) -> None:
    get_adapter().update_row(table, row_id, data, id_col, db_path)
