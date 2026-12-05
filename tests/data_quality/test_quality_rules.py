"""Data-quality rule and metric tests driven by the real fixture files."""
from pathlib import Path

import pandas as pd
import pytest

from backend.core.settings import load_config_file
from backend.services import cleaning_service, quality_service
from backend.services.dataset_service import read_csv_robust

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures'


def _analyse(name):
    df, _, _ = read_csv_robust(FIXTURES / name)
    schema = quality_service.detect_schema([str(c) for c in df.columns])
    return df, schema, quality_service.analyze_dataframe(df, schema)


def test_valid_fixture_is_perfect():
    _, schema, result = _analyse('railway_valid.csv')
    assert schema['is_railway_schema'] is True
    assert result['total_records'] == 10
    assert result['missing_values'] == 0
    assert result['duplicate_records'] == 0
    assert result['invalid_dates'] == 0
    assert result['invalid_numeric'] == 0
    assert result['invalid_categorical'] == 0
    assert result['completeness'] == 100.0
    assert result['quality_score'] == 100.0


def test_defective_fixture_reports_each_problem_class():
    _, _, result = _analyse('railway_defective.csv')
    assert result['total_records'] == 5
    assert result['duplicate_records'] == 1
    assert result['missing_values'] >= 4
    assert result['invalid_dates'] >= 1
    assert result['invalid_numeric'] >= 1
    assert result['invalid_categorical'] >= 1
    assert 0.0 <= result['quality_score'] < 100.0


def test_quality_rules_are_loaded_from_yaml():
    rules = load_config_file('quality_rules.yaml')
    assert rules, 'configs/quality_rules.yaml should be loadable'
    assert set(rules['valid_statuses']) == quality_service.VALID_STATUSES
    assert set(rules['numeric_fields']) == quality_service.NUMERIC_FIELDS
    assert set(rules['date_fields']) == quality_service.DATE_FIELDS
    assert quality_service._WEIGHTS['missing'] == 1.0


def test_quality_weights_change_the_score(monkeypatch):
    df = pd.DataFrame({'value': [1, None]})
    baseline = quality_service.analyze_dataframe(df)['quality_score']
    monkeypatch.setitem(quality_service._WEIGHTS, 'missing', 5.0)
    weighted = quality_service.analyze_dataframe(df)['quality_score']
    assert weighted < baseline


def test_detect_schema_maps_common_railway_aliases():
    schema = quality_service.detect_schema(
        ['Train No', 'Station', 'STA', 'PF', 'Delay', 'Status'])
    mapping = schema['mapping']
    assert mapping['train_id'] == 'Train No'
    assert mapping['station'] == 'Station'
    assert mapping['arrival_time'] == 'STA'
    assert mapping['platform'] == 'PF'
    assert mapping['delay_minutes'] == 'Delay'
    assert mapping['status'] == 'Status'
    assert schema['is_railway_schema'] is True


def test_empty_dataframe_is_safe():
    result = quality_service.analyze_dataframe(pd.DataFrame())
    assert result['total_records'] == 0
    assert result['total_cells'] == 0
    assert result['completeness'] == 100.0
    assert result['quality_score'] == 100.0


def test_cleaning_defaults_match_processing_config():
    config = load_config_file('processing.yaml')['cleaning_defaults']
    for key, value in config.items():
        assert cleaning_service.DEFAULT_CONFIG[key] == value
