"""Analytics pipeline for the Railway Data Quality System.

Generates statistics and Chart.js-ready data from railway datasets.
"""

import pandas as pd
import numpy as np
from typing import Dict, Any, List, Optional, Tuple
from collections import Counter


def load_dataframe(filepath: str, encoding: str = 'utf-8') -> pd.DataFrame:
    """Load CSV data into a Pandas DataFrame.
    
    Args:
        filepath: Path to the CSV file
        encoding: File encoding
        
    Returns:
        DataFrame with loaded data, or empty DataFrame on error
    """
    try:
        df = pd.read_csv(filepath, encoding=encoding)
        return df
    except Exception as e:
        print(f"Error loading data: {e}")
        return pd.DataFrame()


def calculate_average_delay_by_train(df: pd.DataFrame) -> Dict[str, Any]:
    """Calculate average delay minutes by train.
    
    Args:
        df: DataFrame containing railway data with 'train_id' and 'delay_minutes' columns
        
    Returns:
        Dictionary with Chart.js-ready data
    """
    if df.empty or 'train_id' not in df.columns or 'delay_minutes' not in df.columns:
        return {
            'labels': [],
            'data': [],
            'title': 'Average Delay by Train',
            'type': 'bar'
        }
    
    # Group by train_id and calculate average delay
    delay_by_train = df.groupby('train_id')['delay_minutes'].mean().round(2)
    
    # Sort by average delay (descending)
    delay_by_train = delay_by_train.sort_values(ascending=False)
    
    # Get train names for labels (using train_id as fallback)
    train_names = {}
    for train_id in delay_by_train.index:
        station_row = df[df['train_id'] == train_id]
        if not station_row.empty:
            train_names[train_id] = station_row['train_name'].iloc[0] if 'train_name' in station_row.columns else str(train_id)
    
    labels = [train_names.get(tid, str(tid)) for tid in delay_by_train.index]
    data = delay_by_train.tolist()
    
    return {
        'labels': labels,
        'data': data,
        'title': 'Average Delay by Train',
        'type': 'bar',
        'backgroundColor': 'rgba(38, 155, 120, 0.5)',
        'borderColor': 'rgba(38, 155, 120, 1)'
    }


def calculate_passengers_by_station(df: pd.DataFrame) -> Dict[str, Any]:
    """Calculate total passengers by station.
    
    Args:
        df: DataFrame containing railway data with 'station' and 'passengers' columns
        
    Returns:
        Dictionary with Chart.js-ready data
    """
    if df.empty or 'station' not in df.columns or 'passengers' not in df.columns:
        return {
            'labels': [],
            'data': [],
            'title': 'Passengers by Station',
            'type': 'doughnut'
        }
    
    # Group by station and calculate total passengers
    passengers_by_station = df.groupby('station')['passengers'].sum().sort_values(ascending=False)
    
    # Get station names
    station_names = {}
    for station_id in passengers_by_station.index:
        station_row = df[df['station'] == station_id]
        if not station_row.empty:
            station_names[station_id] = station_row['station'].iloc[0] if 'station' in station_row.columns else f'Station {station_id}'
    
    # If station column is numeric, use IDs as labels
    if df['station'].dtype in [int, float] or (df['station'].nunique() < 10 and df['station'].nunique() > 1):
        labels = [station_names.get(sid, f'Station {sid}') for sid in passengers_by_station.index]
    else:
        labels = [station_names.get(sid, str(sid)) for sid in passengers_by_station.index]
    
    data = passengers_by_station.tolist()
    
    # Generate colors
    colors = [
        'rgba(38, 155, 120, 0.5)',
        'rgba(38, 155, 120, 0.3)',
        'rgba(38, 155, 120, 0.2)',
        'rgba(38, 155, 120, 0.1)',
        'rgba(226, 164, 67, 0.5)',
        'rgba(226, 164, 67, 0.3)',
        'rgba(226, 164, 67, 0.2)',
        'rgba(226, 164, 67, 0.1)'
    ]
    
    return {
        'labels': labels,
        'data': data,
        'title': 'Passengers by Station',
        'type': 'doughnut',
        'backgroundColor': colors[:len(labels)],
        'borderColor': ['rgba(38, 155, 120, 1)'] * len(labels)
    }


def calculate_train_status_distribution(df: pd.DataFrame) -> Dict[str, Any]:
    """Calculate train status distribution.
    
    Args:
        df: DataFrame containing railway data with 'status' column
        
    Returns:
        Dictionary with Chart.js-ready data
    """
    if df.empty or 'status' not in df.columns:
        return {
            'labels': [],
            'data': [],
            'title': 'Train Status Distribution',
            'type': 'pie'
        }
    
    # Count records by status
    status_counts = df['status'].value_counts()
    
    # Define valid statuses and ensure consistent ordering
    valid_statuses = ['on_time', 'delayed', 'cancelled', 'early']
    
    # Reindex to include all statuses, filling with 0 for missing
    status_counts = status_counts.reindex(valid_statuses, fill_value=0)
    
    labels = [s.replace('_', ' ').title() for s in status_counts.index]
    data = status_counts.tolist()
    
    # Colors for status distribution
    colors = {
        'on_time': 'rgba(45, 155, 112, 0.5)',
        'delayed': 'rgba(38, 155, 120, 0.5)',
        'cancelled': 'rgba(220, 53, 69, 0.5)',
        'early': 'rgba(53, 162, 235, 0.5)'
    }
    
    background_colors = [colors.get(s, 'rgba(100, 100, 100, 0.5)') for s in status_counts.index]
    
    return {
        'labels': labels,
        'data': data,
        'title': 'Train Status Distribution',
        'type': 'pie',
        'backgroundColor': background_colors,
        'borderColor': ['rgba(38, 155, 120, 1)'] * len(data)
    }


