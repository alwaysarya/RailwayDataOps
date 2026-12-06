"""Advanced data quality rules engine.

Rules are persisted definitions (built-in railway checks plus user-defined
ones), evaluated against the real dataset contents. Every result reports the
exact number of violating rows, samples of the offending values and a weighted
score derived from rule severity.

Safety: rule types are a closed whitelist. There is no ``eval``/``exec`` and
regular expressions are compiled and validated before they are stored.
"""
from __future__ import annotations

import hashlib
import json
import operator
import re
import uuid
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

from backend.core import database
from backend.core.settings import load_config_file
from backend.services import dataset_service
from backend.services.dataset_service import DatasetError, read_csv_robust
from backend.services.quality_service import detect_schema, missing_mask

DIMENSIONS = ['completeness', 'uniqueness', 'validity', 'consistency', 'accuracy', 'timeliness']
SEVERITIES = ['critical', 'high', 'medium', 'low']
SEVERITY_WEIGHTS = {'critical': 4.0, 'high': 3.0, 'medium': 2.0, 'low': 1.0}

COLUMN_RULE_TYPES = {'not_null', 'unique', 'numeric', 'allowed_values', 'regex', 'date'}
TABLE_RULE_TYPES = {'row_count_min', 'required_columns', 'duplicate_rows'}
COMPARISON_RULE_TYPES = {'comparison'}
RULE_TYPES = COLUMN_RULE_TYPES | TABLE_RULE_TYPES | COMPARISON_RULE_TYPES
COMPARISON_OPERATORS = ['>=', '>', '<=', '<', '==', '!=']
OPERATORS = {
    '>=': operator.ge,
    '>': operator.gt,
    '<=': operator.le,
    '<': operator.lt,
    '==': operator.eq,
    '!=': operator.ne,
}
COMPARISON_MODES = ['datetime', 'number']
SAMPLE_LIMIT = 5

_OPPOSITE = {'==': '!=', '!=': '==', '>=': '<', '<=': '>', '>': '<=', '<': '>='}


