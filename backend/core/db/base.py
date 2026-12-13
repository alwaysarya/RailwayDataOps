"""Abstract database adapter contract for the persistence seam.

The contract is intentionally small: it mirrors the helpers that already exist
on ``backend.core.database``. Implementations own connection handling and
transaction boundaries; callers only see plain dictionaries.
"""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from backend.core.db.dialect import Dialect
from backend.core.db.rows import encode_value, identifier


class DatabaseAdapter(ABC):
    """Minimal adapter contract shared by database backends."""

    dialect: Dialect

    @abstractmethod
    def connect(self, db_path: Optional[Path] = None) -> Any:
        """Return an open connection the caller is responsible for closing."""

    @abstractmethod
    def initialise(self, db_path: Optional[Path] = None) -> None:
        """Create the schema, apply legacy upgrades and recover interrupted work."""

    @abstractmethod
    def query_all(self, sql: str, params: Iterable[Any] = (),
                  db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
        """Run a read statement and return a list of plain dictionaries."""

    @abstractmethod
    def query_one(self, sql: str, params: Iterable[Any] = (),
                  db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
        """Run a read statement and return the first row or ``None``."""

    @abstractmethod
    def execute(self, sql: str, params: Iterable[Any] = (),
                db_path: Optional[Path] = None) -> int:
        """Run a write statement, commit it and return its row identifier."""

    def insert_row(self, table: str, data: Dict[str, Any],
                   db_path: Optional[Path] = None) -> None:
        """Insert a row whose dict values may include JSON-serialisable structures."""
        table = identifier(table)
        cols = [identifier(column) for column in data.keys()]
        values = [encode_value(data[column]) for column in cols]
        # Always emit the source dialect's ``?`` placeholder: ``execute`` applies
        # any backend translation exactly once. Emitting the target placeholder
        # here would be translated a second time (for example ``%s`` -> ``%%s``).
        placeholders = ', '.join(['?'] * len(cols))
        sql = (  # nosec B608 - identifiers are allow-listed above
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})"  # nosec B608 - identifiers are allow-listed above
        )
        self.execute(sql, values, db_path)

    def close(self) -> None:
        """Release any backend resources held by the adapter.

        SQLite opens one connection per call and has nothing to release. The
        PostgreSQL adapter closes its bounded pool. This is not part of the
        service-facing helper API.
        """

    def update_row(self, table: str, row_id: str, data: Dict[str, Any],
                   id_col: str = 'id', db_path: Optional[Path] = None) -> None:
        """Update a row by identifier, JSON-encoding dictionaries and lists."""
        if not data:
            return
        table = identifier(table)
        id_col = identifier(id_col)
        sets = []
        values = []
        for column, value in data.items():
            # ``?`` is the source placeholder, translated once by ``execute``.
            sets.append(f'{identifier(column)} = ?')
            values.append(encode_value(value))
        values.append(row_id)
        sql = (
            f"UPDATE {table} SET {', '.join(sets)} WHERE {id_col} = "
            '?'  # nosec B608 - identifiers allow-listed above
        )
        self.execute(sql, values, db_path)
