"""Analytics service: real Chart.js data computed from processed datasets."""
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from backend.core import database
from backend.services import dataset_service
from backend.services.dataset_service import DatasetError, read_csv_robust
from backend.services.quality_service import analyze_dataframe, detect_schema

GREEN = 'rgba(38, 155, 120, 0.65)'
GREEN_BORDER = 'rgba(38, 155, 120, 1)'
PALETTE = [
    'rgba(38, 155, 120, 0.65)', 'rgba(226, 164, 67, 0.65)',
    'rgba(53, 162, 235, 0.65)', 'rgba(216, 95, 95, 0.65)',
    'rgba(120, 100, 200, 0.65)', 'rgba(45, 155, 112, 0.65)',
]


def _series(df: pd.DataFrame, schema: Dict[str, Any], field: str) -> Optional[pd.Series]:
    actual = (schema.get('mapping') or {}).get(field)
    if actual and actual in df.columns:
        return df[actual]
    return None


def _empty_chart(title: str, chart_type: str) -> Dict[str, Any]:
    return {'labels': [], 'data': [], 'title': title, 'type': chart_type}


def compute_charts(df: pd.DataFrame, schema: Dict[str, Any]) -> Dict[str, Any]:
    """Compute the four required charts from a DataFrame."""
    charts: Dict[str, Any] = {}

    # Chart 1: Average delay by train
    train_id = _series(df, schema, 'train_id')
    delay = _series(df, schema, 'delay_minutes')
    train_name = _series(df, schema, 'train_name')
    if train_id is not None and delay is not None:
        tmp = pd.DataFrame({'train': train_id.astype(str)})
        tmp['delay'] = pd.to_numeric(delay, errors='coerce')
        tmp = tmp.dropna(subset=['delay'])
        if not tmp.empty:
            grouped = tmp.groupby('train')['delay'].mean().round(2).sort_values(ascending=False)
            labels = []
            for tid in grouped.index:
                label = tid
                if train_name is not None:
                    mask = train_id.astype(str) == tid
                    vals = train_name[mask]
                    if not vals.empty:
                        label = str(vals.iloc[0])
                labels.append(label)
            charts['delay_by_train'] = {
                'labels': labels, 'data': grouped.tolist(),
                'title': 'Average Delay by Train', 'type': 'bar',
                'backgroundColor': GREEN, 'borderColor': GREEN_BORDER,
            }
        else:
            charts['delay_by_train'] = _empty_chart('Average Delay by Train', 'bar')
    else:
        charts['delay_by_train'] = _empty_chart('Average Delay by Train', 'bar')

    # Chart 2: Passengers by station
    station = _series(df, schema, 'station')
    passengers = _series(df, schema, 'passengers')
    if station is not None and passengers is not None:
        tmp = pd.DataFrame({'station': station.astype(str)})
        tmp['passengers'] = pd.to_numeric(passengers, errors='coerce')
        tmp = tmp.dropna(subset=['passengers'])
        if not tmp.empty:
            grouped = tmp.groupby('station')['passengers'].sum().sort_values(ascending=False)
            charts['passengers_by_station'] = {
                'labels': grouped.index.tolist(), 'data': grouped.tolist(),
                'title': 'Passengers by Station', 'type': 'doughnut',
                'backgroundColor': [PALETTE[i % len(PALETTE)] for i in range(len(grouped))],
                'borderColor': [GREEN_BORDER] * len(grouped),
            }
        else:
            charts['passengers_by_station'] = _empty_chart('Passengers by Station', 'doughnut')
    else:
        charts['passengers_by_station'] = _empty_chart('Passengers by Station', 'doughnut')

    # Chart 3: Status distribution
    status = _series(df, schema, 'status')
    if status is not None:
        counts = status.astype(str).str.strip().str.title().value_counts()
        charts['train_status_distribution'] = {
            'labels': counts.index.tolist(), 'data': counts.tolist(),
            'title': 'Train Status Distribution', 'type': 'pie',
            'backgroundColor': [PALETTE[i % len(PALETTE)] for i in range(len(counts))],
            'borderColor': [GREEN_BORDER] * len(counts),
        }
    else:
        charts['train_status_distribution'] = _empty_chart('Train Status Distribution', 'pie')

    # Chart 4: Platform distribution
    platform = _series(df, schema, 'platform')
    if platform is not None:
        p = platform.astype(str).str.strip()
        p = p[p.str.lower().isin(['', 'nan', 'none', 'null']) == False]  # noqa: E712
        counts = p.value_counts().sort_index()
        charts['platform_distribution'] = {
            'labels': [f'Platform {x}' for x in counts.index.tolist()],
            'data': counts.tolist(),
            'title': 'Platform Distribution', 'type': 'bar',
            'backgroundColor': GREEN, 'borderColor': GREEN_BORDER,
        }
    else:
        charts['platform_distribution'] = _empty_chart('Platform Distribution', 'bar')

    return charts


