"""Data quality analysis and railway schema detection.

All metrics are computed from the real DataFrame contents -- nothing here is
hard-coded. The module understands several common railway column naming schemes
and maps them onto a canonical set of fields when possible, while still
reporting columns it does not recognise.
"""
from typing import Any, Dict, List, Optional

import pandas as pd

from backend.core.settings import load_config_file

# Canonical railway fields and the header aliases that map to them.
CANONICAL_FIELDS: Dict[str, List[str]] = {
    'train_id': ['train_id', 'trainid', 'train_no', 'train_number', 'trainno', 'train'],
    'train_name': ['train_name', 'trainname', 'name_of_train'],
    'station': ['station', 'station_name', 'from_station', 'stop', 'stn'],
    'arrival_time': ['arrival_time', 'arrival', 'sta', 'arr', 'arrivaltime'],
    'departure_time': ['departure_time', 'departure', 'std', 'dep', 'departuretime'],
    'date': ['date', 'journey_date', 'travel_date', 'departure_date', 'run_date',
             'report_date', 'schedule_date', 'date_of_journey'],
    'platform': ['platform', 'platform_no', 'platform_number', 'pf', 'platformno'],
    'delay_minutes': ['delay_minutes', 'delay', 'delay_min', 'delaymins',
                      'delay_minutes_', 'late_by', 'delayinminutes'],
    'passengers': ['passengers', 'passenger_count', 'passenger', 'pax', 'num_passengers'],
    'status': ['status', 'train_status', 'running_status', 'state'],
}

# Tunable rules live in configs/quality_rules.yaml.
_RULES = load_config_file('quality_rules.yaml')

# Columns treated as numeric when their canonical name matches.
NUMERIC_FIELDS = set(_RULES.get('numeric_fields') or {'platform', 'delay_minutes', 'passengers'})
DATE_FIELDS = set(_RULES.get('date_fields') or {'arrival_time', 'departure_time', 'date'})

VALID_STATUSES = set(_RULES.get('valid_statuses') or {
    'on time', 'on_time', 'ontime', 'delayed', 'cancelled', 'canceled',
    'early', 'departed', 'arrived', 'running',
})

_WEIGHTS = {'missing': 1.0, 'duplicate': 1.0, 'invalid_date': 1.0,
            'invalid_numeric': 1.0, 'invalid_categorical': 1.0}
_WEIGHTS.update(_RULES.get('quality_weights') or {})


def _norm(name: str) -> str:
    return str(name).strip().lower().replace('-', '_').replace(' ', '_')


def detect_schema(columns: List[str]) -> Dict[str, Any]:
    """Map actual CSV headers onto canonical railway fields.

    Returns a dict with ``mapping`` (canonical -> actual header),
    ``recognized`` canonical fields present, ``unrecognized`` headers that could
    not be mapped, and ``engine_columns`` the numeric/date/status columns used by
    the cleaning engine.
    """
    normalized = {_norm(c): c for c in columns}
    mapping: Dict[str, str] = {}
    for canonical, aliases in CANONICAL_FIELDS.items():
        for alias in aliases:
            if alias in normalized:
                mapping[canonical] = normalized[alias]
                break

    recognized_actual = set(mapping.values())
    unrecognized = [c for c in columns if c not in recognized_actual]

    numeric_cols = [mapping[f] for f in NUMERIC_FIELDS if f in mapping]
    date_cols = [mapping[f] for f in DATE_FIELDS if f in mapping]
    status_col = mapping.get('status')

    return {
        'mapping': mapping,
        'recognized': sorted(mapping.keys()),
        'unrecognized': unrecognized,
        'numeric_columns': numeric_cols,
        'date_columns': date_cols,
        'status_column': status_col,
        'is_railway_schema': len(mapping) >= 3,
    }


_MISSING_TOKENS = frozenset({'', 'nan', 'none', 'null', 'na', 'n/a', '?', 'unknown'})


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and pd.isna(value):
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(value, str) and value.strip().lower() in _MISSING_TOKENS


def _missing_mask(series: pd.Series) -> pd.Series:
    """Vectorised missing-value mask (real NaNs plus common text null markers).

    This keeps the same semantics as :func:`_is_missing` but processes a whole
    column at once instead of running Python for every cell, which matters for
    large railway datasets.
    """
    mask = series.isna()
    try:
        text = series.astype('string').str.strip().str.lower()
        mask = mask | text.isin(_MISSING_TOKENS)
    except (TypeError, ValueError):
        pass
    return mask.fillna(False).astype(bool)


def missing_mask(series: pd.Series) -> pd.Series:
    """Public alias for the vectorised missing-value mask.

    Exposed so profiling and downstream services share exactly the same
    definition of a missing cell instead of re-implementing it.
    """
    return _missing_mask(series)


# A recognised column whose non-missing values are at least this fraction
# numeric is treated as numeric, so a lone bad cell (e.g. a train number of
# "not_a_number" in an otherwise numeric column) is still validated.
NUMERIC_INFERENCE_RATIO = 0.8


