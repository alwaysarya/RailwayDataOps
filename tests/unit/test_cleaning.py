"""Unit tests for the cleaning engine."""
import io

import pandas as pd

from backend.services.cleaning_service import DEFAULT_CONFIG, clean_dataframe

SAMPLE_CSV = (
    "train_id,train_name,station,arrival_time,departure_time,platform,"
    "delay_minutes,passengers,status\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,,15,notanumber,Delayed\n"
    "3,Express,Chennai,notadate,2024-01-01 12:10,2,,200,Weird\n"
)


def _df():
    return pd.read_csv(io.StringIO(SAMPLE_CSV), dtype=str, keep_default_na=False)


def test_clean_dataframe_deduplicates_and_quarantines():
    cleaned, quarantine, summary = clean_dataframe(_df())
    assert summary['original_records'] == 4
    assert summary['duplicates_removed'] == 1
    assert summary['cleaned_records'] == 3
    assert summary['quarantined_records'] == 2
    assert summary['invalid_dates'] == 1
    assert summary['invalid_numeric'] == 1
    assert summary['invalid_categorical'] == 1
    assert len(quarantine) == 2
    assert summary['operations_applied']
    assert summary['quality_after']['total_records'] == 3


def test_remove_invalid_policy_drops_quarantined_rows():
    cleaned, quarantine, summary = clean_dataframe(_df(), config={'invalid_policy': 'remove'})
    assert summary['quarantined_records'] == 2
    assert summary['cleaned_records'] == 1
    assert len(cleaned) == 1


def test_invalid_values_are_marked_when_policy_is_mark():
    cleaned, _, _ = clean_dataframe(_df(), config={'invalid_policy': 'mark'})
    arrival = cleaned['arrival_time'].tolist()
    status = cleaned['status'].tolist()
    assert 'Invalid Date' in arrival
    assert 'Unknown' in status


def test_numeric_missing_zero_fills_blank_values():
    cleaned, _, _ = clean_dataframe(_df(), config={'numeric_missing': 'zero'})
    assert (cleaned['delay_minutes'] == '0').any()


def test_whitespace_is_normalised():
    df = _df()
    df.loc[0, 'train_name'] = '  Rajdhani   Express '
    cleaned, _, _ = clean_dataframe(df, config={'remove_duplicates': False})
    assert cleaned.loc[0, 'train_name'] == 'Rajdhani Express'


def test_default_config_is_used_without_mutation():
    before = dict(DEFAULT_CONFIG)
    clean_dataframe(_df())
    assert DEFAULT_CONFIG == before
