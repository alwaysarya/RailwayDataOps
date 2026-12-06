"""AI-powered anomaly detection (Feature 03).

The detector runs entirely on the real dataset contents. It combines a
dependency-free NumPy implementation of an Isolation Forest (the classic
tree-ensemble anomaly model) with robust univariate signals:

* modified z-score extremes for numeric and timestamp columns,
* invalid numeric/date values,
* rare categorical values,
* missing values in otherwise-complete columns.

Every reported row carries the reasons that triggered it, and the run summary,
row scores and offending records are persisted in ``anomaly_runs`` so repeat
views are fast without ever serving stale scores (the source file mtime, method
and sensitivity form the cache signature).
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.core import database
from backend.services import dataset_service
from backend.services.dataset_service import DatasetError, read_csv_robust
from backend.services.quality_service import detect_schema, missing_mask

MAX_ANALYSIS_ROWS = 50_000
MIN_FOREST_ROWS = 8
TREE_COUNT = 100
TREE_SAMPLE_SIZE = 256
MAX_ANOMALIES = 200
MAX_REASONS_PER_ROW = 5
RANDOM_SEED = 42

METHODS = ['hybrid', 'isolation_forest', 'statistical']
SENSITIVITIES = ['low', 'medium', 'high']
DEFAULT_METHOD = 'hybrid'
DEFAULT_SENSITIVITY = 'medium'

SENSITIVITY_CONFIG: Dict[str, Dict[str, float]] = {
    'low': {'contamination': 0.01, 'z_threshold': 4.0, 'rare_frequency': 0.005, 'missing_rate': 0.10},
    'medium': {'contamination': 0.03, 'z_threshold': 3.5, 'rare_frequency': 0.02, 'missing_rate': 0.20},
    'high': {'contamination': 0.07, 'z_threshold': 2.5, 'rare_frequency': 0.05, 'missing_rate': 0.35},
}

METHOD_LABELS = {
    'hybrid': 'Hybrid AI (Isolation Forest + robust statistics)',
    'isolation_forest': 'Isolation Forest only',
    'statistical': 'Robust statistics only',
}


class AnomalyError(Exception):
    """User-facing anomaly detection error."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _safe_float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def _parse_dates(series: pd.Series) -> pd.Series:
    try:
        return pd.to_datetime(series, errors='coerce', format='mixed')
    except (TypeError, ValueError):
        return pd.to_datetime(series, errors='coerce')


def _robust_scale(values: pd.Series) -> float:
    """MAD-based scale with IQR and std fallbacks, so it never divides by zero."""
    if values.empty:
        return 0.0
    median = float(values.median())
    mad = float((values - median).abs().median())
    if mad > 0:
        return 1.4826 * mad
    q1, q3 = values.quantile(0.25), values.quantile(0.75)
    iqr = float(q3 - q1)
    if iqr > 0:
        return iqr / 1.349
    std = float(values.std(ddof=0))
    if std > 0:
        return std
    return 0.0


def _display(value: Any) -> str:
    if value is None:
        return ''
    try:
        if pd.isna(value):
            return ''
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text if len(text) <= 120 else text[:119] + '…'


def _resolve_source_path(dataset: Dict[str, Any], source: str) -> Path:
    if source == 'cleaned':
        raw = dataset.get('cleaned_path')
        if not raw:
            raise DatasetError('No cleaned data is available for this dataset yet.', 404)
    else:
        raw = dataset.get('raw_path')
    path = Path(raw) if raw else None
    if not path or not path.exists():
        raise DatasetError(f'The {source} file for this dataset is missing on disk.', 404)
    return path


# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------
def _extract_features(df: pd.DataFrame, schema: Dict[str, Any]) -> List[Dict[str, Any]]:
    mapping = schema.get('mapping') or {}
    canonical_by_column = {actual: canonical for canonical, actual in mapping.items()}
    numeric_columns = set(schema.get('numeric_columns') or [])
    date_columns = set(schema.get('date_columns') or [])

    features: List[Dict[str, Any]] = []
    for column in df.columns:
        name = str(column)
        normalized = name.strip().lower().replace('-', '_').replace(' ', '_')
        if normalized in ('id', 'uuid') or normalized.endswith('_id'):
            continue  # identifiers are unique by design, not anomalies

        series = df[column]
        missing = missing_mask(series)
        present_mask = ~missing
        if not present_mask.any():
            continue

        present = series[present_mask]
        canonical = canonical_by_column.get(column)

        kind: Optional[str] = None
        if column in date_columns or canonical in ('arrival_time', 'departure_time'):
            kind = 'datetime'
        elif column in numeric_columns or canonical in ('platform', 'delay_minutes', 'passengers'):
            kind = 'numeric'

        if kind is None:
            parsed_number = pd.to_numeric(present, errors='coerce')
            if parsed_number.notna().mean() >= 0.9:
                kind = 'numeric'
            elif any(token in normalized for token in ('date', 'time')):
                parsed_date = _parse_dates(present)
                if parsed_date.notna().mean() >= 0.8:
                    kind = 'datetime'

        if kind is None:
            kind = 'categorical'

        if kind == 'numeric':
            values = pd.to_numeric(series, errors='coerce')
            valid = values.notna()
            invalid = present_mask & ~valid
            if int(valid.sum()) < 1:
                continue
            if values[valid].nunique() < 2 and not bool(invalid.any()):
                continue
        elif kind == 'datetime':
            parsed = _parse_dates(series)
            valid = parsed.notna()
            invalid = present_mask & ~valid
            if int(valid.sum()) < 1:
                continue
            values = pd.Series(np.nan, index=series.index, dtype='float64')
            values[valid] = parsed[valid].astype('int64').astype('float64') / 1_000_000_000.0
            if values[valid].nunique() < 2 and not bool(invalid.any()):
                continue
        else:
            values = series.astype('string').str.strip()
            valid = present_mask
            invalid = pd.Series(False, index=series.index)
            non_empty = values[valid]
            unique_count = int(non_empty.nunique(dropna=True))
            if unique_count <= 1:
                continue
            unique_ratio = unique_count / max(1, len(non_empty))
            if unique_count > 50 or (unique_count > 20 and unique_ratio > 0.5):
                continue  # high-cardinality text behaves like an identifier

        features.append({
            'name': name,
            'kind': kind,
            'values': values,
            'missing': missing.fillna(False).astype(bool),
            'valid': valid.fillna(False).astype(bool),
            'invalid': invalid.fillna(False).astype(bool),
            'missing_rate': float(missing.mean()) if len(missing) else 0.0,
        })
    return features


# ---------------------------------------------------------------------------
# Isolation Forest (NumPy, dependency-free)
# ---------------------------------------------------------------------------
def _average_path_length(size: int) -> float:
    if size <= 1:
        return 0.0
    if size == 2:
        return 1.0
    return 2.0 * (math.log(size - 1) + 0.5772156649) - 2.0 * (size - 1) / size


def _build_tree(matrix: np.ndarray, depth: int, max_depth: int, rng: np.random.Generator):
    size = matrix.shape[0]
    if depth >= max_depth or size <= 1:
        return ('leaf', size)

    ranges = np.ptp(matrix, axis=0)
    candidates = np.flatnonzero(ranges > 0)
    if candidates.size == 0:
        return ('leaf', size)

    feature = int(rng.choice(candidates))
    column = matrix[:, feature]
    low = float(column.min())
    high = float(column.max())
    if not high > low:
        return ('leaf', size)
    split = float(rng.uniform(low, high))
    left_mask = column < split
    if left_mask.all() or not left_mask.any():
        return ('leaf', size)
    return (
        'node',
        feature,
        split,
        _build_tree(matrix[left_mask], depth + 1, max_depth, rng),
        _build_tree(matrix[~left_mask], depth + 1, max_depth, rng),
    )


def _tree_depths(tree, matrix: np.ndarray) -> np.ndarray:
    depths = np.zeros(matrix.shape[0], dtype='float64')
    stack = [(tree, np.arange(matrix.shape[0]), 0)]
    while stack:
        node, indices, depth = stack.pop()
        if node[0] == 'leaf':
            depths[indices] = depth + _average_path_length(int(node[1]))
            continue
        _, feature, split, left, right = node
        mask = matrix[indices, feature] < split
        if mask.any():
            stack.append((left, indices[mask], depth + 1))
        if (~mask).any():
            stack.append((right, indices[~mask], depth + 1))
    return depths