def calculate_platform_distribution(df: pd.DataFrame) -> Dict[str, Any]:
    """Calculate platform distribution.
    
    Args:
        df: DataFrame containing railway data with 'platform' column
        
    Returns:
        Dictionary with Chart.js-ready data
    """
    if df.empty or 'platform' not in df.columns:
        return {
            'labels': [],
            'data': [],
            'title': 'Platform Distribution',
            'type': 'bar'
        }
    
    # Count records by platform
    platform_counts = df['platform'].value_counts().sort_index()
    
    # Get platform labels
    platform_labels = {}
    for platform_id in platform_counts.index:
        if isinstance(platform_id, (int, float)):
            platform_labels[platform_id] = 'Platform %d' % int(platform_id)
        else:
            platform_labels[platform_id] = str(platform_id)
    
    labels = [platform_labels.get(pid, str(pid)) for pid in platform_counts.index]
    data = platform_counts.tolist()
    
    # Colors
    colors = ['rgba(38, 155, 120, 0.3 + 0.1 * (i % 4))' for i in range(len(labels))]
    
    return {
        'labels': labels,
        'data': data,
        'title': 'Platform Distribution',
        'type': 'bar',
        'backgroundColor': colors,
        'borderColor': ['rgba(38, 155, 120, 1)'] * len(labels)
    }


def generate_analytics_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Generate a comprehensive analytics summary.
    
    Args:
        df: DataFrame with railway data
        
    Returns:
        Dictionary with overall analytics statistics
    """
    if df.empty:
        return {
            'total_records': 0,
            'average_delay': 0,
            'on_time_percentage': 0,
            'delayed_percentage': 0,
            'stations_count': 0,
            'platforms_count': 0,
        }
    
    # Calculate average delay (only for valid numeric values)
    average_delay = 0
    if 'delay_minutes' in df.columns:
        numeric_delays = pd.to_numeric(df['delay_minutes'], errors='coerce')
        valid_delays = numeric_delays.dropna()
        if not valid_delays.empty:
            average_delay = round(valid_delays.mean(), 2)
    
    # Calculate status percentages
    on_time_count = 0
    delayed_count = 0
    if 'status' in df.columns:
        status_counts = df['status'].value_counts()
        on_time_count = status_counts.get('on_time', 0) + status_counts.get('early', 0)
        delayed_count = status_counts.get('delayed', 0)
    
    total_records = len(df)
    
    on_time_pct = round((on_time_count / total_records * 100) if total_records > 0 else 0, 2)
    delayed_pct = round((delayed_count / total_records * 100) if total_records > 0 else 0, 2)
    
    # Count unique stations and platforms
    stations_count = df['station'].nunique() if 'station' in df.columns else 0
    platforms_count = df['platform'].nunique() if 'platform' in df.columns else 0
    
    return {
        'total_records': total_records,
        'average_delay': average_delay,
        'on_time_percentage': on_time_pct,
        'delayed_percentage': delayed_pct,
        'stations_count': stations_count,
        'platforms_count': platforms_count
    }


def get_chart_data(dataset_path: str) -> Dict[str, Any]:
    """Get all chart data for a dataset.
    
    Args:
        dataset_path: Path to the CSV dataset file
        
    Returns:
        Dictionary with all four charts' data and the analytics summary
    """
    # Load the data
    df = load_dataframe(dataset_path)
    
    if df.empty:
        return {
            'error': 'Could not load dataset',
            'summary': {
                'total_records': 0,
                'average_delay': 0,
                'on_time_percentage': 0,
                'delayed_percentage': 0,
                'stations_count': 0,
                'platforms_count': 0,
            },
            'charts': {
                'delay_by_train': {
                    'labels': [],
                    'data': [],
                    'title': 'Average Delay by Train',
                    'type': 'bar'
                },
                'passengers_by_station': {
                    'labels': [],
                    'data': [],
                    'title': 'Passengers by Station',
                    'type': 'doughnut'
                },
                'train_status_distribution': {
                    'labels': [],
                    'data': [],
                    'title': 'Train Status Distribution',
                    'type': 'pie'
                },
                'platform_distribution': {
                    'labels': [],
                    'data': [],
                    'title': 'Platform Distribution',
                    'type': 'bar'
                }
            }
        }
    
    # Generate all four charts
    delay_chart = calculate_average_delay_by_train(df)
    passengers_chart = calculate_passengers_by_station(df)
    status_chart = calculate_train_status_distribution(df)
    platform_chart = calculate_platform_distribution(df)
    
    # Generate analytics summary
    summary = generate_analytics_summary(df)
    
    return {
        'summary': summary,
        'charts': {
            'delay_by_train': delay_chart,
            'passengers_by_station': passengers_chart,
            'train_status_distribution': status_chart,
            'platform_distribution': platform_chart
        }
    }