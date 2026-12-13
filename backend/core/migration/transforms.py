"""Representation-preserving value normalisation for the data import.

ADR-0010 keeps IDs, timestamps and JSON exactly as stored, booleans as ``0``/``1``
and ``REAL`` as ``DOUBLE PRECISION``. This module therefore copies values
verbatim by default. Only the small set of preflight findings the operator
explicitly accepted with ``--repair`` are normalised, and every normalisation is
recorded in the import report.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Tuple

from backend.core.db.rows import identifier
from backend.core.migration.checks import (
    BOOLEAN_COLUMNS,
    JSON_COLUMNS,
    NULLABLE_PATH_COLUMNS,
    TIMESTAMP_COLUMNS,
    timestamp_status,
)

_REPAIR_HINT = 'rerun the dry run and pass --repair only after accepting the change'


class ImportValueError(ValueError):
    """A source value cannot be represented on the target safely."""


def declared_type(column: Dict[str, Any]) -> str:
    return str(column.get('type') or '').strip().upper()


def _preview(value: Any, limit: int = 60) -> str:
    text = repr(value).replace('\n', '\\n').replace('\r', '\\r')
    return text if len(text) <= limit else text[:limit - 3] + '...'


def _fail(table: str, name: str, row_id: str, message: str) -> ImportValueError:
    location = f'{table}.{name}'
    if row_id:
        location += f' (row id {row_id})'
    return ImportValueError(f'{location}: {message}; {_REPAIR_HINT}')


def normalise_value(
    table: str,
    column: Dict[str, Any],
    value: Any,
    row: Dict[str, Any],
    repair: bool,
) -> Any:
    """Return the exact target value for one source cell."""
    name = identifier(column['name'])
    row_id = str(row.get('id') or '')
    declared = declared_type(column)
    is_boolean = name in BOOLEAN_COLUMNS.get(table, ())
    is_json = name in JSON_COLUMNS.get(table, ())
    is_timestamp = name in TIMESTAMP_COLUMNS.get(table, ())
    is_path = name in NULLABLE_PATH_COLUMNS.get(table, ())

    if value is None:
        return None

    if is_path and isinstance(value, str) and value == '':
        if not repair:
            raise _fail(
                table, name, row_id,
                "an empty string is stored where the target expects NULL or a path",
            )
        return None

    if table == 'jobs' and name == 'execution_mode':
        if not isinstance(value, str):
            raise _fail(
                table, name, row_id,
                f'{_preview(value)} is not a job execution mode',
            )
        if not value.strip():
            if not repair:
                raise _fail(
                    table, name, row_id,
                    "execution_mode is empty; the fallback is 'hadoop' when "
                    "mode is 'hadoop', else 'local'",
                )
            value = 'hadoop' if row.get('mode') == 'hadoop' else 'local'

    if is_boolean:
        if isinstance(value, bool):
            raise _fail(
                table, name, row_id,
                f'{value!r} is a boolean; the target expects SMALLINT 0/1',
            )
        if isinstance(value, int):
            if value in (0, 1):
                return value
            raise _fail(
                table, name, row_id,
                f'{value!r} is not a 0/1 flag',
            )
        if isinstance(value, str) and value.strip() in ('0', '1'):
            if not repair:
                raise _fail(
                    table, name, row_id,
                    'the flag is stored as text; the target expects SMALLINT 0/1',
                )
            return int(value.strip())
        raise _fail(table, name, row_id, f'{_preview(value)} is not a 0/1 flag')

    if declared == 'INTEGER':
        if isinstance(value, bool):
            raise _fail(
                table, name, row_id,
                f'{_preview(value)} is a boolean; the target expects BIGINT',
            )
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            if not value.is_integer():
                raise _fail(
                    table, name, row_id,
                    f'{_preview(value)} is fractional; the target expects BIGINT',
                )
            if not repair:
                raise _fail(
                    table, name, row_id,
                    'an integral float is stored where the target expects BIGINT',
                )
            return int(value)
        if isinstance(value, str):
            text = value.strip()
            try:
                number = float(text)
            except ValueError:
                raise _fail(
                    table, name, row_id,
                    f'{_preview(value)} is not numeric; the target expects BIGINT',
                ) from None
            if not number.is_integer():
                raise _fail(
                    table, name, row_id,
                    f'{_preview(value)} is fractional; the target expects BIGINT',
                )
            if not repair:
                raise _fail(
                    table, name, row_id,
                    'a number is stored as text where the target expects BIGINT',
                )
            return int(number)
        raise _fail(
            table, name, row_id,
            f'{_preview(value)} is not an integer; the target expects BIGINT',
        )

    if declared == 'REAL':
        if isinstance(value, bool):
            raise _fail(
                table, name, row_id,
                f'{_preview(value)} is a boolean; the target expects '
                'DOUBLE PRECISION',
            )
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                number = float(value.strip())
            except ValueError:
                raise _fail(
                    table, name, row_id,
                    f'{_preview(value)} is not numeric; the target expects '
                    'DOUBLE PRECISION',
                ) from None
            if not repair:
                raise _fail(
                    table, name, row_id,
                    'a number is stored as text where the target expects '
                    'DOUBLE PRECISION',
                )
            return number
        raise _fail(
            table, name, row_id,
            f'{_preview(value)} is not numeric; the target expects DOUBLE PRECISION',
        )

    if is_json:
        if not isinstance(value, str):
            raise _fail(
                table, name, row_id,
                f'{_preview(value)} is not JSON text; the target expects TEXT JSON',
            )
        try:
            json.loads(value)
        except (TypeError, ValueError) as exc:
            raise _fail(
                table, name, row_id,
                f'the JSON text does not parse ({exc})',
            ) from None
        return value

    if is_timestamp:
        valid, _utc = timestamp_status(value)
        if not valid:
            raise _fail(
                table, name, row_id,
                f'{_preview(value)} is not an ISO-8601 timestamp',
            )
        return value

    if declared == 'TEXT':
        if not isinstance(value, str):
            raise _fail(
                table, name, row_id,
                f'{_preview(value)} is not text; the target expects TEXT',
            )
        return value

    raise _fail(
        table, name, row_id,
        f'unsupported declared type {declared or "(none)"!r}',
    )


def normalise_row(
    table: str,
    row: Dict[str, Any],
    expected: Dict[str, Any],
    repair: bool = False,
) -> Tuple[Any, ...]:
    """Normalise one source row into the expected target column order."""
    detail = expected['tables_detail'].get(table)
    if not detail:
        raise ImportValueError(f'{table!r} is not part of the migration contract')
    values = []
    for column in detail['columns']:
        name = column['name']
        if name not in row:
            raise _fail(
                table, name, str(row.get('id') or ''),
                'the source row is missing this required column',
            )
        values.append(normalise_value(table, column, row[name], row, repair))
    return tuple(values)


def target_columns(table: str, expected: Dict[str, Any]) -> Tuple[str, ...]:
    detail = expected['tables_detail'].get(table)
    if not detail:
        raise ImportValueError(f'{table!r} is not part of the migration contract')
    return tuple(identifier(column['name']) for column in detail['columns'])


__all__ = [
    'ImportValueError',
    'declared_type',
    'normalise_row',
    'normalise_value',
    'target_columns',
]