class RuleError(Exception):
    """User-facing rule validation or lookup error."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _bool(value: Any, default: bool = False) -> bool:
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


def _float(value: Any, field: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise RuleError(f'{field} must be a number.') from None
    return number


def _limit_text(value: Any, max_length: int, field: str) -> str:
    text = '' if value is None else str(value).strip()
    if len(text) > max_length:
        raise RuleError(f'{field} must be at most {max_length} characters.')
    return text


def _split_values(value: Any) -> List[str]:
    if isinstance(value, str):
        items = value.split(',')
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        items = []
    return [str(item).strip() for item in items if str(item).strip()]


# --------------------------------------------------------------------------
# Built-in rule catalog
# --------------------------------------------------------------------------

def _builtin_definitions() -> List[Dict[str, Any]]:
    cfg = load_config_file('quality_rules.yaml')
    required = cfg.get('required_fields') or ['train_id', 'station', 'status']
    statuses = cfg.get('valid_statuses') or [
        'on time', 'delayed', 'cancelled', 'canceled', 'early', 'departed', 'arrived', 'running',
    ]
    numeric_fields = cfg.get('numeric_fields') or ['platform', 'delay_minutes', 'passengers']
    date_fields = cfg.get('date_fields') or ['arrival_time', 'departure_time']

    definitions: List[Dict[str, Any]] = []

    def add(rule_key, name, description, dimension, rule_type, column, params,
            severity='high', threshold=0.0):
        if rule_type not in RULE_TYPES:
            return
        definitions.append({
            'rule_key': rule_key,
            'name': name,
            'description': description,
            'dimension': dimension,
            'rule_type': rule_type,
            'target': 'column' if rule_type in COLUMN_RULE_TYPES else 'table',
            'column_name': column,
            'params': params,
            'severity': severity,
            'max_violation_percentage': threshold,
        })

    add(
        'builtin.row_count',
        'Dataset contains records',
        'The dataset must contain at least one data row.',
        'completeness', 'row_count_min', None, {'min_rows': 1}, 'critical',
    )
    add(
        'builtin.required_columns',
        'Required railway columns are present',
        'Every configured canonical railway field must exist as a column.',
        'completeness', 'required_columns', None, {'columns': list(required)}, 'high',
    )
    add(
        'builtin.duplicate_rows',
        'No duplicate rows',
        'Fully duplicated records make operational reporting unreliable.',
        'uniqueness', 'duplicate_rows', None, {}, 'high',
    )
    for field in required:
        add(
            f'builtin.not_null.{field}',
            f'{field} is populated',
            f'Every row must carry a value for {field}.',
            'completeness', 'not_null', field, {}, 'high',
        )
    add(
        'builtin.valid_status',
        'Status uses an allowed value',
        'Train status must be one of the configured operational states.',
        'validity', 'allowed_values', 'status',
        {'values': sorted({str(v) for v in statuses}), 'case_insensitive': True}, 'high',
    )

    numeric_meta: Dict[str, Dict[str, Any]] = {
        'platform': {'min': 1, 'max': 20, 'allow_negative': False},
        'delay_minutes': {'allow_negative': True},
        'passengers': {'min': 0, 'allow_negative': False},
    }
    for field in numeric_fields:
        add(
            f'builtin.numeric.{field}',
            f'{field} is numeric',
            f'{field} must contain valid numbers inside its allowed range.',
            'validity', 'numeric', field, numeric_meta.get(field, {'allow_negative': False}), 'high',
        )
    for field in date_fields:
        add(
            f'builtin.valid_date.{field}',
            f'{field} is a valid date',
            f'{field} must parse as a real date/time value.',
            'validity', 'date', field, {}, 'high',
        )
    add(
        'builtin.departure_after_arrival',
        'Departure is not before arrival',
        'For each record, departure_time must be greater than or equal to arrival_time.',
        'consistency', 'comparison', None,
        {'left': 'departure_time', 'right': 'arrival_time', 'operator': '>=', 'as': 'datetime'},
        'high',
    )
    return definitions


def ensure_builtin_rules() -> int:
    """Seed built-in rules once. Existing (possibly edited) rows are untouched."""
    created = 0
    now = _now()
    for definition in _builtin_definitions():
        existing = database.query_one(
            'SELECT id FROM quality_rules WHERE rule_key = ?', (definition['rule_key'],)
        )
        if existing:
            continue
        database.execute(
            """
            INSERT INTO quality_rules
                (id, rule_key, name, description, dimension, rule_type, target,
                 column_name, params_json, severity, max_violation_percentage,
                 enabled, builtin, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
            """,
            (
                uuid.uuid4().hex, definition['rule_key'], definition['name'],
                definition['description'], definition['dimension'], definition['rule_type'],
                definition['target'], definition['column_name'],
                json.dumps(definition['params']), definition['severity'],
                float(definition['max_violation_percentage']), now, now,
            ),
        )
        created += 1
    return created


# --------------------------------------------------------------------------
# Rule CRUD
# --------------------------------------------------------------------------

def _rule_from_row(row: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(row)
    out['params'] = database.json_load(row.get('params_json'), {})
    out.pop('params_json', None)
    out['enabled'] = bool(row.get('enabled'))
    out['builtin'] = bool(row.get('builtin'))
    out['max_violation_percentage'] = float(row.get('max_violation_percentage') or 0)
    return out


def list_rules(dimension: Optional[str] = None, enabled_only: bool = False) -> List[Dict[str, Any]]:
    sql = 'SELECT * FROM quality_rules'
    clauses = []
    params: List[Any] = []
    if dimension:
        if dimension not in DIMENSIONS:
            raise RuleError(f'Unknown dimension: {dimension}')
        clauses.append('dimension = ?')
        params.append(dimension)
    if enabled_only:
        clauses.append('enabled = 1')
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    rows = database.query_all(sql, params)
    rules = [_rule_from_row(row) for row in rows]
    order = {name: index for index, name in enumerate(DIMENSIONS)}
    rules.sort(key=lambda r: (order.get(r['dimension'], 99), not r['builtin'], r['name'].lower()))
    return rules


def get_rule(rule_id: str) -> Dict[str, Any]:
    row = database.query_one('SELECT * FROM quality_rules WHERE id = ?', (rule_id,))
    if not row:
        raise RuleError('Rule not found', 404)
    return _rule_from_row(row)


def _sanitize_params(rule_type: str, params: Any) -> Dict[str, Any]:
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise RuleError('Rule parameters must be an object.')

    if rule_type == 'numeric':
        out: Dict[str, Any] = {'allow_negative': _bool(params.get('allow_negative'), False)}
        for key in ('min', 'max'):
            raw = params.get(key)
            if raw is not None and raw != '':
                out[key] = _float(raw, key)
        if 'min' in out and 'max' in out and out['min'] > out['max']:
            raise RuleError('numeric min cannot be greater than max.')
        return out

    if rule_type == 'allowed_values':
        values = _split_values(params.get('values'))
        if not values:
            raise RuleError('allowed_values requires at least one allowed value.')
        return {
            'values': values,
            'case_insensitive': _bool(params.get('case_insensitive'), True),
        }

    if rule_type == 'regex':
        pattern = params.get('pattern')
        if not isinstance(pattern, str) or not pattern.strip():
            raise RuleError('regex requires a pattern.')
        try:
            re.compile(pattern)
        except re.error as exc:
            raise RuleError(f'Invalid regular expression: {exc}') from None
        mode = str(params.get('match_mode') or 'full').lower()
        if mode not in ('full', 'search'):
            raise RuleError("regex match_mode must be 'full' or 'search'.")
        return {'pattern': pattern, 'match_mode': mode}

    if rule_type == 'date':
        out = {}
        for key in ('min_date', 'max_date'):
            raw = params.get(key)
            if raw is not None and raw != '':
                parsed = pd.to_datetime(raw, errors='coerce')
                if pd.isna(parsed):
                    raise RuleError(f'{key} must be a valid date.')
                out[key] = parsed.isoformat()
        if 'min_date' in out and 'max_date' in out and out['min_date'] > out['max_date']:
            raise RuleError('min_date cannot be after max_date.')
        return out

    if rule_type == 'row_count_min':
        try:
            min_rows = int(params.get('min_rows', 1))
        except (TypeError, ValueError):
            raise RuleError('min_rows must be an integer.') from None
        if min_rows < 0:
            raise RuleError('min_rows cannot be negative.')
        return {'min_rows': min_rows}

    if rule_type == 'required_columns':
        columns = _split_values(params.get('columns'))
        if not columns:
            raise RuleError('required_columns requires at least one column name.')
        return {'columns': columns}

    if rule_type == 'comparison':
        left = _limit_text(params.get('left'), 120, 'left column')
        right = _limit_text(params.get('right'), 120, 'right column')
        if not left or not right:
            raise RuleError('comparison requires left and right column names.')
        op = str(params.get('operator') or '>=')
        if op not in COMPARISON_OPERATORS:
            raise RuleError(f'comparison operator must be one of {", ".join(COMPARISON_OPERATORS)}.')
        mode = str(params.get('as') or 'number').lower()
        if mode not in COMPARISON_MODES:
            raise RuleError("comparison 'as' must be 'number' or 'datetime'.")
        return {'left': left, 'right': right, 'operator': op, 'as': mode}

    return {}


def _normalize_rule(data: Dict[str, Any], current: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise RuleError('A rule payload is required.')
    base = current or {}
    merged = dict(base)
    for key in ('name', 'description', 'dimension', 'rule_type', 'column_name', 'column',
                'params', 'severity', 'max_violation_percentage', 'enabled'):
        if key in data:
            merged[key] = data[key]

    if current and current.get('builtin'):
        protected = {
            'name', 'description', 'dimension', 'rule_type', 'target', 'column_name',
        }
        for key in protected:
            if key in data and data.get(key) not in (None, '') and data.get(key) != current.get(key):
                label = 'column' if key == 'column_name' else key
                raise RuleError(f'Built-in rules cannot change their {label}.')

    name = _limit_text(merged.get('name'), 120, 'name')
    if not name:
        raise RuleError('Rule name is required.')
    description = _limit_text(merged.get('description', ''), 500, 'description')
    dimension = str(merged.get('dimension') or '').strip().lower()
    if dimension not in DIMENSIONS:
        raise RuleError(f'dimension must be one of {", ".join(DIMENSIONS)}.')
    rule_type = str(merged.get('rule_type') or '').strip().lower()
    if rule_type not in RULE_TYPES:
        raise RuleError(f'rule_type must be one of {", ".join(sorted(RULE_TYPES))}.')

    target = 'column' if rule_type in COLUMN_RULE_TYPES else 'table'
    column = merged.get('column_name') or merged.get('column')
    if rule_type in COLUMN_RULE_TYPES:
        column = _limit_text(column, 120, 'column')
        if not column:
            raise RuleError('A column is required for this rule type.')
    else:
        column = None

    severity = str(merged.get('severity') or 'medium').strip().lower()
    if severity not in SEVERITIES:
        raise RuleError(f'severity must be one of {", ".join(SEVERITIES)}.')
    try:
        threshold = float(merged.get('max_violation_percentage', 0) or 0)
    except (TypeError, ValueError):
        raise RuleError('max_violation_percentage must be a number.') from None
    if threshold < 0 or threshold > 100:
        raise RuleError('max_violation_percentage must be between 0 and 100.')

    params = _sanitize_params(rule_type, merged.get('params'))
    return {
        'name': name,
        'description': description,
        'dimension': dimension,
        'rule_type': rule_type,
        'target': target,
        'column_name': column,
        'params': params,
        'severity': severity,
        'max_violation_percentage': round(threshold, 2),
        'enabled': 1 if _bool(merged.get('enabled'), True) else 0,
    }


def create_rule(payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized = _normalize_rule(payload)
    rule_id = uuid.uuid4().hex
    now = _now()
    database.execute(
        """
        INSERT INTO quality_rules
            (id, rule_key, name, description, dimension, rule_type, target,
             column_name, params_json, severity, max_violation_percentage,
             enabled, builtin, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
        """,
        (
            rule_id, f'custom.{rule_id}', normalized['name'], normalized['description'],
            normalized['dimension'], normalized['rule_type'], normalized['target'],
            normalized['column_name'], json.dumps(normalized['params']),
            normalized['severity'], normalized['max_violation_percentage'],
            normalized['enabled'], now, now,
        ),
    )
    return get_rule(rule_id)


def update_rule(rule_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    current = get_rule(rule_id)
    normalized = _normalize_rule(payload, current=current)
    database.execute(
        """
        UPDATE quality_rules SET
            name = ?, description = ?, dimension = ?, rule_type = ?, target = ?,
            column_name = ?, params_json = ?, severity = ?,
            max_violation_percentage = ?, enabled = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            normalized['name'], normalized['description'], normalized['dimension'],
            normalized['rule_type'], normalized['target'], normalized['column_name'],
            json.dumps(normalized['params']), normalized['severity'],
            normalized['max_violation_percentage'], normalized['enabled'], _now(), rule_id,
        ),
    )
    return get_rule(rule_id)


