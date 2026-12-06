"""SQL dialect descriptors for the database adapter seam.

Phase 2.1 ships a single, fully implemented descriptor for SQLite so the
behaviour of the existing backend is described in data rather than scattered
through the adapter. A PostgreSQL descriptor is deliberately **not** provided
yet; it belongs to Phase 2.2.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Dialect:
    """Immutable description of a SQL dialect.

    The fields are the minimum the adapter and its tests need to describe the
    behaviour that already exists. They are not a promise that every field is
    exercised by a second backend yet.
    """

    name: str
    placeholder: str
    like_operator: str
    like_case_insensitive: bool
    stores_booleans_as_int: bool
    now_expression: str
    supports_executescript: bool


SQLITE_DIALECT = Dialect(
    name='sqlite',
    placeholder='?',
    like_operator='LIKE',
    like_case_insensitive=True,
    stores_booleans_as_int=True,
    now_expression="datetime('now')",
    supports_executescript=True,
)
