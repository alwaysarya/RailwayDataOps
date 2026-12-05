"""Genuine data cleaning engine.

The engine performs actual cleaning operations and never silently discards
rows. Invalid records are always written to a quarantine file, and whether they
remain in the cleaned output is controlled by an explicit policy.
"""
import math
import uuid
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import pandas as pd

from backend.core import database
from backend.core.config import BaseConfig
from backend.core.settings import load_config_file
from backend.services.dataset_service import (
    DatasetError,
    get_dataset,
    read_csv_robust,
    set_cleaned_path,
    set_status,
)
from backend.services.quality_service import (
    VALID_STATUSES,
    analyze_dataframe,
    detect_schema,
)

NULL_MARKERS = {'', 'nan', 'none', 'null', 'na', 'n/a', '?', 'unknown'}

_BUILTIN_CONFIG = {
    'remove_duplicates': True,
    'normalize_whitespace': True,
    'drop_empty_rows': True,
    'text_missing': 'Unknown',
    'numeric_missing': 'leave',      # leave | zero | median | mean | <literal>
    'date_missing': 'leave',          # leave | <literal>
    'invalid_policy': 'mark',         # mark | remove | keep
    'status_normalize': True,
}
DEFAULT_CONFIG = {**_BUILTIN_CONFIG,
                  **(load_config_file('processing.yaml').get('cleaning_defaults') or {})}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(value, str) and value.strip().lower() in NULL_MARKERS


def _norm_space(value: Any) -> str:
    if value is None:
        return ''
    return ' '.join(str(value).split())


def _parse_date(value: Any) -> bool:
    if _is_missing(value):
        return True
    return not pd.isna(pd.to_datetime(value, errors='coerce'))


def _is_number(value: Any) -> bool:
    if _is_missing(value):
        return True
    try:
        float(str(value).strip())
        return True
    except (ValueError, TypeError):
        return False


def _normalise_status(value: str) -> Optional[str]:
    v = value.strip().lower().replace('_', ' ')
    if v in VALID_STATUSES:
        # Canonical display form.
        mapping = {
            'on time': 'On Time', 'on_time': 'On Time', 'ontime': 'On Time',
            'delayed': 'Delayed', 'cancelled': 'Cancelled', 'canceled': 'Cancelled',
            'early': 'Early', 'departed': 'Departed', 'arrived': 'Arrived',
            'running': 'Running',
        }
        return mapping.get(v, value.strip())
    return None


