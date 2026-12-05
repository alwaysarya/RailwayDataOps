"""Intelligent column-level data profiling.

Everything in this module is derived from the actual file contents: type
detection, missing/duplicate analysis, unique statistics, numeric summaries,
IQR outliers and value distributions. Profiles are persisted in
``dataset_profiles`` and invalidated whenever the source file changes (mtime),
so repeated UI visits are fast without ever serving stale metrics.
"""
from __future__ import annotations

import json
import math
import uuid
from collections import Counter
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.core import database
from backend.services import dataset_service
from backend.services.dataset_service import DatasetError, read_csv_robust
from backend.services.quality_service import detect_schema, missing_mask

# Profiling is intentionally bounded so a very large upload cannot exhaust the
# request worker. When the cap is hit we sample deterministically and say so.
MAX_PROFILE_ROWS = 250_000
TOP_VALUES = 10
HISTOGRAM_BINS = 10
OUTLIER_SAMPLES = 8

DATE_SEMANTICS = {'arrival_time', 'departure_time'}
NUMERIC_SEMANTICS = {'platform', 'delay_minutes', 'passengers'}
BOOLEAN_TOKENS = {'true', 'false', 'yes', 'no', 't', 'f', 'y', 'n'}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _num(value: Any, digits: int = 6) -> Optional[float]:
    """Convert numpy/pandas scalars to a JSON-safe rounded float."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(result) or math.isinf(result):
        return None
    return round(result, digits)


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    return str(value)


def _text(value: Any, limit: int = 120) -> str:
    text = '' if value is None else str(value)
    return text if len(text) <= limit else text[:limit - 1] + '…'


def _present(series: pd.Series) -> pd.Series:
    """Rows that are not missing under RailGuard's shared null semantics."""
    return series[~missing_mask(series)]


def _parse_dates(series: pd.Series) -> pd.Series:
    try:
        return pd.to_datetime(series, errors='coerce', format='mixed')
    except (TypeError, ValueError):
        return pd.to_datetime(series, errors='coerce')


def _semantic_map(columns: List[str]) -> Dict[str, str]:
    schema = detect_schema(columns)
    return {actual: canonical for canonical, actual in schema.get('mapping', {}).items()}


def detect_column_type(series: pd.Series, semantic: Optional[str] = None) -> str:
    """Infer a column type from real values with railway-aware hints."""
    present = _present(series)
    if present.empty:
        return 'empty'

    if semantic in ('status', 'station', 'train_name'):
        return 'categorical'

    text = present.astype('string').str.strip().str.lower()
    unique = int(present.nunique())
    if unique == 2:
        tokens = set(text.dropna().tolist())
        if tokens and tokens <= BOOLEAN_TOKENS:
            return 'boolean'

    numeric = pd.to_numeric(present, errors='coerce')
    numeric_ratio = float(numeric.notna().mean())
    if numeric_ratio >= 0.95:
        valid = numeric.dropna()
        if len(valid) and bool((valid % 1 == 0).all()):
            return 'integer'
        return 'float'
    if semantic in NUMERIC_SEMANTICS and numeric_ratio >= 0.5:
        valid = numeric.dropna()
        if len(valid) and bool((valid % 1 == 0).all()):
            return 'integer'
        return 'float'

    dates = _parse_dates(present)
    date_ratio = float(dates.notna().mean())
    if semantic in DATE_SEMANTICS and date_ratio >= 0.5:
        return 'datetime'
    if date_ratio >= 0.85:
        return 'datetime'

    # Low-cardinality repeating text is categorical; mostly-unique text is free
    # text. Both cardinality and ratio matter, otherwise tiny files would mark
    # every unique sentence as a category.
    unique_ratio = unique / len(present) if len(present) else 0.0
    if unique <= 1 or (unique <= 20 and unique_ratio <= 0.75) or (unique <= 50 and unique_ratio <= 0.2):
        return 'categorical'
    return 'text'