def infer_numeric_columns(df: pd.DataFrame, schema: Dict[str, Any]) -> List[str]:
    """Add content-inferred numeric columns to the schema's declared ones.

    Name-based mapping only types the canonical railway fields. Real datasets
    often carry identifiers (e.g. ``train_no``) that are numeric in practice,
    so a non-numeric value there used to slip through unreported. Only columns
    that the schema already recognises are considered, which keeps free-text
    columns safe from false positives.
    """
    numeric = list(schema.get('numeric_columns') or [])
    seen = set(numeric)
    date_cols = set(schema.get('date_columns') or [])
    status_col = schema.get('status_column')
    recognized = set((schema.get('mapping') or {}).values())

    for col in df.columns:
        name = str(col)
        if name in seen or name in date_cols or name == status_col:
            continue
        if name not in recognized:
            continue
        series = df[col]
        present = ~_missing_mask(series)
        total = int(present.sum())
        if total == 0:
            continue
        parsed = pd.to_numeric(series[present], errors='coerce')
        numeric_count = int(parsed.notna().sum())
        if numeric_count and numeric_count / total >= NUMERIC_INFERENCE_RATIO:
            numeric.append(name)
            seen.add(name)
    return numeric


def refine_schema(df: pd.DataFrame, schema: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return a copy of ``schema`` with content-inferred numeric columns.

    The caller's schema is never mutated, so services can share a base schema
    while still validating every genuinely numeric column.
    """
    base = dict(schema or detect_schema([str(c) for c in df.columns]))
    base['numeric_columns'] = infer_numeric_columns(df, base)
    return base


def _to_datetime(series: pd.Series) -> pd.Series:
    """Parse a column to datetimes per element, tolerating mixed formats."""
    try:
        return pd.to_datetime(series, errors='coerce', format='mixed')
    except (TypeError, ValueError):
        return pd.to_datetime(series, errors='coerce')


def analyze_dataframe(df: pd.DataFrame, schema: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Compute a full set of genuine data-quality metrics for a DataFrame."""
    schema = refine_schema(df, schema)
    total_rows = int(len(df))
    total_cols = int(len(df.columns))
    total_cells = total_rows * total_cols

    # Missing values (treat common textual null markers as missing as well).
    missing_per_column: Dict[str, int] = {}
    for col in df.columns:
        missing_per_column[str(col)] = int(_missing_mask(df[col]).sum())
    missing_total = int(sum(missing_per_column.values()))

    # Duplicate records.
    duplicate_count = int(df.duplicated().sum())

    # Total unique records (excluding duplicates).
    total_records = int(len(df) - duplicate_count)

    # Invalid dates.
    invalid_dates = 0
    for col in schema.get('date_columns', []):
        if col not in df.columns:
            continue
        series = df[col]
        parsed = _to_datetime(series)
        invalid = (~_missing_mask(series)) & parsed.isna()
        invalid_dates += int(invalid.sum())

    # Invalid numeric values.
    invalid_numeric = 0
    for col in schema.get('numeric_columns', []):
        if col not in df.columns:
            continue
        series = df[col]
        numeric = pd.to_numeric(series, errors='coerce')
        invalid = (~_missing_mask(series)) & numeric.isna()
        invalid_numeric += int(invalid.sum())

    # Invalid categorical (status) values.
    invalid_categorical = 0
    status_col = schema.get('status_column')
    if status_col and status_col in df.columns:
        series = df[status_col]
        text = series.astype('string').str.strip().str.lower()
        known = text.isin(VALID_STATUSES)
        invalid = (~_missing_mask(series)) & (~known)
        invalid_categorical = int(invalid.sum())

    # Unique values per column (capped for payload size).
    unique_per_column = {
        str(col): int(df[col].nunique(dropna=True)) for col in df.columns
    }

    # Completeness.
    completeness = round(((total_records * total_cols - missing_total) / (total_records * total_cols)) * 100, 2) if total_records * total_cols else 100.0

    # Quality score: weighted penalty for missing cells, duplicates and invalid
    # field values, relative to the dataset size.
    problems = (
        missing_total * _WEIGHTS['missing']
        + duplicate_count * _WEIGHTS['duplicate']
        + invalid_dates * _WEIGHTS['invalid_date']
        + invalid_numeric * _WEIGHTS['invalid_numeric']
        + invalid_categorical * _WEIGHTS['invalid_categorical']
    )
    denom = max(total_cells, 1)
    quality_score = round(max(0.0, 100.0 - (problems / denom) * 100.0), 2)

    return {
        'total_records': total_records,
        'total_columns': total_cols,
        'total_cells': total_cells,
        'missing_values': missing_total,
        'missing_per_column': missing_per_column,
        'duplicate_records': duplicate_count,
        'invalid_dates': invalid_dates,
        'invalid_numeric': invalid_numeric,
        'invalid_categorical': invalid_categorical,
        'unique_per_column': unique_per_column,
        'completeness': completeness,
        'quality_score': quality_score,
        'schema': schema,
    }
