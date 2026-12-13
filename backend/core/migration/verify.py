"""Deterministic source-to-target comparison for the Phase 2.3 import.

The import and ``--verify-only`` share this module. It never writes: callers
pass an already-open, read-only-or-stronger source snapshot and a target
connection.

Verification is representation-preserving. Values are compared after the same
normalisation the importer applies (ADR-0010 keeps ids, timestamps and JSON as
TEXT, booleans as SMALLINT 0/1 and REAL as DOUBLE PRECISION). Each table is
streamed in primary-key order and summarised with a SHA-256 checksum, row counts
and numeric column sums. A mismatch records the first differing row and column
so an operator can act on it without reading the whole report.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any, Dict, Iterable, Iterator, Sequence, Tuple

from backend.core.db.rows import identifier
from backend.core.migration.checks import BOOLEAN_COLUMNS
from backend.core.migration.contract import (
    CHECKSUM_VERSION,
    IMPORT_ORDER,
    NUMERIC_SUM_COLUMNS,
)
from backend.core.migration.transforms import ImportValueError, normalise_row


@dataclass(frozen=True)
class TableVerification:
    """The deterministic comparison result for one table."""

    table: str
    source_rows: int
    target_rows: int
    source_checksum: str
    target_checksum: str
    numeric_sums: Dict[str, Dict[str, Any]]
    match: bool
    mismatch: str = ''

    def to_dict(self) -> Dict[str, Any]:
        return {
            'source_rows': self.source_rows,
            'target_rows': self.target_rows,
            'source_checksum': self.source_checksum,
            'target_checksum': self.target_checksum,
            'checksums_match': self.source_checksum == self.target_checksum,
            'numeric_sums': self.numeric_sums,
            'match': self.match,
            'mismatch': self.mismatch,
        }


def empty_verification(reason: str = '') -> Dict[str, Any]:
    return {
        'checked': False,
        'matched': False,
        'reason': reason,
        'checksum_version': CHECKSUM_VERSION,
        'import_order': list(IMPORT_ORDER),
        'tables': {},
        'summary': {
            'tables': 0,
            'matched': 0,
            'mismatched': 0,
            'rows': 0,
        },
    }


def _preview(value: Any, limit: int = 60) -> str:
    text = repr(value).replace('\n', '\\n').replace('\r', '\\r')
    return text if len(text) <= limit else text[:limit - 3] + '...'


def _row_bytes(values: Sequence[Any]) -> bytes:
    """Encode one canonical row deterministically for hashing."""
    return json.dumps(
        list(values), ensure_ascii=False, separators=(',', ':')
    ).encode('utf-8')


def _column_meta(table: str, expected: Dict[str, Any]) -> Tuple[
    Tuple[str, ...], Tuple[str, ...], frozenset
]:
    detail = expected['tables_detail'].get(table)
    if not detail:
        raise ImportValueError(
            f'{table!r} is not part of the migration contract'
        )
    names = tuple(identifier(column['name']) for column in detail['columns'])
    declared = tuple(
        str(column.get('type') or '').strip().upper()
        for column in detail['columns']
    )
    booleans = frozenset(BOOLEAN_COLUMNS.get(table, ()))
    return names, declared, booleans


def _canonical_value(value: Any, declared: str, is_boolean: bool) -> Any:
    if value is None:
        return None
    if is_boolean:
        return int(value)
    if declared == 'INTEGER':
        return int(value)
    if declared == 'REAL':
        return float(value)
    return value


def _canonical_row(
    table: str,
    values: Sequence[Any],
    names: Sequence[str],
    declared: Sequence[str],
    booleans: frozenset,
) -> Tuple[Any, ...]:
    canonical = []
    for name, value_type, value in zip(names, declared, values):
        is_boolean = name in booleans
        try:
            canonical.append(_canonical_value(value, value_type, is_boolean))
        except (TypeError, ValueError):
            raise ImportValueError(
                f'{table}.{name}: {_preview(value)} is not representable '
                f'as {value_type or "the declared type"}'
            ) from None
    return tuple(canonical)


def _select_rows(
    connection: Any, table: str, columns: Sequence[str]
) -> Iterator[Tuple[Any, ...]]:
    """Yield target rows in ``columns`` order, ordered by primary key."""
    safe_table = identifier(table)
    selected = ', '.join(f'"{identifier(column)}"' for column in columns)
    cursor = connection.execute(
        f'SELECT {selected} FROM "{safe_table}" ORDER BY "id"'  # nosec B608 - identifiers allow-listed above
    )
    for row in cursor:
        if isinstance(row, dict):
            yield tuple(row[column] for column in columns)
        else:
            yield tuple(row)


def _sums_equal(source: Any, target: Any) -> bool:
    if source == target:
        return True
    try:
        return bool(math.isclose(
            float(source), float(target), rel_tol=1e-12, abs_tol=1e-12
        ))
    except (TypeError, ValueError):
        return False


def compare_table(
    table: str,
    source_rows: Iterable[Sequence[Any]],
    target_rows: Iterable[Sequence[Any]],
    names: Sequence[str],
    declared: Sequence[str],
    booleans: frozenset,
    sum_columns: Sequence[str],
) -> TableVerification:
    """Compare two ordered streams and return a deterministic summary."""
    seed = f'{CHECKSUM_VERSION}\0{table}\0'.encode('utf-8')
    source_hash = hashlib.sha256(seed)
    target_hash = hashlib.sha256(seed)
    source_count = target_count = 0
    source_sums = {column: 0 for column in sum_columns}
    target_sums = {column: 0 for column in sum_columns}
    mismatch = ''
    missing = object()

    for source_row, target_row in zip_longest(
        source_rows, target_rows, fillvalue=missing
    ):
        source_values = target_values = None
        if source_row is not missing:
            source_values = _canonical_row(
                table, source_row, names, declared, booleans
            )
            source_count += 1
            source_hash.update(_row_bytes(source_values))
            for index, column in enumerate(names):
                if column in source_sums:
                    value = source_values[index]
                    if value is not None:
                        source_sums[column] += value
        if target_row is not missing:
            target_values = _canonical_row(
                table, target_row, names, declared, booleans
            )
            target_count += 1
            target_hash.update(_row_bytes(target_values))
            for index, column in enumerate(names):
                if column in target_sums:
                    value = target_values[index]
                    if value is not None:
                        target_sums[column] += value

        if (
            not mismatch
            and source_values is not None
            and target_values is not None
            and source_values != target_values
        ):
            for index, column in enumerate(names):
                if source_values[index] != target_values[index]:
                    row_id = source_values[0]
                    mismatch = (
                        f'row {row_id!r} column {column}: source='
                        f'{_preview(source_values[index])} target='
                        f'{_preview(target_values[index])}'
                    )
                    break

    source_checksum = source_hash.hexdigest()
    target_checksum = target_hash.hexdigest()
    if not mismatch and (
        source_count != target_count or source_checksum != target_checksum
    ):
        mismatch = (
            f'{source_count} source row(s) and {target_count} target row(s); '
            'checksums differ'
        )

    numeric_sums: Dict[str, Dict[str, Any]] = {}
    sums_match = True
    for column in sum_columns:
        source_value = source_sums[column]
        target_value = target_sums[column]
        equal = _sums_equal(source_value, target_value)
        sums_match = sums_match and equal
        numeric_sums[column] = {
            'source': source_value,
            'target': target_value,
            'match': equal,
        }

    return TableVerification(
        table=table,
        source_rows=source_count,
        target_rows=target_count,
        source_checksum=source_checksum,
        target_checksum=target_checksum,
        numeric_sums=numeric_sums,
        match=(
            source_count == target_count
            and source_checksum == target_checksum
            and sums_match
            and not mismatch
        ),
        mismatch=mismatch,
    )


def verify_source_and_target(
    source: Any,
    connection: Any,
    expected: Dict[str, Any],
    repair: bool = False,
) -> Dict[str, Any]:
    """Compare every contract table and return a JSON-ready verification."""
    tables: Dict[str, Any] = {}
    matched_tables = 0
    total_rows = 0
    for table in IMPORT_ORDER:
        names, declared, booleans = _column_meta(table, expected)
        sum_columns = tuple(
            column
            for column in NUMERIC_SUM_COLUMNS.get(table, ())
            if column in names
        )
        source_stream = (
            normalise_row(table, row, expected, repair)
            for row in source.rows(table)
        )
        target_stream = _select_rows(connection, table, names)
        result = compare_table(
            table,
            source_stream,
            target_stream,
            names,
            declared,
            booleans,
            sum_columns,
        )
        tables[table] = result.to_dict()
        if result.match:
            matched_tables += 1
        total_rows += result.source_rows

    matched = matched_tables == len(IMPORT_ORDER)
    return {
        'checked': True,
        'matched': matched,
        'reason': '' if matched else 'one or more tables do not match',
        'checksum_version': CHECKSUM_VERSION,
        'import_order': list(IMPORT_ORDER),
        'tables': tables,
        'summary': {
            'tables': len(IMPORT_ORDER),
            'matched': matched_tables,
            'mismatched': len(IMPORT_ORDER) - matched_tables,
            'rows': total_rows,
        },
    }


def mismatched_tables(verification: Dict[str, Any]) -> Tuple[str, ...]:
    return tuple(
        table
        for table, detail in (verification.get('tables') or {}).items()
        if not detail.get('match')
    )


def describe_mismatch(verification: Dict[str, Any]) -> str:
    names = mismatched_tables(verification)
    if not names:
        return 'no mismatched tables were recorded'
    return ', '.join(names)


__all__ = [
    'TableVerification',
    'compare_table',
    'describe_mismatch',
    'empty_verification',
    'mismatched_tables',
    'verify_source_and_target',
]
