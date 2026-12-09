"""SQL dialect descriptors for the database adapter seam.

The SQLite descriptor pins the original behaviour. The PostgreSQL descriptor
describes the parity choices made in Phase 2.2-I: ``ILIKE`` for case-insensitive
search, integer booleans (``SMALLINT``), ``TEXT`` timestamps/JSON and no
multi-statement ``executescript``.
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

# PostgreSQL parity choices are recorded in ADR-0010. The adapter translates
# ``?`` placeholders and rewrites ``LIKE`` to ``ILIKE``; values are bound, never
# interpolated.
POSTGRES_DIALECT = Dialect(
    name='postgresql',
    placeholder='%s',
    like_operator='ILIKE',
    like_case_insensitive=True,
    stores_booleans_as_int=True,
    now_expression='now()',
    supports_executescript=False,
)
