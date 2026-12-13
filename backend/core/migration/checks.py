"""Source-side preflight checks.

Every function reads only the read-only snapshot owned by
:class:`backend.core.migration.source.SourceDatabase` and reports findings via
a :class:`FindingCollector`. No function writes to the source or the target.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Set, Tuple

from backend.core.db.rows import identifier
from backend.core.migration.findings import FindingCollector
from backend.core.migration.source import SourceDatabase

EXPECTED_TABLES: Tuple[str, ...] = (
    'anomaly_runs',
    'dataset_profiles',
    'datasets',
    'jobs',
    'quality_rules',
    'reports',
    'rule_evaluations',
)

JSON_COLUMNS: Dict[str, Tuple[str, ...]] = {
    'anomaly_runs': ('summary_json', 'results_json'),
    'dataset_profiles': ('profile_json',),
    'datasets': ('columns_json', 'schema_json', 'quality_json'),
    'jobs': ('summary_json', 'config_json'),
    'quality_rules': ('params_json',),
    'reports': ('summary_json',),
    'rule_evaluations': ('summary_json', 'results_json'),
}

# ``columns_json`` and rule results are arrays; the remaining JSON contracts are
# objects. A different top-level shape is preserved by the import but is worth
# surfacing to the operator.
JSON_ARRAY_COLUMNS: Set[Tuple[str, str]] = {
    ('datasets', 'columns_json'),
    ('rule_evaluations', 'results_json'),
}

TIMESTAMP_COLUMNS: Dict[str, Tuple[str, ...]] = {
    'anomaly_runs': ('created_at',),
    'dataset_profiles': ('generated_at',),
    'datasets': ('created_at', 'updated_at'),
    'jobs': ('created_at', 'started_at', 'completed_at'),
    'quality_rules': ('created_at', 'updated_at'),
    'reports': ('created_at',),
    'rule_evaluations': ('created_at',),
}

BOOLEAN_COLUMNS: Dict[str, Tuple[str, ...]] = {
    'quality_rules': ('enabled', 'builtin'),
}

NULLABLE_PATH_COLUMNS: Dict[str, Tuple[str, ...]] = {
    'datasets': ('cleaned_path',),
    'jobs': ('output_path', 'quarantine_path'),
}

_TIMESTAMP_RE = re.compile(
    r'^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}'
    r'(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})?$'
)
_HEX = frozenset('0123456789abcdef')


def _preview(value: Any, limit: int = 60) -> str:
    text = repr(value).replace('\n', '\\n').replace('\r', '\\r')
    return text if len(text) <= limit else text[:limit - 3] + '...'


def _is_32_hex(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 32
        and all(character in _HEX for character in value.lower())
    )


def _declared_type(column: Dict[str, Any]) -> str:
    return str(column.get('type') or '').strip().upper()


def _pk_columns(detail: Dict[str, Any]) -> Tuple[str, ...]:
    columns = sorted(
        detail.get('columns', []),
        key=lambda column: int(column.get('pk') or 0),
    )
    return tuple(
        column['name'] for column in columns if int(column.get('pk') or 0)
    )


def _unique_keys(detail: Dict[str, Any]) -> Set[Tuple[str, ...]]:
    return {
        tuple(index['columns'])
        for index in detail.get('indexes', [])
        if int(index.get('unique') or 0)
        and str(index.get('origin') or '') == 'u'
    }


def _explicit_indexes(detail: Dict[str, Any]) -> Set[Tuple[str, str]]:
    return {
        (str(index['name']), tuple(index['columns']))
        for index in detail.get('indexes', [])
        if str(index.get('origin') or '') == 'c'
    }


def _fk_keys(detail: Dict[str, Any]) -> Set[Tuple[str, str, str]]:
    return {
        (
            str(foreign_key.get('from') or ''),
            str(foreign_key.get('table') or ''),
            str(foreign_key.get('to') or ''),
        )
        for foreign_key in detail.get('foreign_keys', [])
    }


def timestamp_status(value: Any) -> Tuple[bool, bool]:
    """Return ``(valid, utc)`` for an ISO-8601 / SQLite timestamp value."""
    if not isinstance(value, str):
        return False, False
    text = value.strip()
    if not _TIMESTAMP_RE.match(text):
        return False, False
    iso_value = text.replace(' ', 'T')
    if iso_value.endswith('Z'):
        iso_value = iso_value[:-1] + '+00:00'
    try:
        parsed = datetime.fromisoformat(iso_value)
    except ValueError:
        return False, False
    if parsed.tzinfo is None:
        return True, True
    return True, parsed.utcoffset() == timedelta(0)


def numeric_kind(value: Any) -> str:
    """Classify a value for numeric compatibility checks."""
    if isinstance(value, bool):
        return 'bool'
    if isinstance(value, int):
        return 'int'
    if isinstance(value, float):
        return 'float'
    if isinstance(value, str):
        try:
            float(value.strip())
        except ValueError:
            return 'non_numeric'
        return 'numeric_text'
    return 'other'


def check_integrity(source: SourceDatabase,
                    findings: FindingCollector) -> None:
    if source.integrity_check != 'ok':
        findings.error(
            'SRC-INTEGRITY',
            f'integrity_check returned {source.integrity_check[:200]!r}',
            action='restore the database from a verified backup before migrating',
        )
    if source.foreign_key_violations:
        findings.error(
            'SRC-FK-VIOLATION',
            f'foreign_key_check returned {source.foreign_key_violations} '
            'violation(s)',
            action='repair the declared foreign keys before migrating',
        )


def check_schema(source: SourceDatabase, expected: Dict[str, Any],
                 findings: FindingCollector) -> None:
    actual_tables = set(source.schema['tables'])
    expected_tables = set(expected['tables'])
    for table in sorted(expected_tables - actual_tables):
        findings.error(
            'SRC-SCHEMA-MISSING-TABLE',
            f'required table {table!r} is missing',
            table=table,
            action='restore the table or upgrade the source schema before importing',
        )
    for table in sorted(actual_tables - expected_tables):
        findings.warning(
            'SRC-SCHEMA-EXTRA-TABLE',
            f'table {table!r} is not part of the migration contract',
            table=table,
            action='the table will not be imported; confirm it is not needed',
        )

    for table in sorted(expected_tables & actual_tables):
        expected_detail = expected['tables_detail'][table]
        actual_detail = source.schema['tables_detail'][table]
        expected_columns = {
            column['name']: column for column in expected_detail['columns']
        }
        actual_columns = {
            column['name']: column for column in actual_detail['columns']
        }

        for column in sorted(set(expected_columns) - set(actual_columns)):
            findings.error(
                'SRC-SCHEMA-MISSING-COLUMN',
                f'required column {table}.{column} is missing',
                table=table,
                column=column,
                action='restore the column or upgrade the source schema',
            )
        for column in sorted(set(actual_columns) - set(expected_columns)):
            findings.warning(
                'SRC-SCHEMA-EXTRA-COLUMN',
                f'column {table}.{column} is not part of the migration contract',
                table=table,
                column=column,
                action='the column will not be imported',
            )

        for column in sorted(set(expected_columns) & set(actual_columns)):
            expected_type = _declared_type(expected_columns[column])
            actual_type = _declared_type(actual_columns[column])
            if expected_type != actual_type:
                findings.warning(
                    'SRC-SCHEMA-COLUMN-TYPE',
                    f'{table}.{column} is declared {actual_type or "(none)"} '
                    f'in the source; this build expects {expected_type}',
                    table=table,
                    column=column,
                    action='confirm the SQLite type affinity before importing',
                )

        expected_pk = _pk_columns(expected_detail)
        actual_pk = _pk_columns(actual_detail)
        if actual_pk != expected_pk:
            findings.error(
                'SRC-SCHEMA-PRIMARY-KEY',
                f'{table} primary key is {actual_pk or "(none)"}; '
                f'this build expects {expected_pk}',
                table=table,
                action='repair the source primary key before importing',
            )

        expected_fks = _fk_keys(expected_detail)
        actual_fks = _fk_keys(actual_detail)
        for source_column, target_table, target_column in sorted(
            expected_fks - actual_fks
        ):
            findings.warning(
                'SRC-SCHEMA-MISSING-FOREIGN-KEY',
                f'{table}.{source_column} no longer declares '
                f'FOREIGN KEY -> {target_table}.{target_column}',
                table=table,
                column=source_column,
                action='the data check below still verifies the reference',
            )
        for source_column, target_table, target_column in sorted(
            actual_fks - expected_fks
        ):
            findings.warning(
                'SRC-SCHEMA-EXTRA-FOREIGN-KEY',
                f'{table}.{source_column} declares an unexpected '
                f'FOREIGN KEY -> {target_table}.{target_column}',
                table=table,
                column=source_column,
                action='confirm the extra constraint is intentional',
            )

        expected_unique = _unique_keys(expected_detail)
        actual_unique = _unique_keys(actual_detail)
        for columns in sorted(expected_unique - actual_unique):
            findings.warning(
                'SRC-SCHEMA-MISSING-UNIQUE',
                f'{table} no longer declares UNIQUE({", ".join(columns)})',
                table=table,
                action='the duplicate check below still verifies the key',
            )

        expected_indexes = _explicit_indexes(expected_detail)
        actual_indexes = _explicit_indexes(actual_detail)
        for name, columns in sorted(expected_indexes - actual_indexes):
            findings.warning(
                'SRC-SCHEMA-MISSING-INDEX',
                f'index {name!r} on {table}({", ".join(columns)}) is missing',
                table=table,
                action='the import does not require it, but queries may be slower',
            )
        for name, columns in sorted(actual_indexes - expected_indexes):
            findings.warning(
                'SRC-SCHEMA-EXTRA-INDEX',
                f'index {name!r} on {table}({", ".join(columns)}) is not in '
                'the migration contract',
                table=table,
                action='the index is not migrated',
            )


def check_primary_keys(source: SourceDatabase, expected: Dict[str, Any],
                       findings: FindingCollector) -> None:
    for table in sorted(expected['tables']):
        if table not in source.schema['tables_detail']:
            continue
        if 'id' not in source.columns(table):
            continue
        safe_table = identifier(table)
        duplicates = source.query(
            f'SELECT "id" AS id, COUNT(*) AS count FROM "{safe_table}" '  # nosec B608 - identifier allow-listed above
            f'GROUP BY "id" HAVING COUNT(*) > 1 ORDER BY "id"'
        )
        for row in duplicates:
            findings.error(
                'SRC-DUPLICATE-PRIMARY-KEY',
                f'{table} id {_preview(row["id"])} occurs '
                f'{int(row["count"])} times',
                table=table,
                row_id=str(row['id']),
                column='id',
                action='resolve the duplicate primary key before importing',
            )
        for row in source.rows(table):
            value = row.get('id')
            row_id = '' if value is None else str(value)
            if value is None or (
                isinstance(value, str) and not value.strip()
            ):
                findings.error(
                    'SRC-ID-MISSING',
                    f'{table} row has an empty id',
                    table=table,
                    row_id=row_id,
                    column='id',
                    action='assign a stable id before importing',
                )
            elif not _is_32_hex(value):
                findings.warning(
                    'SRC-ID-FORMAT',
                    f'{table} id {_preview(value)} is not a 32-character '
                    'hex value; it will be preserved exactly as-is',
                    table=table,
                    row_id=row_id,
                    column='id',
                    action='confirm the id format is intentional',
                )


def check_required_nulls(source: SourceDatabase, expected: Dict[str, Any],
                         findings: FindingCollector) -> None:
    for table in sorted(expected['tables']):
        if table not in source.schema['tables_detail']:
            continue
        actual_columns = source.columns(table)
        safe_table = identifier(table)
        for column in expected['tables_detail'][table]['columns']:
            name = column['name']
            if not int(column.get('notnull') or 0) or name == 'id':
                continue
            if name not in actual_columns:
                continue
            safe_column = identifier(name)
            count_row = source.query(
                f'SELECT COUNT(*) AS count FROM "{safe_table}" '  # nosec B608 - identifier allow-listed above
                f'WHERE "{safe_column}" IS NULL'
            )[0]
            count = int(count_row['count'])
            if not count:
                continue
            samples = source.query(
                f'SELECT "id" AS id FROM "{safe_table}" '  # nosec B608 - identifier allow-listed above
                f'WHERE "{safe_column}" IS NULL ORDER BY "id" LIMIT 5'
            )
            sample_ids = ', '.join(str(row['id']) for row in samples)
            findings.error(
                'SRC-NULL-REQUIRED',
                f'{count} row(s) have NULL in required column '
                f'{table}.{name} (e.g. {sample_ids})',
                table=table,
                column=name,
                action='populate the required value before importing',
            )


def check_referential(source: SourceDatabase,
                      findings: FindingCollector) -> None:
    actual_tables = set(source.schema['tables'])
    if {'reports', 'datasets'} <= actual_tables:
        orphan_datasets = source.query(
            'SELECT child."id" AS id, child."dataset_id" AS dataset_id '
            'FROM "reports" AS child '
            'LEFT JOIN "datasets" AS parent '
            'ON parent."id" = child."dataset_id" '
            'WHERE parent."id" IS NULL ORDER BY child."id"'
        )
        for row in orphan_datasets:
            findings.error(
                'REF-REPORTS-DATASET-MISSING',
                f'report {row["id"]} references missing dataset '
                f'{_preview(row["dataset_id"])}',
                table='reports',
                row_id=str(row['id']),
                column='dataset_id',
                action='delete or repoint the report before importing',
            )
    if {'reports', 'jobs'} <= actual_tables:
        orphan_jobs = source.query(
            'SELECT child."id" AS id, child."job_id" AS job_id '
            'FROM "reports" AS child '
            'LEFT JOIN "jobs" AS parent ON parent."id" = child."job_id" '
            'WHERE child."job_id" IS NOT NULL AND parent."id" IS NULL '
            'ORDER BY child."id"'
        )
        for row in orphan_jobs:
            findings.error(
                'REF-REPORTS-JOB-MISSING',
                f'report {row["id"]} references missing job '
                f'{_preview(row["job_id"])}',
                table='reports',
                row_id=str(row['id']),
                column='job_id',
                action='delete or repoint the report before importing',
            )

    for table in ('jobs', 'dataset_profiles', 'rule_evaluations',
                  'anomaly_runs'):
        if table not in actual_tables or 'datasets' not in actual_tables:
            continue
        safe_table = identifier(table)
        orphans = source.query(
            f'SELECT child."id" AS id, child."dataset_id" AS dataset_id '  # nosec B608 - identifier allow-listed above
            f'FROM "{safe_table}" AS child '
            f'LEFT JOIN "datasets" AS parent '
            f'ON parent."id" = child."dataset_id" '
            f'WHERE parent."id" IS NULL ORDER BY child."id"'
        )
        for row in orphans:
            findings.error(
                'REF-DATASET-MISSING',
                f'{table} row {row["id"]} references missing dataset '
                f'{_preview(row["dataset_id"])}',
                table=table,
                row_id=str(row['id']),
                column='dataset_id',
                action='delete or repoint the row before importing',
            )


def check_uniqueness(source: SourceDatabase,
                     findings: FindingCollector) -> None:
    actual_tables = set(source.schema['tables'])
    if 'jobs' in actual_tables:
        duplicates = source.query(
            "SELECT \"dataset_id\" AS dataset_id, COUNT(*) AS count "
            "FROM \"jobs\" WHERE \"status\" IN ('queued', 'running') "
            'GROUP BY "dataset_id" HAVING COUNT(*) > 1 '
            'ORDER BY "dataset_id"'
        )
        for row in duplicates:
            findings.error(
                'JOB-DUPLICATE-ACTIVE',
                f'dataset {row["dataset_id"]} has {int(row["count"])} '
                'queued/running jobs',
                table='jobs',
                row_id=str(row['dataset_id']),
                column='dataset_id',
                action='finish or cancel all but one active job before importing',
            )
    if 'dataset_profiles' in actual_tables:
        duplicates = source.query(
            'SELECT "dataset_id" AS dataset_id, "source" AS source, '
            'COUNT(*) AS count FROM "dataset_profiles" '
            'GROUP BY "dataset_id", "source" HAVING COUNT(*) > 1 '
            'ORDER BY "dataset_id", "source"'
        )
        for row in duplicates:
            findings.error(
                'PROFILE-DUPLICATE-KEY',
                f'dataset {row["dataset_id"]} source {_preview(row["source"])} '
                f'has {int(row["count"])} profiles',
                table='dataset_profiles',
                row_id=str(row['dataset_id']),
                column='source',
                action='keep one profile per (dataset_id, source) before importing',
            )
    if 'quality_rules' in actual_tables:
        duplicates = source.query(
            'SELECT "rule_key" AS rule_key, COUNT(*) AS count '
            'FROM "quality_rules" GROUP BY "rule_key" HAVING COUNT(*) > 1 '
            'ORDER BY "rule_key"'
        )
        for row in duplicates:
            findings.error(
                'RULE-DUPLICATE-KEY',
                f'rule_key {_preview(row["rule_key"])} occurs '
                f'{int(row["count"])} times',
                table='quality_rules',
                row_id=str(row['rule_key']),
                column='rule_key',
                action='keep one row per rule_key before importing',
            )


def _check_cell(table: str, column: Dict[str, Any], value: Any,
                findings: FindingCollector, row_id: str) -> None:
    name = column['name']
    declared = _declared_type(column)
    is_boolean = name in BOOLEAN_COLUMNS.get(table, ())
    is_json = name in JSON_COLUMNS.get(table, ())
    is_timestamp = name in TIMESTAMP_COLUMNS.get(table, ())
    is_path = name in NULLABLE_PATH_COLUMNS.get(table, ())

    if value is None:
        return

    if not is_boolean:
        kind = numeric_kind(value)
        if declared == 'TEXT':
            if not isinstance(value, str):
                findings.error(
                    'VALUE-TYPE-MISMATCH',
                    f'{table}.{name} contains {_preview(value)}; the target '
                    'column is TEXT',
                    table=table,
                    row_id=row_id,
                    column=name,
                    action='convert the value to text before importing',
                )
        elif declared == 'INTEGER':
            if kind == 'int':
                pass
            elif kind == 'bool':
                findings.error(
                    'VALUE-TYPE-MISMATCH',
                    f'{table}.{name} contains a boolean {_preview(value)}; '
                    'the target column is BIGINT',
                    table=table,
                    row_id=row_id,
                    column=name,
                    action='store an integer, not a boolean',
                )
            elif kind == 'float':
                if float(value).is_integer():
                    findings.repairable(
                        'VALUE-FLOAT-INTEGER',
                        f'{table}.{name} contains {_preview(value)}; the '
                        'target column is BIGINT',
                        table=table,
                        row_id=row_id,
                        column=name,
                        action='coerce the integral float to an integer during import',
                    )
                else:
                    findings.error(
                        'VALUE-NON-INTEGER',
                        f'{table}.{name} contains a fractional value '
                        f'{_preview(value)}; the target column is BIGINT',
                        table=table,
                        row_id=row_id,
                        column=name,
                        action='correct the value before importing',
                    )
            elif kind == 'numeric_text':
                try:
                    integral = float(str(value).strip()).is_integer()
                except ValueError:
                    integral = False
                if integral:
                    findings.repairable(
                        'VALUE-NUMERIC-TEXT',
                        f'{table}.{name} stores the number as text '
                        f'{_preview(value)}; the target column is BIGINT',
                        table=table,
                        row_id=row_id,
                        column=name,
                        action='coerce the numeric text during import',
                    )
                else:
                    findings.error(
                        'VALUE-NON-INTEGER',
                        f'{table}.{name} contains non-integral text '
                        f'{_preview(value)}; the target column is BIGINT',
                        table=table,
                        row_id=row_id,
                        column=name,
                        action='correct the value before importing',
                    )
            else:
                findings.error(
                    'VALUE-NON-NUMERIC',
                    f'{table}.{name} contains non-numeric text '
                    f'{_preview(value)}; the target column is BIGINT',
                    table=table,
                    row_id=row_id,
                    column=name,
                    action='correct the value before importing',
                )
        elif declared == 'REAL':
            if kind in ('int', 'float'):
                pass
            elif kind == 'numeric_text':
                findings.repairable(
                    'VALUE-NUMERIC-TEXT',
                    f'{table}.{name} stores the number as text '
                    f'{_preview(value)}; the target column is DOUBLE PRECISION',
                    table=table,
                    row_id=row_id,
                    column=name,
                    action='coerce the numeric text during import',
                )
            else:
                findings.error(
                    'VALUE-NON-NUMERIC',
                    f'{table}.{name} contains non-numeric text '
                    f'{_preview(value)}; the target column is DOUBLE PRECISION',
                    table=table,
                    row_id=row_id,
                    column=name,
                    action='correct the value before importing',
                )

    if is_boolean:
        if isinstance(value, int) and not isinstance(value, bool) and value in (0, 1):
            pass
        elif isinstance(value, str) and value.strip() in ('0', '1'):
            findings.repairable(
                'VALUE-BOOLEAN-TEXT',
                f'{table}.{name} stores the flag as text {_preview(value)}; '
                'the target column is SMALLINT 0/1',
                table=table,
                row_id=row_id,
                column=name,
                action='coerce the flag to 0/1 during import',
            )
        else:
            findings.error(
                'VALUE-INVALID-BOOLEAN',
                f'{table}.{name} is {_preview(value)}; only 0 and 1 are valid',
                table=table,
                row_id=row_id,
                column=name,
                action='correct the flag to 0 or 1 before importing',
            )

    if is_json:
        if not isinstance(value, str):
            findings.error(
                'VALUE-INVALID-JSON',
                f'{table}.{name} is not JSON text ({_preview(value)})',
                table=table,
                row_id=row_id,
                column=name,
                action='store a JSON-encoded value before importing',
            )
        else:
            try:
                parsed = json.loads(value)
            except (TypeError, ValueError) as exc:
                findings.error(
                    'VALUE-INVALID-JSON',
                    f'{table}.{name} does not parse as JSON: {exc}',
                    table=table,
                    row_id=row_id,
                    column=name,
                    action='correct or re-export the JSON value before importing',
                )
            else:
                expected_shape = (
                    list if (table, name) in JSON_ARRAY_COLUMNS else dict
                )
                if not isinstance(parsed, expected_shape):
                    findings.warning(
                        'VALUE-JSON-SHAPE',
                        f'{table}.{name} parses as '
                        f'{type(parsed).__name__}, expected '
                        f'{expected_shape.__name__}',
                        table=table,
                        row_id=row_id,
                        column=name,
                        action='confirm the JSON shape is intentional',
                    )

    if is_timestamp:
        valid, utc = timestamp_status(value)
        if not valid:
            findings.error(
                'VALUE-INVALID-TIMESTAMP',
                f'{table}.{name} is not an ISO-8601 timestamp '
                f'({_preview(value)})',
                table=table,
                row_id=row_id,
                column=name,
                action='store a valid ISO-8601 UTC timestamp before importing',
            )
        elif not utc:
            findings.warning(
                'VALUE-TIMESTAMP-OFFSET',
                f'{table}.{name} has a non-UTC offset ({_preview(value)})',
                table=table,
                row_id=row_id,
                column=name,
                action='normalise the value to UTC before importing',
            )

    if is_path and isinstance(value, str) and value == '':
        findings.repairable(
            'VALUE-EMPTY-PATH',
            f'{table}.{name} is an empty string; the target expects NULL or a path',
            table=table,
            row_id=row_id,
            column=name,
            action='normalise the empty string to NULL during import',
        )

    if table == 'jobs' and name == 'execution_mode':
        if isinstance(value, str) and not value.strip():
            findings.repairable(
                'JOB-EXECUTION-MODE-MISSING',
                f'job {row_id} has an empty execution_mode',
                table=table,
                row_id=row_id,
                column=name,
                action="fall back to 'hadoop' when mode is 'hadoop', else 'local'",
            )


def check_values(source: SourceDatabase, expected: Dict[str, Any],
                 findings: FindingCollector) -> None:
    for table in sorted(expected['tables']):
        if table not in source.schema['tables_detail']:
            continue
        actual_columns = source.columns(table)
        columns = [
            column
            for column in expected['tables_detail'][table]['columns']
            if column['name'] in actual_columns
        ]
        for row in source.rows(table):
            raw_id = row.get('id')
            row_id = '' if raw_id is None else str(raw_id)
            for column in columns:
                _check_cell(
                    table, column, row.get(column['name']), findings, row_id
                )


__all__ = [
    'BOOLEAN_COLUMNS',
    'EXPECTED_TABLES',
    'JSON_ARRAY_COLUMNS',
    'JSON_COLUMNS',
    'NULLABLE_PATH_COLUMNS',
    'TIMESTAMP_COLUMNS',
    'check_integrity',
    'check_primary_keys',
    'check_referential',
    'check_required_nulls',
    'check_schema',
    'check_uniqueness',
    'check_values',
    'numeric_kind',
    'timestamp_status',
]
