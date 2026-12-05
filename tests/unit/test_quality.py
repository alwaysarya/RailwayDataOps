"""Unit tests for schema detection and quality analysis."""
import io

import pandas as pd

from backend.services.quality_service import analyze_dataframe, detect_schema

SAMPLE_CSV = (
    "train_id,train_name,station,arrival_time,departure_time,platform,"
    "delay_minutes,passengers,status\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,,15,notanumber,Delayed\n"
    "3,Express,Chennai,notadate,2024-01-01 12:10,2,,200,Weird\n"
)


def _sample_df():
    return pd.read_csv(io.StringIO(SAMPLE_CSV), dtype=str, keep_default_na=False)


def test_detect_schema_maps_common_aliases():
    schema = detect_schema(['Train No', 'Station Name', 'PS', 'Delay', 'Status'])
    # 'PS' is not an alias, but the others should map.
    assert schema['mapping']['train_id'] == 'Train No'
    assert schema['mapping']['station'] == 'Station Name'
    assert schema['mapping']['delay_minutes'] == 'Delay'
    assert schema['mapping']['status'] == 'Status'
    assert 'PS' in schema['unrecognized']
    assert schema['is_railway_schema'] is True


def test_detect_schema_reports_unmapped_columns():
    schema = detect_schema(['train_id', 'station', 'weather_notes'])
    assert schema['mapping']['train_id'] == 'train_id'
    assert schema['unrecognized'] == ['weather_notes']
    assert 'weather_notes' not in schema['numeric_columns']


def test_analyze_dataframe_counts_real_problems():
    df = _sample_df()
    quality = analyze_dataframe(df)
    assert quality['total_records'] == 3
    assert quality['total_columns'] == 9
    assert quality['duplicate_records'] == 1
    assert quality['missing_values'] >= 2          # blank platform + blank delay
    assert quality['invalid_dates'] == 1           # 'notadate'
    assert quality['invalid_numeric'] == 1         # 'notanumber' passengers
    assert quality['invalid_categorical'] == 1     # 'Weird' status
    assert 0 <= quality['quality_score'] <= 100
    assert 0 <= quality['completeness'] <= 100


def test_completeness_matches_missing_cells():
    df = _sample_df()
    quality = analyze_dataframe(df)
    total_cells = quality['total_records'] * quality['total_columns']
    expected = round((total_cells - quality['missing_values']) / total_cells * 100, 2)
    assert quality['completeness'] == expected


def test_clean_dataframe_has_no_problems():
    df = pd.DataFrame({
        'train_id': ['1', '2'],
        'train_name': ['A', 'B'],
        'station': ['X', 'Y'],
        'arrival_time': ['2024-01-01 10:00', '2024-01-01 11:00'],
        'departure_time': ['2024-01-01 10:05', '2024-01-01 11:05'],
        'platform': ['1', '2'],
        'delay_minutes': ['0', '5'],
        'passengers': ['100', '200'],
        'status': ['On Time', 'Delayed'],
    })
    quality = analyze_dataframe(df)
    assert quality['missing_values'] == 0
    assert quality['duplicate_records'] == 0
    assert quality['invalid_dates'] == 0
    assert quality['invalid_numeric'] == 0
    assert quality['invalid_categorical'] == 0
    assert quality['quality_score'] == 100.0