def clean_dataframe(
    df: pd.DataFrame,
    schema: Optional[Dict[str, Any]] = None,
    config: Optional[Dict[str, Any]] = None,
    dataset_id: Optional[str] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Clean a DataFrame and return (cleaned, quarantine, summary)."""
    cfg = {**DEFAULT_CONFIG, **(config or {})}
    schema = schema or detect_schema([str(c) for c in df.columns])
    columns = [str(c) for c in df.columns]

    work = df.copy()
    work.columns = columns
    original_records = int(len(work))
    operations = []

    # Track missing cells prior to handling.
    missing_before = int(work.map(_is_missing).sum().sum())
    missing_per_column = {c: int(work[c].apply(_is_missing).sum()) for c in columns}

    # 1. Whitespace normalisation.
    if cfg['normalize_whitespace']:
        for col in columns:
            work[col] = work[col].apply(_norm_space)
        operations.append('Normalised whitespace')

    # 2. Drop fully-empty rows.
    empty_rows_removed = 0
    if cfg['drop_empty_rows']:
        empty_mask = work.apply(lambda r: all(_is_missing(v) for v in r), axis=1)
        empty_rows_removed = int(empty_mask.sum())
        work = work[~empty_mask].copy()
        operations.append('Removed fully-empty rows')

    # 3. Duplicate removal.
    duplicates_removed = 0
    if cfg['remove_duplicates']:
        before = len(work)
        work = work.drop_duplicates(keep='first').reset_index(drop=True)
        duplicates_removed = int(before - len(work))
        operations.append('Removed duplicate records')

    numeric_cols = set(schema.get('numeric_columns', []))
    date_cols = set(schema.get('date_columns', []))
    status_col = schema.get('status_column')

    invalid_row_mask = pd.Series([False] * len(work), index=work.index) if len(work) else pd.Series(dtype=bool)
    invalid_dates = 0
    invalid_numeric = 0
    invalid_categorical = 0
    missing_handled = 0

    # Pre-compute numeric fill values for median/mean strategies.
    numeric_fill_values: Dict[str, Any] = {}
    for col in numeric_cols:
        if col not in work.columns:
            continue
        strategy = cfg['numeric_missing']
        if strategy in ('median', 'mean'):
            nums = pd.to_numeric(work[col], errors='coerce')
            if strategy == 'median' and not nums.dropna().empty:
                numeric_fill_values[col] = nums.median()
            elif strategy == 'mean' and not nums.dropna().empty:
                numeric_fill_values[col] = round(float(nums.mean()), 2)

    for col in columns:
        is_numeric = col in numeric_cols
        is_date = col in date_cols
        is_status = (col == status_col) and cfg['status_normalize']

        for idx in work.index:
            value = work.at[idx, col]

            if _is_missing(value):
                # Missing-value handling per column type.
                if is_date:
                    fill = '' if cfg['date_missing'] == 'leave' else str(cfg['date_missing'])
                    work.at[idx, col] = fill
                elif is_numeric:
                    strategy = cfg['numeric_missing']
                    if strategy == 'leave':
                        work.at[idx, col] = ''
                    elif strategy == 'zero':
                        work.at[idx, col] = '0'
                    elif strategy in ('median', 'mean'):
                        work.at[idx, col] = str(numeric_fill_values.get(col, ''))
                    else:
                        work.at[idx, col] = str(strategy)
                else:
                    work.at[idx, col] = '' if cfg['text_missing'] == 'leave' else str(cfg['text_missing'])
                missing_handled += 1
                continue

            if is_date and not _parse_date(value):
                invalid_dates += 1
                invalid_row_mask.at[idx] = True
                if cfg['invalid_policy'] == 'mark':
                    work.at[idx, col] = 'Invalid Date'
            elif is_numeric and not _is_number(value):
                invalid_numeric += 1
                invalid_row_mask.at[idx] = True
                if cfg['invalid_policy'] == 'mark':
                    work.at[idx, col] = 'Invalid'
            elif is_status:
                normalised = _normalise_status(str(value))
                if normalised is None:
                    invalid_categorical += 1
                    invalid_row_mask.at[idx] = True
                    if cfg['invalid_policy'] == 'mark':
                        work.at[idx, col] = 'Unknown'
                else:
                    work.at[idx, col] = normalised

    if missing_handled:
        operations.append('Handled missing values')
    if invalid_dates:
        operations.append('Validated date fields')
    if invalid_numeric:
        operations.append('Validated numeric fields')
    if invalid_categorical:
        operations.append('Validated categorical fields')

    # Quarantine: every row that had an invalid value (copy before removal).
    quarantine = work[invalid_row_mask].copy() if len(work) else work.head(0).copy()
    quarantined_records = int(len(quarantine))

    if cfg['invalid_policy'] == 'remove' and quarantined_records:
        work = work[~invalid_row_mask].reset_index(drop=True)
        operations.append('Removed invalid records (quarantined)')

    cleaned = work.reset_index(drop=True)

    summary = {
        'original_records': original_records,
        'cleaned_records': int(len(cleaned)),
        'duplicates_removed': duplicates_removed,
        'empty_rows_removed': empty_rows_removed,
        'missing_cells_before': missing_before,
        'missing_values_handled': missing_handled,
        'missing_per_column_before': missing_per_column,
        'invalid_dates': invalid_dates,
        'invalid_numeric': invalid_numeric,
        'invalid_categorical': invalid_categorical,
        'quarantined_records': quarantined_records,
        'operations_applied': operations,
        'config': cfg,
    }

    # Post-cleaning quality snapshot.
    try:
        summary['quality_after'] = analyze_dataframe(cleaned, schema)
    except Exception:  # noqa: BLE001 - quality snapshot is best-effort
        summary['quality_after'] = {}

    return cleaned, quarantine, summary


def run_local_cleaning(dataset_id: str, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Run the cleaning engine for a stored dataset in local mode."""
    dataset = get_dataset(dataset_id, include_quality=True)
    raw_path = Path(dataset['raw_path'])
    df, _, _ = read_csv_robust(raw_path)
    schema = dataset.get('schema') or detect_schema([str(c) for c in df.columns])

    cleaned, quarantine, summary = clean_dataframe(df, schema, config, dataset_id)

    BaseConfig.ensure_dirs()
    cleaned_path = Path(BaseConfig.PROCESSED_DIR) / f'{dataset_id}_cleaned.csv'
    cleaned.to_csv(cleaned_path, index=False)

    quarantine_path = None
    if len(quarantine):
        qpath = Path(BaseConfig.QUARANTINE_DIR) / f'{dataset_id}_quarantine.csv'
        quarantine.to_csv(qpath, index=False)
        quarantine_path = str(qpath)

    set_cleaned_path(dataset_id, str(cleaned_path), status='completed')
    summary['cleaned_path'] = str(cleaned_path)
    summary['quarantine_path'] = quarantine_path
    summary['mode'] = 'local'
    return summary