def _value_counts(series: pd.Series, total: int) -> List[Dict[str, Any]]:
    if series.empty:
        return []
    counts = series.astype('string').value_counts().head(TOP_VALUES)
    return [
        {
            'value': _text(index),
            'count': int(count),
            'percentage': round(count / total * 100, 2) if total else 0.0,
        }
        for index, count in counts.items()
    ]


def _numeric_stats(present: pd.Series) -> Tuple[Dict[str, Any], pd.Series]:
    numeric = pd.to_numeric(present, errors='coerce')
    valid = numeric.dropna()
    stats: Dict[str, Any] = {
        'count': int(valid.size),
        'invalid': int(numeric.isna().sum()),
        'zeros': int((valid == 0).sum()),
        'negative': int((valid < 0).sum()),
        'min': None,
        'max': None,
        'mean': None,
        'median': None,
        'std': None,
        'q1': None,
        'q3': None,
        'iqr': None,
        'skewness': None,
        'kurtosis': None,
    }
    if valid.empty:
        return stats, valid

    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    stats.update({
        'min': _num(valid.min()),
        'max': _num(valid.max()),
        'mean': _num(valid.mean()),
        'median': _num(valid.median()),
        'std': _num(valid.std()) if len(valid) > 1 else 0.0,
        'q1': _num(q1),
        'q3': _num(q3),
        'iqr': _num(q3 - q1),
        'skewness': _num(valid.skew()) if len(valid) > 2 else None,
        'kurtosis': _num(valid.kurtosis()) if len(valid) > 3 else None,
    })
    return stats, valid