def _isolation_scores(matrix: np.ndarray) -> np.ndarray:
    rows = matrix.shape[0]
    sample_size = min(TREE_SAMPLE_SIZE, rows)
    max_depth = int(math.ceil(math.log2(max(2, sample_size))))
    rng = np.random.default_rng(RANDOM_SEED)

    totals = np.zeros(rows, dtype='float64')
    for _ in range(TREE_COUNT):
        if sample_size < rows:
            indices = rng.choice(rows, size=sample_size, replace=False)
        else:
            indices = np.arange(rows)
        tree = _build_tree(matrix[indices], 0, max_depth, rng)
        totals += _tree_depths(tree, matrix)

    mean_depth = totals / TREE_COUNT
    normaliser = _average_path_length(sample_size) or 1.0
    return np.power(2.0, -mean_depth / normaliser)


def _forest_matrix(features: List[Dict[str, Any]]) -> Tuple[Optional[np.ndarray], List[str]]:
    columns: List[Tuple[str, pd.Series]] = []
    for feature in features:
        if feature['kind'] not in ('numeric', 'datetime'):
            continue
        values = feature['values']
        valid = feature['valid']
        if int(valid.sum()) < 2 or values[valid].nunique() < 2:
            continue
        median = float(values[valid].median())
        scale = _robust_scale(values[valid])
        if scale <= 0:
            scale = 1.0
        standardised = ((values - median) / scale).clip(-10, 10).fillna(0.0)
        columns.append((feature['name'], standardised))
    if not columns:
        return None, []
    matrix = np.column_stack([series.to_numpy(dtype='float64') for _, series in columns])
    if not np.isfinite(matrix).all():
        matrix = np.nan_to_num(matrix, nan=0.0, posinf=10.0, neginf=-10.0)
    return matrix, [name for name, _ in columns]