def _summary(df: pd.DataFrame, schema: Dict[str, Any], quality: Dict[str, Any]) -> Dict[str, Any]:
    delay = _series(df, schema, 'delay_minutes')
    passengers = _series(df, schema, 'passengers')
    status = _series(df, schema, 'status')

    avg_delay = 0.0
    if delay is not None:
        nums = pd.to_numeric(delay, errors='coerce').dropna()
        if not nums.empty:
            avg_delay = round(float(nums.mean()), 2)

    total_passengers = 0
    if passengers is not None:
        nums = pd.to_numeric(passengers, errors='coerce').dropna()
        total_passengers = int(nums.sum())

    on_time_pct = 0.0
    if status is not None and len(status):
        s = status.astype(str).str.strip().str.lower().str.replace('_', ' ')
        on_time = s.isin(['on time', 'early', 'ontime']).sum()
        on_time_pct = round(on_time / len(s) * 100, 2)

    return {
        'total_records': int(len(df)),
        'average_delay': avg_delay,
        'total_passengers': total_passengers,
        'on_time_percentage': on_time_pct,
        'stations_count': int(_series(df, schema, 'station').nunique()) if _series(df, schema, 'station') is not None else 0,
        'platforms_count': int(_series(df, schema, 'platform').nunique()) if _series(df, schema, 'platform') is not None else 0,
        'quality_score': quality.get('quality_score', 0),
    }


def get_dataset_analytics(dataset_id: str, source: str = 'auto') -> Dict[str, Any]:
    """Compute analytics for one dataset (cleaned data preferred when available)."""
    dataset = dataset_service.get_dataset(dataset_id, include_quality=True)
    path = dataset.get('raw_path')
    used_source = 'original'
    if source == 'cleaned' or (source == 'auto' and dataset.get('cleaned_path')):
        if dataset.get('cleaned_path'):
            path = dataset['cleaned_path']
            used_source = 'cleaned'
    df, _, _ = read_csv_robust(Path(path))
    schema = dataset.get('schema') or detect_schema([str(c) for c in df.columns])
    quality = analyze_dataframe(df, schema)
    return {
        'dataset_id': dataset_id,
        'source': used_source,
        'summary': _summary(df, schema, quality),
        'charts': compute_charts(df, schema),
        'schema': schema,
    }


def get_overview() -> Dict[str, Any]:
    """Aggregate analytics across all datasets."""
    datasets = dataset_service.list_datasets()
    total_datasets = len(datasets)
    total_records = sum(int(d.get('row_count') or 0) for d in datasets)
    quality_scores = [d.get('quality_score') for d in datasets if d.get('quality_score') is not None]
    overall_quality = round(sum(quality_scores) / len(quality_scores), 2) if quality_scores else 0

    processed_records = 0
    delay_sum = 0.0
    delay_count = 0
    total_passengers = 0
    for d in datasets:
        path = d.get('cleaned_path') or d.get('raw_path')
        if not path or not Path(path).exists():
            continue
        try:
            df, _, _ = read_csv_robust(Path(path))
        except DatasetError:
            continue
        if d.get('cleaned_path'):
            processed_records += int(len(df))
        schema = d.get('schema') or detect_schema([str(c) for c in df.columns])
        delay = _series(df, schema, 'delay_minutes')
        if delay is not None:
            nums = pd.to_numeric(delay, errors='coerce').dropna()
            if not nums.empty:
                delay_sum += float(nums.sum())
                delay_count += int(len(nums))
        passengers = _series(df, schema, 'passengers')
        if passengers is not None:
            total_passengers += int(pd.to_numeric(passengers, errors='coerce').dropna().sum())

    from backend.services import job_service
    recent_jobs = job_service.list_jobs(limit=5)
    latest = datasets[0] if datasets else None

    return {
        'total_datasets': total_datasets,
        'total_records': total_records,
        'processed_records': processed_records,
        'average_delay': round(delay_sum / delay_count, 2) if delay_count else 0,
        'total_passengers': total_passengers,
        'overall_quality_score': overall_quality,
        'recent_jobs': recent_jobs,
        'latest_dataset': latest,
    }