def _outliers(valid: pd.Series, stats: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """IQR outlier detection (1.5 x IQR fences)."""
    if valid.size < 4 or stats.get('q1') is None or stats.get('q3') is None:
        return None
    q1 = float(stats['q1'])
    q3 = float(stats['q3'])
    iqr = q3 - q1
    if iqr <= 0:
        return {
            'method': 'iqr',
            'count': 0,
            'percentage': 0.0,
            'lower_bound': _num(q1),
            'upper_bound': _num(q3),
            'samples': [],
        }
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    mask = (valid < lower) | (valid > upper)
    values = valid[mask]
    return {
        'method': 'iqr',
        'count': int(values.size),
        'percentage': round(values.size / valid.size * 100, 2) if valid.size else 0.0,
        'lower_bound': _num(lower),
        'upper_bound': _num(upper),
        'samples': [_num(v) for v in sorted(set(values.tolist()))[:OUTLIER_SAMPLES]],
    }


def _distribution(present: pd.Series, column_type: str, valid: pd.Series) -> Dict[str, Any]:
    total = int(len(present))
    if total == 0:
        return {'type': 'empty', 'bins': []}

    if column_type in ('integer', 'float') and not valid.empty:
        values = valid.astype(float)
        bins = min(HISTOGRAM_BINS, max(4, int(math.sqrt(len(values)))))
        counts, edges = np.histogram(values, bins=bins)
        result = []
        for i, count in enumerate(counts):
            label = f'{_num(edges[i], 2)} – {_num(edges[i + 1], 2)}'
            result.append({
                'label': label,
                'count': int(count),
                'percentage': round(int(count) / total * 100, 2),
            })
        return {'type': 'histogram', 'bins': result}

    if column_type == 'datetime':
        dates = _parse_dates(present).dropna()
        if not dates.empty:
            months = dates.dt.to_period('M').astype(str).value_counts().sort_index().tail(12)
            return {
                'type': 'categories',
                'bins': [
                    {
                        'label': str(month),
                        'count': int(count),
                        'percentage': round(int(count) / total * 100, 2),
                    }
                    for month, count in months.items()
                ],
            }

    counts = present.astype('string').value_counts().head(TOP_VALUES)
    return {
        'type': 'categories',
        'bins': [
            {
                'label': _text(index, 48),
                'count': int(count),
                'percentage': round(int(count) / total * 100, 2),
            }
            for index, count in counts.items()
        ],
    }


def profile_column(series: pd.Series, name: str, position: int,
                   semantic: Optional[str] = None) -> Dict[str, Any]:
    """Profile a single column using only its real values."""
    mask = missing_mask(series)
    total = int(len(series))
    missing = int(mask.sum())
    present = series[~mask]
    present_count = int(len(present))
    unique = int(present.nunique()) if present_count else 0
    column_type = detect_column_type(series, semantic)

    stats: Dict[str, Any] = {}
    valid_numeric = pd.Series(dtype=float)
    outliers: Optional[Dict[str, Any]] = None

    if column_type in ('integer', 'float'):
        stats, valid_numeric = _numeric_stats(present)
        outliers = _outliers(valid_numeric, stats)
    elif column_type == 'datetime':
        parsed = _parse_dates(present)
        valid_dates = parsed.dropna()
        stats = {
            'count': int(valid_dates.size),
            'invalid': int(parsed.isna().sum()),
            'min': _iso(valid_dates.min()) if not valid_dates.empty else None,
            'max': _iso(valid_dates.max()) if not valid_dates.empty else None,
            'span_days': _num((valid_dates.max() - valid_dates.min()).total_seconds() / 86400, 2)
            if not valid_dates.empty else None,
            'earliest': _iso(valid_dates.min()) if not valid_dates.empty else None,
            'latest': _iso(valid_dates.max()) if not valid_dates.empty else None,
        }
    elif column_type in ('text', 'categorical', 'boolean'):
        lengths = present.astype('string').str.len().dropna()
        stats = {
            'count': present_count,
            'min_length': int(lengths.min()) if not lengths.empty else None,
            'max_length': int(lengths.max()) if not lengths.empty else None,
            'avg_length': _num(lengths.mean(), 2) if not lengths.empty else None,
            'most_common': _text(present.astype('string').mode().iloc[0]) if present_count else None,
        }

    return {
        'name': str(name),
        'position': position,
        'type': column_type,
        'semantic_type': semantic,
        'missing': missing,
        'missing_percentage': round(missing / total * 100, 2) if total else 0.0,
        'present': present_count,
        'unique': unique,
        'unique_percentage': round(unique / present_count * 100, 2) if present_count else 0.0,
        'duplicate_values': max(0, present_count - unique),
        'stats': stats,
        'outliers': outliers,
        'distribution': _distribution(present, column_type, valid_numeric),
        'top_values': _value_counts(present, present_count),
    }


def profile_dataframe(df: pd.DataFrame, dataset_id: str, source: str = 'original',
                      total_rows: Optional[int] = None) -> Dict[str, Any]:
    """Build the complete profile payload for an in-memory DataFrame."""
    analysed_rows = int(len(df))
    file_rows = int(total_rows if total_rows is not None else analysed_rows)
    sampled = file_rows > analysed_rows
    columns = [str(c) for c in df.columns]
    semantics = _semantic_map(columns)

    column_profiles = [
        profile_column(df[col], col, position, semantics.get(col))
        for position, col in enumerate(df.columns)
    ]

    missing_cells = int(sum(col['missing'] for col in column_profiles))
    total_cells = analysed_rows * len(columns)
    duplicates = int(df.duplicated().sum())
    type_counts = dict(Counter(col['type'] for col in column_profiles))
    outlier_columns = [
        col['name'] for col in column_profiles
        if col.get('outliers') and col['outliers'].get('count', 0) > 0
    ]

    warnings: List[str] = []
    if sampled:
        warnings.append(
            f'File has {file_rows:,} rows; the profile analyses a deterministic '
            f'sample of {analysed_rows:,} rows.'
        )
    high_missing = [
        col['name'] for col in column_profiles if col['missing_percentage'] >= 50
    ]
    if high_missing:
        warnings.append(f'Columns with 50%+ missing values: {", ".join(high_missing[:5])}')
    if duplicates:
        warnings.append(f'{duplicates:,} fully duplicated rows detected.')
    if outlier_columns:
        warnings.append(f'IQR outliers found in: {", ".join(outlier_columns[:5])}')

    return {
        'dataset_id': dataset_id,
        'source': source,
        'generated_at': _now(),
        'cached': False,
        'sampled': sampled,
        'sample_size': analysed_rows,
        'total_rows': file_rows,
        'rows': analysed_rows,
        'columns': len(columns),
        'total_cells': total_cells,
        'missing_cells': missing_cells,
        'missing_percentage': round(missing_cells / total_cells * 100, 2) if total_cells else 0.0,
        'duplicate_rows': duplicates,
        'duplicate_percentage': round(duplicates / analysed_rows * 100, 2) if analysed_rows else 0.0,
        'unique_rows': analysed_rows - duplicates,
        'memory_bytes': int(df.memory_usage(deep=True).sum()),
        'type_counts': type_counts,
        'outlier_columns': outlier_columns,
        'warnings': warnings,
        'column_profiles': column_profiles,
    }


def _resolve_source_path(dataset: Dict[str, Any], source: str) -> Path:
    if source not in ('original', 'cleaned'):
        raise DatasetError("Invalid source. Use 'original' or 'cleaned'.", 400)
    raw = dataset.get('cleaned_path') if source == 'cleaned' else dataset.get('raw_path')
    if source == 'cleaned' and not raw:
        raise DatasetError('No cleaned data is available for this dataset yet.', 404)
    path = Path(raw) if raw else None
    if not path or not path.exists():
        raise DatasetError(f'The {source} file for this dataset is missing on disk.', 404)
    return path


def build_profile(dataset_id: str, source: str = 'original') -> Dict[str, Any]:
    """Compute and persist a fresh profile from the real source file."""
    dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
    path = _resolve_source_path(dataset, source)

    try:
        df, encoding, delimiter = read_csv_robust(path)
    except DatasetError:
        raise
    except Exception as exc:  # noqa: BLE001 - surface a clean API error
        raise DatasetError(f'Could not read the dataset for profiling: {exc}', 400) from exc

    file_rows = int(len(df))
    sampled = file_rows > MAX_PROFILE_ROWS
    analysed = (
        df.sample(n=MAX_PROFILE_ROWS, random_state=42).reset_index(drop=True)
        if sampled else df
    )

    profile = profile_dataframe(analysed, dataset_id=dataset_id, source=source, total_rows=file_rows)
    profile['file'] = {
        'encoding': encoding,
        'delimiter': delimiter,
        'size_bytes': int(path.stat().st_size),
        'modified_at': datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
        'name': path.name,
    }

    database.execute(
        """
        INSERT INTO dataset_profiles
            (id, dataset_id, source, source_path, source_mtime, rows, columns, profile_json, generated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(dataset_id, source) DO UPDATE SET
            source_path = excluded.source_path,
            source_mtime = excluded.source_mtime,
            rows = excluded.rows,
            columns = excluded.columns,
            profile_json = excluded.profile_json,
            generated_at = excluded.generated_at
        """,
        (
            uuid.uuid4().hex,
            dataset_id,
            source,
            str(path),
            float(path.stat().st_mtime),
            profile['rows'],
            profile['columns'],
            json.dumps(profile),
            profile['generated_at'],
        ),
    )
    return profile


def get_profile(dataset_id: str, source: str = 'original', refresh: bool = False) -> Dict[str, Any]:
    """Return a cached profile when the file is unchanged, otherwise recompute."""
    dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
    path = _resolve_source_path(dataset, source)
    mtime = float(path.stat().st_mtime)

    if not refresh:
        row = database.query_one(
            'SELECT * FROM dataset_profiles WHERE dataset_id = ? AND source = ?',
            (dataset_id, source),
        )
        if row and abs(float(row.get('source_mtime') or 0) - mtime) < 1e-6:
            profile = database.json_load(row.get('profile_json'), {})
            if profile:
                profile['cached'] = True
                profile['generated_at'] = row.get('generated_at') or profile.get('generated_at')
                return profile

    return build_profile(dataset_id, source)