# ---------------------------------------------------------------------------
# Robust statistical signals
# ---------------------------------------------------------------------------
def _statistical_reasons(
    df: pd.DataFrame,
    features: List[Dict[str, Any]],
    config: Dict[str, float],
) -> Tuple[Dict[Any, List[Dict[str, Any]]], Dict[str, Dict[str, Any]]]:
    reasons: Dict[Any, List[Dict[str, Any]]] = {}
    summary: Dict[str, Dict[str, Any]] = {}
    z_threshold = float(config['z_threshold'])
    rare_frequency = float(config['rare_frequency'])
    missing_rate_limit = float(config['missing_rate'])

    def add(index: Any, column: str, kind: str, value: Any, score: float, message: str) -> None:
        reasons.setdefault(index, []).append({
            'column': column,
            'kind': kind,
            'value': _display(value),
            'score': round(max(0.0, min(100.0, score)), 1),
            'message': message,
        })
        entry = summary.setdefault(column, {'column': column, 'kind': kind, 'flagged': 0, 'max_score': 0.0})
        entry['flagged'] += 1
        entry['max_score'] = max(entry['max_score'], score)

    for feature in features:
        name = feature['name']
        kind = feature['kind']
        values = feature['values']
        missing = feature['missing']
        invalid = feature['invalid']
        valid = feature['valid']

        # Invalid numeric/date cells are anomalies regardless of distribution.
        for index in values.index[invalid]:
            raw = df.at[index, name] if name in df.columns else None
            label = 'number' if kind == 'numeric' else 'date'
            add(index, name, 'invalid', raw, 90.0,
                f'{name} = "{_display(raw)}" is not a valid {label}.')

        if kind in ('numeric', 'datetime'):
            present = values[valid]
            if present.empty or present.nunique() < 2:
                continue
            median = float(present.median())
            scale = _robust_scale(present)
            if scale > 0:
                z_scores = (values - median).abs() / scale
                flagged = valid & (z_scores > z_threshold)
                for index in values.index[flagged.fillna(False)]:
                    z_value = float(z_scores.loc[index])
                    raw = df.at[index, name] if name in df.columns else values.loc[index]
                    score = 50.0 + 50.0 * (z_value / z_threshold - 1.0)
                    add(index, name, kind, raw, score,
                        f'{name} is an extreme value ({_display(raw)}) — modified z-score '
                        f'{z_value:.2f} exceeds {z_threshold}.')
            else:
                # Zero spread: anything that differs from the dominant value is suspicious.
                modes = present.mode()
                if modes.empty:
                    continue
                dominant = modes.iloc[0]
                flagged = valid & (values != dominant)
                for index in values.index[flagged.fillna(False)]:
                    raw = df.at[index, name] if name in df.columns else values.loc[index]
                    add(index, name, kind, raw, 90.0,
                        f'{name} differs from the dominant value "{_display(dominant)}" '
                        f'in an otherwise constant column.')
        else:
            present = values[valid]
            if present.empty:
                continue
            counts = present.value_counts(dropna=True)
            total = int(counts.sum())
            if total == 0:
                continue
            rare_values = [
                value for value, count in counts.items()
                if count < total and (count / total) <= rare_frequency
            ]
            # Avoid exploding on a long tail of one-off text values.
            if len(rare_values) > max(3, int(len(counts) * 0.5)):
                continue
            for value in rare_values:
                count = int(counts[value])
                frequency = count / total
                score = 55.0 + 45.0 * (1.0 - frequency / rare_frequency)
                flagged = valid & (values == value)
                for index in values.index[flagged.fillna(False)]:
                    add(index, name, 'categorical', value, score,
                        f'{name} = "{_display(value)}" is a rare category '
                        f'({count} of {total} rows, {frequency * 100:.2f}%).')

        if 0 < feature['missing_rate'] <= missing_rate_limit:
            for index in values.index[missing]:
                rate = feature['missing_rate']
                score = 50.0 + 30.0 * (1.0 - rate / missing_rate_limit)
                add(index, name, 'missing', '(missing)', score,
                    f'{name} is missing for this row even though only '
                    f'{rate * 100:.1f}% of the column is empty.')

    return reasons, summary


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------
def _detect_anomalies(
    df: pd.DataFrame,
    dataset_id: str,
    source: str,
    method: str,
    sensitivity: str,
    file_rows: int,
    sampled: bool,
) -> Dict[str, Any]:
    config = SENSITIVITY_CONFIG[sensitivity]
    schema = detect_schema([str(column) for column in df.columns])
    features = _extract_features(df, schema)
    reasons, feature_summary = _statistical_reasons(df, features, config)

    matrix, matrix_columns = _forest_matrix(features)
    forest_available = bool(matrix is not None and len(df) >= MIN_FOREST_ROWS)
    notes: List[str] = []
    if not features:
        notes.append('No numeric, date or categorical columns were available for anomaly scoring.')
    if method in ('hybrid', 'isolation_forest') and not forest_available:
        reason = 'fewer than 8 rows or no varying numeric/date columns' if matrix is not None else 'no varying numeric/date columns'
        notes.append(f'Isolation Forest was not applicable ({reason}).')

    method_used = method
    if method == 'isolation_forest' and not forest_available:
        raise AnomalyError(
            'Isolation Forest needs at least 8 rows and one numeric or date column '
            'with variation. Use the hybrid or statistical method for this dataset.'
        )
    if method == 'hybrid' and not forest_available:
        method_used = 'statistical'

    rows = int(len(df))
    model_scores: Optional[np.ndarray] = None
    percentiles = np.zeros(rows, dtype='float64')
    forest_flagged = np.zeros(rows, dtype=bool)
    if forest_available:
        model_scores = _isolation_scores(matrix)
        order = np.argsort(-model_scores, kind='stable')
        ranks = np.empty(rows, dtype='float64')
        ranks[order] = np.arange(rows, dtype='float64')
        percentiles = 1.0 - (ranks / max(1, rows - 1)) if rows > 1 else np.ones(rows)
        cut = int(math.floor(rows * float(config['contamination'])))
        if cut > 0:
            forest_flagged[order[:cut]] = True

    positions = {index: position for position, index in enumerate(df.index)}
    risk_scores: Dict[Any, float] = {}
    flagged_indices: List[Any] = []
    for index in df.index:
        position = positions[index]
        row_reasons = reasons.get(index, [])
        reason_max = max((reason['score'] for reason in row_reasons), default=0.0)
        forest_risk = float(percentiles[position] * 100.0) if forest_available else 0.0

        if method == 'statistical':
            risk = reason_max
            flagged = bool(row_reasons)
        elif method == 'isolation_forest':
            risk = forest_risk
            flagged = bool(forest_flagged[position])
        else:
            risk = max(reason_max, forest_risk)
            flagged = bool(row_reasons) or bool(forest_flagged[position])

        if flagged and forest_available and not row_reasons:
            # Give model-only flags a concrete explanation from the largest feature deviation.
            feature_position = int(np.argmax(np.abs(matrix[position])))
            column = matrix_columns[feature_position]
            raw = df.at[index, column] if column in df.columns else None
            row_reasons.append({
                'column': column,
                'kind': 'model',
                'value': _display(raw),
                'score': round(forest_risk, 1),
                'message': (
                    f'Isolation Forest isolated this row (score '
                    f'{model_scores[position]:.3f}, top '
                    f'{(1.0 - percentiles[position]) * 100:.1f}% most unusual).'
                ),
            })
            entry = feature_summary.setdefault(
                column, {'column': column, 'kind': 'model', 'flagged': 0, 'max_score': 0.0}
            )
            entry['flagged'] += 1
            entry['max_score'] = max(entry['max_score'], forest_risk)

        row_reasons.sort(key=lambda item: item['score'], reverse=True)
        reasons[index] = row_reasons[:MAX_REASONS_PER_ROW]
        risk_scores[index] = round(min(100.0, risk), 1)
        if flagged:
            flagged_indices.append(index)

    flagged_indices.sort(key=lambda index: (-risk_scores[index], positions[index]))
    total_flagged = len(flagged_indices)
    anomalies: List[Dict[str, Any]] = []
    for index in flagged_indices[:MAX_ANOMALIES]:
        row = {
            str(column): _display(df.at[index, column])
            for column in df.columns
            if column in df.columns
        }
        anomalies.append({
            'row': int(index) + 2 if isinstance(index, (int, np.integer)) else str(index),
            'index': int(index) if isinstance(index, (int, np.integer)) else str(index),
            'risk_score': risk_scores[index],
            'model_score': (
                round(float(model_scores[positions[index]]), 4) if model_scores is not None else None
            ),
            'reasons': reasons.get(index, []),
            'values': row,
        })

    risks = list(risk_scores.values()) or [0.0]
    feature_rows = sorted(
        (
            {
                'column': entry['column'],
                'kind': entry['kind'],
                'flagged': entry['flagged'],
                'max_score': round(float(entry['max_score']), 1),
            }
            for entry in feature_summary.values()
        ),
        key=lambda item: (-item['flagged'], -item['max_score'], item['column']),
    )

    return {
        'dataset_id': dataset_id,
        'source': source,
        'method': method,
        'method_used': method_used,
        'method_label': METHOD_LABELS.get(method_used, method_used),
        'sensitivity': sensitivity,
        'contamination': float(config['contamination']),
        'rows': int(file_rows),
        'analyzed_rows': rows,
        'columns': int(df.shape[1]),
        'sampled': bool(sampled),
        'model_available': forest_available,
        'anomaly_count': total_flagged,
        'anomaly_percentage': round(total_flagged / rows * 100.0, 2) if rows else 0.0,
        'normal_count': max(0, rows - total_flagged),
        'mean_risk': round(float(np.mean(risks)), 2),
        'max_risk': round(float(np.max(risks)), 2),
        'feature_summary': feature_rows,
        'anomalies': anomalies,
        'notes': notes,
        'evaluated_at': _now(),
        'cached': False,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def anomaly_meta() -> Dict[str, Any]:
    return {
        'methods': METHODS,
        'method_labels': METHOD_LABELS,
        'default_method': DEFAULT_METHOD,
        'sensitivities': SENSITIVITIES,
        'default_sensitivity': DEFAULT_SENSITIVITY,
        'sensitivity_config': SENSITIVITY_CONFIG,
        'max_analysis_rows': MAX_ANALYSIS_ROWS,
        'minimum_forest_rows': MIN_FOREST_ROWS,
        'description': (
            'Isolation Forest (NumPy) combined with modified z-scores, invalid-value checks, '
            'rare-category detection and missing-value signals. Every score is derived from the '
            'actual dataset contents.'
        ),
    }


def _signature(source: str, method: str, sensitivity: str, mtime: float) -> str:
    raw = f'{source}|{method}|{sensitivity}|{mtime:.6f}'
    # Cache-key fingerprint only; not used for authentication or integrity.
    return hashlib.sha1(raw.encode('utf-8'), usedforsecurity=False).hexdigest()


def get_anomalies(
    dataset_id: str,
    source: str = 'original',
    method: str = DEFAULT_METHOD,
    sensitivity: str = DEFAULT_SENSITIVITY,
    refresh: bool = False,
) -> Dict[str, Any]:
    method = (method or DEFAULT_METHOD).strip().lower()
    sensitivity = (sensitivity or DEFAULT_SENSITIVITY).strip().lower()
    if method not in METHODS:
        raise AnomalyError(f"Invalid method. Use one of: {', '.join(METHODS)}.")
    if sensitivity not in SENSITIVITIES:
        raise AnomalyError(f"Invalid sensitivity. Use one of: {', '.join(SENSITIVITIES)}.")

    dataset = dataset_service.get_dataset(dataset_id, include_quality=False)
    path = _resolve_source_path(dataset, source)
    mtime = float(path.stat().st_mtime)
    signature = _signature(source, method, sensitivity, mtime)

    if not refresh:
        cached = database.query_one(
            """
            SELECT * FROM anomaly_runs
            WHERE dataset_id = ? AND source = ? AND signature = ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (dataset_id, source, signature),
        )
        if cached:
            payload = database.json_load(cached.get('results_json'), {})
            if payload:
                payload['cached'] = True
                payload['evaluated_at'] = cached.get('created_at') or payload.get('evaluated_at')
                return payload

    try:
        df, _encoding, _delimiter = read_csv_robust(path)
    except DatasetError:
        raise
    except Exception as exc:  # noqa: BLE001 - surface a clean API error
        raise DatasetError(f'Could not read the dataset for anomaly detection: {exc}', 400) from exc

    file_rows = int(len(df))
    if file_rows == 0:
        raise AnomalyError('The dataset has no rows to analyse.')
    sampled = file_rows > MAX_ANALYSIS_ROWS
    analysed = (
        df.sample(n=MAX_ANALYSIS_ROWS, random_state=RANDOM_SEED).sort_index()
        if sampled else df
    )

    payload = _detect_anomalies(
        analysed,
        dataset_id=dataset_id,
        source=source,
        method=method,
        sensitivity=sensitivity,
        file_rows=file_rows,
        sampled=sampled,
    )

    summary = {key: value for key, value in payload.items() if key != 'anomalies'}
    summary['anomaly_percentage'] = payload['anomaly_percentage']
    try:
        database.execute(
            """
            INSERT INTO anomaly_runs
                (id, dataset_id, source, source_mtime, signature, method, sensitivity,
                 rows, columns, anomaly_count, summary_json, results_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uuid.uuid4().hex,
                dataset_id,
                source,
                mtime,
                signature,
                payload['method_used'],
                sensitivity,
                payload['rows'],
                payload['columns'],
                payload['anomaly_count'],
                json.dumps(summary, default=str),
                json.dumps(payload, default=str),
                payload['evaluated_at'],
            ),
        )
    except Exception:  # noqa: BLE001  # persistence must never hide real results  # nosec B110
        pass

    return payload


def list_runs(dataset_id: str, limit: int = 20) -> List[Dict[str, Any]]:
    dataset_service.get_dataset(dataset_id, include_quality=False)
    limit = max(1, min(int(limit), 200))
    rows = database.query_all(
        'SELECT * FROM anomaly_runs WHERE dataset_id = ? ORDER BY created_at DESC LIMIT ?',
        (dataset_id, limit),
    )
    runs: List[Dict[str, Any]] = []
    for row in rows:
        summary = database.json_load(row.get('summary_json'), {})
        runs.append({
            'id': row.get('id'),
            'dataset_id': row.get('dataset_id'),
            'source': row.get('source'),
            'method': row.get('method'),
            'sensitivity': row.get('sensitivity'),
            'rows': row.get('rows'),
            'analyzed_rows': summary.get('analyzed_rows', row.get('rows')),
            'columns': row.get('columns'),
            'anomaly_count': row.get('anomaly_count'),
            'anomaly_percentage': summary.get('anomaly_percentage', 0.0),
            'sampled': summary.get('sampled', False),
            'created_at': row.get('created_at'),
        })
    return runs
