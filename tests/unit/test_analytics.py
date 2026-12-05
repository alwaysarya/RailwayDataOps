"""Unit tests for analytics computations."""
import pandas as pd

from backend.services.analytics_service import _summary, compute_charts
from backend.services.quality_service import detect_schema


def _df():
    return pd.DataFrame({
        'train_id': ['1', '1', '2', '3'],
        'train_name': ['Rajdhani', 'Rajdhani', 'Shatabdi', 'Express'],
        'station': ['Delhi', 'Delhi', 'Mumbai', 'Chennai'],
        'arrival_time': ['2024-01-01 10:00', '2024-01-01 12:00',
                         '2024-01-01 11:00', '2024-01-01 13:00'],
        'departure_time': ['2024-01-01 10:05', '2024-01-01 12:05',
                           '2024-01-01 11:05', '2024-01-01 13:05'],
        'platform': ['1', '1', '2', '2'],
        'delay_minutes': ['10', '20', '0', '30'],
        'passengers': ['100', '100', '200', '300'],
        'status': ['On Time', 'On Time', 'Delayed', 'On Time'],
    })


def test_compute_charts_returns_all_four_charts():
    df = _df()
    schema = detect_schema(list(df.columns))
    charts = compute_charts(df, schema)
    assert set(charts) == {'delay_by_train', 'passengers_by_station',
                           'train_status_distribution', 'platform_distribution'}


def test_delay_by_train_is_average_per_train():
    df = _df()
    charts = compute_charts(df, detect_schema(list(df.columns)))
    chart = charts['delay_by_train']
    lookup = dict(zip(chart['labels'], chart['data']))
    assert lookup['Rajdhani'] == 15.0
    assert lookup['Shatabdi'] == 0.0


def test_passengers_by_station_sums_values():
    df = _df()
    charts = compute_charts(df, detect_schema(list(df.columns)))
    chart = charts['passengers_by_station']
    lookup = dict(zip(chart['labels'], chart['data']))
    assert lookup['Delhi'] == 200
    assert lookup['Mumbai'] == 200
    assert lookup['Chennai'] == 300


def test_status_and_platform_distributions():
    df = _df()
    charts = compute_charts(df, detect_schema(list(df.columns)))
    status_lookup = dict(zip(charts['train_status_distribution']['labels'],
                             charts['train_status_distribution']['data']))
    assert status_lookup['On Time'] == 3
    assert status_lookup['Delayed'] == 1
    platform_lookup = dict(zip(charts['platform_distribution']['labels'],
                               charts['platform_distribution']['data']))
    assert platform_lookup['Platform 1'] == 2
    assert platform_lookup['Platform 2'] == 2


def test_summary_metrics_are_real():
    df = _df()
    schema = detect_schema(list(df.columns))
    quality = {'quality_score': 90.0}
    summary = _summary(df, schema, quality)
    assert summary['total_records'] == 4
    assert summary['average_delay'] == 15.0
    assert summary['total_passengers'] == 700
    assert summary['on_time_percentage'] == 75.0
    assert summary['stations_count'] == 3
    assert summary['quality_score'] == 90.0


def test_missing_columns_produce_empty_charts():
    df = pd.DataFrame({'foo': ['a', 'b'], 'bar': ['1', '2']})
    schema = detect_schema(list(df.columns))
    charts = compute_charts(df, schema)
    for chart in charts.values():
        assert chart['labels'] == []
        assert chart['data'] == []