def delete_rule(rule_id: str) -> str:
    rule = get_rule(rule_id)
    if rule['builtin']:
        raise RuleError('Built-in rules cannot be deleted. Disable them instead.')
    database.execute('DELETE FROM quality_rules WHERE id = ?', (rule_id,))
    return rule_id


def rule_meta() -> Dict[str, Any]:
    return {
        'dimensions': DIMENSIONS,
        'severities': SEVERITIES,
        'severity_weights': SEVERITY_WEIGHTS,
        'rule_types': sorted(RULE_TYPES),
        'column_rule_types': sorted(COLUMN_RULE_TYPES),
        'table_rule_types': sorted(TABLE_RULE_TYPES),
        'comparison_operators': COMPARISON_OPERATORS,
        'comparison_modes': COMPARISON_MODES,
        'targets': ['column', 'table'],
    }


# --------------------------------------------------------------------------
# Evaluation engine
# --------------------------------------------------------------------------

def _resolve_column(df: pd.DataFrame, schema: Dict[str, Any], name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    if name in df.columns:
        return name
    mapped = (schema.get('mapping') or {}).get(name)
    if mapped in df.columns:
        return mapped
    normalized = {str(col).strip().lower(): col for col in df.columns}
    return normalized.get(str(name).strip().lower())


def _clip(value: Any, limit: int = 120) -> str:
    text = '' if value is None else str(value)
    if len(text) > limit:
        return text[:limit - 1] + '…'
    return text


def _row_samples(df: pd.DataFrame, mask, columns: List[str]) -> List[Dict[str, Any]]:
    if mask is None or df.empty:
        return []
    if not isinstance(mask, pd.Series):
        mask = pd.Series(mask, index=df.index)
    mask = mask.reindex(df.index, fill_value=False)
    subset = df.loc[mask, [c for c in columns if c in df.columns]].head(SAMPLE_LIMIT)
    return [
        {
            'row': int(index) + 1 if isinstance(index, (int,)) else str(index),
            'values': {str(col): _clip(row[col]) for col in subset.columns},
        }
        for index, row in subset.iterrows()
    ]


def _status_for(violations: int, total: int, threshold: float) -> str:
    if total <= 0:
        return 'skipped'
    percentage = violations / total * 100
    return 'pass' if percentage <= threshold + 1e-9 else 'fail'


def _make_result(rule: Dict[str, Any], status: str, total: int, violations: int,
                 message: str, samples: Optional[List[Dict[str, Any]]] = None,
                 details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    percentage = round(violations / total * 100, 2) if total else 0.0
    return {
        'rule_id': rule['id'],
        'rule_key': rule.get('rule_key'),
        'name': rule['name'],
        'description': rule.get('description') or '',
        'dimension': rule['dimension'],
        'rule_type': rule['rule_type'],
        'severity': rule['severity'],
        'target': rule['target'],
        'column': rule.get('column_name'),
        'status': status,
        'total': int(total),
        'violations': int(violations),
        'violation_percentage': percentage,
        'threshold': float(rule.get('max_violation_percentage') or 0),
        'score': round(max(0.0, 100.0 - percentage), 2) if status != 'skipped' else None,
        'message': message,
        'samples': samples or [],
        'details': details or {},
    }


def _skipped(rule: Dict[str, Any], message: str, details: Optional[Dict[str, Any]] = None):
    return _make_result(rule, 'skipped', 0, 0, message, details=details)


def _evaluate_comparison(df: pd.DataFrame, rule: Dict[str, Any], schema: Dict[str, Any],
                         params: Dict[str, Any]) -> Dict[str, Any]:
    left = _resolve_column(df, schema, params.get('left'))
    right = _resolve_column(df, schema, params.get('right'))
    if left is None or right is None:
        missing_columns = [
            name for name, resolved in ((params.get('left'), left), (params.get('right'), right))
            if resolved is None
        ]
        return _skipped(
            rule,
            f"Comparison columns are not present: {', '.join(missing_columns)}.",
            details={'missing_columns': missing_columns},
        )
    pair_mask = ~missing_mask(df[left]) & ~missing_mask(df[right])
    pairs = df.loc[pair_mask, [left, right]]
    if pairs.empty:
        return _skipped(rule, 'No rows contain values for both comparison columns.')
    if str(params.get('as') or 'number') == 'datetime':
        try:
            left_values = pd.to_datetime(pairs[left], errors='coerce', format='mixed')
            right_values = pd.to_datetime(pairs[right], errors='coerce', format='mixed')
        except (TypeError, ValueError):
            left_values = pd.to_datetime(pairs[left], errors='coerce')
            right_values = pd.to_datetime(pairs[right], errors='coerce')
    else:
        left_values = pd.to_numeric(pairs[left], errors='coerce')
        right_values = pd.to_numeric(pairs[right], errors='coerce')
    valid = left_values.notna() & right_values.notna()
    total = int(valid.sum())
    if total == 0:
        return _skipped(rule, 'No comparable values were found in both columns.')
    op = str(params.get('operator') or '>=')
    satisfied = OPERATORS[op](left_values[valid], right_values[valid])
    bad_index = left_values[valid].index[~satisfied]
    violations = int(len(bad_index))
    status = _status_for(violations, total, float(rule.get('max_violation_percentage') or 0))
    message = (
        f'All {total:,} comparable rows satisfy {left} {op} {right}.'
        if not violations
        else f'{violations:,} of {total:,} comparable rows violate {left} {op} {right}.'
    )
    return _make_result(
        rule, status, total, violations, message,
        samples=_row_samples(df, df.index.isin(bad_index), [left, right]),
        details={
            'left': left,
            'right': right,
            'operator': op,
            'unparseable_pairs': int(pair_mask.sum()) - total,
        },
    )


def _evaluate_rule(df: pd.DataFrame, rule: Dict[str, Any], schema: Dict[str, Any]) -> Dict[str, Any]:
    rule_type = rule['rule_type']
    threshold = float(rule.get('max_violation_percentage') or 0)
    params = rule.get('params') or {}

    if rule_type == 'comparison':
        return _evaluate_comparison(df, rule, schema, params)

    if rule_type == 'row_count_min':
        min_rows = int(params.get('min_rows', 1))
        violations = 0 if len(df) >= min_rows else 1
        status = 'fail' if violations else 'pass'
        message = (
            f'Dataset has {len(df):,} rows (minimum {min_rows:,}).'
            if not violations
            else f'Dataset has {len(df):,} rows but at least {min_rows:,} are required.'
        )
        return _make_result(rule, status, 1, violations, message,
                            details={'rows': len(df), 'min_rows': min_rows})

    if rule_type == 'required_columns':
        required = [str(c) for c in params.get('columns', [])]
        missing = [c for c in required if _resolve_column(df, schema, c) is None]
        status = _status_for(len(missing), len(required), threshold)
        message = (
            'All required railway columns are present.'
            if not missing
            else f'Missing required columns: {", ".join(missing)}'
        )
        return _make_result(rule, status, len(required), len(missing), message,
                            details={'missing_columns': missing, 'required_columns': required})

    if rule_type == 'duplicate_rows':
        total = int(len(df))
        duplicate_mask = df.duplicated(keep='first')
        violations = int(duplicate_mask.sum())
        status = _status_for(violations, total, threshold)
        message = (
            'No duplicate rows detected.'
            if not violations
            else f'{violations:,} of {total:,} rows duplicate an earlier row.'
        )
        return _make_result(rule, status, total, violations, message,
                            samples=_row_samples(df, duplicate_mask, [str(c) for c in df.columns]),
                            details={'rows': total})

    column = _resolve_column(df, schema, rule.get('column_name'))
    if column is None:
        return _skipped(
            rule,
            f"Column '{rule.get('column_name')}' is not present in this dataset.",
            details={'column': rule.get('column_name')},
        )

    series = df[column]
    missing = missing_mask(series)
    present = series[~missing]
    present_count = int(len(present))

    if rule_type == 'not_null':
        total = int(len(df))
        violations = int(missing.sum())
        status = _status_for(violations, total, threshold)
        message = (
            f'All {total:,} rows have a value for {column}.'
            if not violations
            else f'{violations:,} of {total:,} rows are empty for {column}.'
        )
        return _make_result(rule, status, total, violations, message,
                            samples=_row_samples(df, missing, [column]))

    if rule_type == 'unique':
        if present_count == 0:
            return _skipped(rule, f'Column {column} has no values to check.')
        duplicate_rows = present[present.duplicated(keep=False)]
        violations = present_count - int(present.nunique())
        status = _status_for(violations, present_count, threshold)
        counts = duplicate_rows.astype('string').value_counts().head(SAMPLE_LIMIT)
        message = (
            f'All {present_count:,} values in {column} are unique.'
            if not violations
            else f'{violations:,} duplicate values across {len(duplicate_rows):,} rows in {column}.'
        )
        return _make_result(
            rule, status, present_count, violations, message,
            samples=_row_samples(df, df.index.isin(duplicate_rows.index), [column]),
            details={
                'duplicate_values': [
                    {'value': _clip(index), 'count': int(count)} for index, count in counts.items()
                ]
            },
        )

    if rule_type == 'numeric':
        if present_count == 0:
            return _skipped(rule, f'Column {column} has no values to check.')
        numeric = pd.to_numeric(present, errors='coerce')
        invalid = numeric.isna()
        out_of_range = pd.Series(False, index=present.index)
        negative = pd.Series(False, index=present.index)
        if not _bool(params.get('allow_negative'), False):
            negative = numeric.notna() & (numeric < 0)
        if params.get('min') is not None:
            out_of_range = out_of_range | (numeric.notna() & (numeric < float(params['min'])))
        if params.get('max') is not None:
            out_of_range = out_of_range | (numeric.notna() & (numeric > float(params['max'])))
        bad = (invalid | out_of_range | negative).fillna(False)
        violations = int(bad.sum())
        status = _status_for(violations, present_count, threshold)
        parts = []
        if int(invalid.sum()):
            parts.append(f'{int(invalid.sum()):,} non-numeric')
        if int(out_of_range.sum()):
            parts.append(f'{int(out_of_range.sum()):,} out of range')
        if int(negative.sum()):
            parts.append(f'{int(negative.sum()):,} negative')
        message = (
            f'All {present_count:,} values in {column} are valid numbers.'
            if not violations
            else f'{violations:,} of {present_count:,} values in {column} are invalid: {", ".join(parts)}.'
        )
        return _make_result(
            rule, status, present_count, violations, message,
            samples=_row_samples(df, df.index.isin(present.index[bad]), [column]),
            details={
                'non_numeric': int(invalid.sum()),
                'out_of_range': int(out_of_range.sum()),
                'negative': int(negative.sum()),
            },
        )

    if rule_type == 'allowed_values':
        if present_count == 0:
            return _skipped(rule, f'Column {column} has no values to check.')
        allowed = [str(v) for v in params.get('values', [])]
        case_insensitive = _bool(params.get('case_insensitive'), True)
        text = present.astype('string').str.strip()
        if case_insensitive:
            text = text.str.lower()
            allowed_set = {value.lower() for value in allowed}
        else:
            allowed_set = set(allowed)
        bad = ~text.isin(allowed_set)
        bad = bad.fillna(False)
        violations = int(bad.sum())
        status = _status_for(violations, present_count, threshold)
        bad_values = text[bad].value_counts().head(SAMPLE_LIMIT)
        message = (
            f'All {present_count:,} values in {column} are allowed.'
            if not violations
            else f'{violations:,} of {present_count:,} values in {column} are not in the allowed set.'
        )
        return _make_result(
            rule, status, present_count, violations, message,
            samples=_row_samples(df, df.index.isin(present.index[bad]), [column]),
            details={
                'allowed_values': allowed,
                'unexpected_values': [
                    {'value': _clip(index), 'count': int(count)} for index, count in bad_values.items()
                ],
            },
        )

    if rule_type == 'regex':
        if present_count == 0:
            return _skipped(rule, f'Column {column} has no values to check.')
        text = present.astype('string')
        pattern = params.get('pattern', '')
        mode = str(params.get('match_mode') or 'full')
        if mode == 'search':
            matched = text.str.contains(pattern, regex=True, na=False)
        else:
            matched = text.str.fullmatch(pattern, na=False)
        bad = ~matched
        violations = int(bad.sum())
        status = _status_for(violations, present_count, threshold)
        message = (
            f'All {present_count:,} values in {column} match the pattern.'
            if not violations
            else f'{violations:,} of {present_count:,} values in {column} do not match the pattern.'
        )
        return _make_result(
            rule, status, present_count, violations, message,
            samples=_row_samples(df, df.index.isin(present.index[bad]), [column]),
            details={'pattern': pattern, 'match_mode': mode},
        )

    if rule_type == 'date':
        if present_count == 0:
            return _skipped(rule, f'Column {column} has no values to check.')
        try:
            parsed = pd.to_datetime(present, errors='coerce', format='mixed')
        except (TypeError, ValueError):
            parsed = pd.to_datetime(present, errors='coerce')
        invalid = parsed.isna()
        out_of_range = pd.Series(False, index=present.index)
        if params.get('min_date'):
            minimum = pd.to_datetime(params['min_date'])
            out_of_range = out_of_range | (parsed.notna() & (parsed < minimum))
        if params.get('max_date'):
            maximum = pd.to_datetime(params['max_date'])
            out_of_range = out_of_range | (parsed.notna() & (parsed > maximum))
        bad = (invalid | out_of_range).fillna(False)
        violations = int(bad.sum())
        status = _status_for(violations, present_count, threshold)
        message = (
            f'All {present_count:,} values in {column} are valid dates.'
            if not violations
            else f'{violations:,} of {present_count:,} values in {column} are invalid dates.'
        )
        return _make_result(
            rule, status, present_count, violations, message,
            samples=_row_samples(df, df.index.isin(present.index[bad]), [column]),
            details={'invalid_dates': int(invalid.sum()), 'out_of_range': int(out_of_range.sum())},
        )

    return _skipped(rule, f'Unsupported rule type: {rule_type}')


def _summarise(results: List[Dict[str, Any]], dataset_id: str, source: str,
               rows: int, columns: int) -> Dict[str, Any]:
    weights = SEVERITY_WEIGHTS
    dimensions: Dict[str, Dict[str, Any]] = {
        dimension: {'rules': 0, 'passed': 0, 'failed': 0, 'skipped': 0,
                    'score': None, 'weight': 0.0}
        for dimension in DIMENSIONS
    }
    severity_counts = {
        severity: {'passed': 0, 'failed': 0, 'skipped': 0}
        for severity in SEVERITIES
    }
    score_numerator = 0.0
    score_denominator = 0.0
    passed = failed = skipped = 0

    for result in results:
        dimension = dimensions.setdefault(result['dimension'], {
            'rules': 0, 'passed': 0, 'failed': 0, 'skipped': 0, 'score': None, 'weight': 0.0,
        })
        dimension['rules'] += 1
        dimension[{'pass': 'passed', 'fail': 'failed', 'skipped': 'skipped'}[result['status']]] += 1  # status label, not a credential  # nosec B105
        severity_counts[result['severity']][
            {'pass': 'passed', 'fail': 'failed', 'skipped': 'skipped'}[result['status']]  # status label, not a credential  # nosec B105
        ] += 1

        if result['status'] == 'pass':
            passed += 1
        elif result['status'] == 'fail':
            failed += 1
        else:
            skipped += 1
            continue

        weight = weights.get(result['severity'], 1.0)
        score_numerator += float(result['score'] or 0) * weight
        score_denominator += weight

    overall = round(score_numerator / score_denominator, 2) if score_denominator else None

    # Per-dimension weighted scores.
    for dimension_name, bucket in dimensions.items():
        relevant = [
            r for r in results
            if r['dimension'] == dimension_name and r['status'] != 'skipped'
        ]
        if relevant:
            numerator = sum(float(r['score'] or 0) * weights.get(r['severity'], 1.0) for r in relevant)
            denominator = sum(weights.get(r['severity'], 1.0) for r in relevant)
            bucket['score'] = round(numerator / denominator, 2) if denominator else None
            bucket['weight'] = round(denominator, 2)

    failed_rules = sorted(
        [r for r in results if r['status'] == 'fail'],
        key=lambda r: (weights.get(r['severity'], 1.0), r['violation_percentage']),
        reverse=True,
    )
    top_failures = [
        {
            'rule_id': r['rule_id'],
            'name': r['name'],
            'dimension': r['dimension'],
            'severity': r['severity'],
            'violation_percentage': r['violation_percentage'],
        }
        for r in failed_rules[:5]
    ]

    return {
        'dataset_id': dataset_id,
        'source': source,
        'rows': rows,
        'columns': columns,
        'rules_total': len(results),
        'rules_passed': passed,
        'rules_failed': failed,
        'rules_skipped': skipped,
        'overall_score': overall,
        'dimensions': dimensions,
        'severity_counts': severity_counts,
        'top_failures': top_failures,
        'evaluated_at': _now(),
    }


def _resolve_source_path(dataset: Dict[str, Any], source: str) -> Path:
    if source not in ('original', 'cleaned'):
        raise RuleError("Invalid source. Use 'original' or 'cleaned'.")
    raw = dataset.get('cleaned_path') if source == 'cleaned' else dataset.get('raw_path')
    if source == 'cleaned' and not raw:
        raise RuleError('No cleaned data is available for this dataset yet.', 404)
    path = Path(raw) if raw else None
    if not path or not path.exists():
        raise RuleError(f'The {source} file for this dataset is missing on disk.', 404)
    return path


def _enabled_signature(rules: List[Dict[str, Any]]) -> str:
    payload = '|'.join(
        f"{rule['id']}:{rule.get('updated_at', '')}:{json.dumps(rule.get('params'), sort_keys=True)}"
        for rule in rules
    )
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def evaluate_dataset(dataset_id: str, source: str = 'original') -> Dict[str, Any]:
    """Evaluate every enabled rule against the real dataset and persist the run."""
    dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
    path = _resolve_source_path(dataset, source)
    try:
        df, _, _ = read_csv_robust(path)
    except DatasetError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RuleError(f'Could not read the dataset for rule evaluation: {exc}', 400) from exc

    schema = detect_schema([str(c) for c in df.columns])
    rules = list_rules(enabled_only=True)
    results = [_evaluate_rule(df, rule, schema) for rule in rules]
    summary = _summarise(results, dataset_id, source, int(len(df)), int(len(df.columns)))

    evaluation = {
        **summary,
        'cached': False,
        'results': results,
    }

    database.execute(
        """
        INSERT INTO rule_evaluations
            (id, dataset_id, source, source_mtime, rules_signature, rows,
             rules_total, rules_passed, rules_failed, rules_skipped,
             overall_score, summary_json, results_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            uuid.uuid4().hex, dataset_id, source, float(path.stat().st_mtime),
            _enabled_signature(rules), int(len(df)), summary['rules_total'],
            summary['rules_passed'], summary['rules_failed'], summary['rules_skipped'],
            summary['overall_score'], json.dumps(summary), json.dumps(results),
            summary['evaluated_at'],
        ),
    )
    return evaluation


def get_evaluation(dataset_id: str, source: str = 'original', refresh: bool = False) -> Dict[str, Any]:
    """Return the cached evaluation when the file and rules are unchanged."""
    dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
    path = _resolve_source_path(dataset, source)
    mtime = float(path.stat().st_mtime)
    rules = list_rules(enabled_only=True)
    signature = _enabled_signature(rules)

    if not refresh:
        row = database.query_one(
            """
            SELECT * FROM rule_evaluations
            WHERE dataset_id = ? AND source = ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (dataset_id, source),
        )
        if row and abs(float(row.get('source_mtime') or 0) - mtime) < 1e-6 \
                and (row.get('rules_signature') or '') == signature:
            summary = database.json_load(row.get('summary_json'), {})
            results = database.json_load(row.get('results_json'), [])
            if summary:
                summary['cached'] = True
                summary['results'] = results
                summary['evaluated_at'] = row.get('created_at') or summary.get('evaluated_at')
                return summary

    return evaluate_dataset(dataset_id, source)


def list_evaluations(dataset_id: str, limit: int = 20) -> List[Dict[str, Any]]:
    dataset_service.get_dataset(dataset_id, include_quality=False)
    limit = max(1, min(int(limit), 50))
    rows = database.query_all(
        """
        SELECT id, dataset_id, source, rows, rules_total, rules_passed, rules_failed,
               rules_skipped, overall_score, summary_json, created_at
        FROM rule_evaluations
        WHERE dataset_id = ?
        ORDER BY created_at DESC LIMIT ?
        """,
        (dataset_id, limit),
    )
    history = []
    for row in rows:
        summary = database.json_load(row.get('summary_json'), {})
        history.append({
            'id': row['id'],
            'dataset_id': row['dataset_id'],
            'source': row['source'],
            'rows': row['rows'],
            'rules_total': row['rules_total'],
            'rules_passed': row['rules_passed'],
            'rules_failed': row['rules_failed'],
            'rules_skipped': row['rules_skipped'],
            'overall_score': row['overall_score'],
            'dimensions': summary.get('dimensions', {}),
            'severity_counts': summary.get('severity_counts', {}),
            'top_failures': summary.get('top_failures', []),
            'created_at': row['created_at'],
        })
    return history
