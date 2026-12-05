"""Feature 01 — Intelligent Data Profiling tests.

These tests exercise the real profiling engine on real CSV uploads. They assert
on values that are computed from the file contents (never hard-coded metrics).
"""
from pathlib import Path

import pytest

from backend.core.config import BaseConfig
from backend.services import dataset_service, profiling_service

OUTLIER_CSV = (
    'value,label\n'
    '1,a\n'
    '2,b\n'
    '3,c\n'
    '4,d\n'
    '5,e\n'
    '100,f\n'
)


def _profile(client, dataset_id, **params):
    qs = '&'.join(f'{k}={v}' for k, v in params.items())
    url = f'/api/v1/datasets/{dataset_id}/profile' + (f'?{qs}' if qs else '')
    return client.get(url)


def _column(profile, name):
    return next(c for c in profile['column_profiles'] if c['name'] == name)


def test_profile_endpoint_returns_real_metrics(client, sample_dataset):
    response = _profile(client, sample_dataset['id'])
    assert response.status_code == 200, response.get_data(as_text=True)

    profile = response.get_json()['data']['profile']
    assert profile['rows'] == 4
    assert profile['columns'] == 9
    assert profile['total_rows'] == 4
    assert profile['sampled'] is False
    # platform + delay_minutes are the only missing cells in the fixture.
    assert profile['missing_cells'] == 2
    assert profile['missing_percentage'] == pytest.approx(5.56, abs=0.01)
    assert profile['duplicate_rows'] == 1
    assert profile['unique_rows'] == 3
    assert profile['generated_at']
    assert profile['cached'] is False
    assert len(profile['column_profiles']) == 9

    train_id = _column(profile, 'train_id')
    assert train_id['type'] == 'integer'
    assert train_id['unique'] == 3
    assert train_id['stats']['min'] == 1
    assert train_id['stats']['max'] == 3

    platform = _column(profile, 'platform')
    assert platform['missing'] == 1
    assert platform['missing_percentage'] == 25.0

    # Railway schema hints let a partly-invalid date column stay a date column.
    arrival = _column(profile, 'arrival_time')
    assert arrival['type'] == 'datetime'
    assert arrival['stats']['invalid'] == 1

    passengers = _column(profile, 'passengers')
    assert passengers['type'] == 'integer'
    # 100, 100 and 200 parse as numbers; "notanumber" is reported as invalid.
    assert passengers['stats']['mean'] == pytest.approx(133.3333, abs=0.001)
    assert passengers['stats']['median'] == 100.0
    assert passengers['stats']['invalid'] == 1

    status = _column(profile, 'status')
    assert status['type'] == 'categorical'
    assert status['top_values'][0]['count'] >= 1


def test_numeric_statistics_outliers_and_distribution(client, upload):
    dataset = upload('outliers.csv', OUTLIER_CSV.encode('utf-8'))
    response = _profile(client, dataset['id'])
    assert response.status_code == 200

    profile = response.get_json()['data']['profile']
    value = _column(profile, 'value')

    assert value['type'] == 'integer'
    assert value['stats']['count'] == 6
    assert value['stats']['min'] == 1
    assert value['stats']['max'] == 100
    assert value['stats']['mean'] == pytest.approx(19.1667, abs=0.001)
    assert value['stats']['median'] == 3.5
    assert value['stats']['q1'] == pytest.approx(2.25)
    assert value['stats']['q3'] == pytest.approx(4.75)

    assert value['outliers']['method'] == 'iqr'
    assert value['outliers']['count'] == 1
    assert 100.0 in value['outliers']['samples']
    assert value['outliers']['upper_bound'] == pytest.approx(8.5)

    assert value['distribution']['type'] == 'histogram'
    assert sum(b['count'] for b in value['distribution']['bins']) == 6
    assert profile['outlier_columns'] == ['value']
    assert any('IQR outliers' in w for w in profile['warnings'])


def test_profile_cache_and_refresh(client, sample_dataset):
    first = _profile(client, sample_dataset['id']).get_json()['data']['profile']
    assert first['cached'] is False

    second = _profile(client, sample_dataset['id']).get_json()['data']['profile']
    assert second['cached'] is True
    assert second['generated_at'] == first['generated_at']

    refreshed = _profile(client, sample_dataset['id'], refresh=1).get_json()['data']['profile']
    assert refreshed['cached'] is False


def test_profile_source_cleaned(client, sample_dataset):
    cleaned = Path(BaseConfig.PROCESSED_DIR) / f"{sample_dataset['id']}_cleaned.csv"
    cleaned.write_text(
        'train_id,train_name,station,arrival_time,departure_time,platform,'
        'delay_minutes,passengers,status\n'
        '1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n'
        '2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,2,15,150,Delayed\n',
        encoding='utf-8',
    )
    dataset_service.set_cleaned_path(sample_dataset['id'], str(cleaned), status='completed')

    response = _profile(client, sample_dataset['id'], source='cleaned')
    assert response.status_code == 200, response.get_data(as_text=True)
    profile = response.get_json()['data']['profile']
    assert profile['source'] == 'cleaned'
    assert profile['rows'] == 2
    assert profile['missing_cells'] == 0
    assert profile['duplicate_rows'] == 0


def test_profile_errors(client, sample_dataset):
    unknown = _profile(client, 'does-not-exist')
    assert unknown.status_code == 404

    invalid = _profile(client, sample_dataset['id'], source='bogus')
    assert invalid.status_code == 400

    # The fixture dataset has no cleaned output yet.
    cleaned = _profile(client, sample_dataset['id'], source='cleaned')
    assert cleaned.status_code == 404


def test_profile_persisted_and_removed_with_dataset(client, sample_dataset):
    _profile(client, sample_dataset['id'])
    from backend.core import database

    rows = database.query_all(
        'SELECT dataset_id, source FROM dataset_profiles WHERE dataset_id = ?',
        (sample_dataset['id'],),
    )
    assert len(rows) == 1
    assert rows[0]['source'] == 'original'

    deleted = client.delete(f"/api/v1/datasets/{sample_dataset['id']}")
    assert deleted.status_code == 200
    remaining = database.query_all(
        'SELECT id FROM dataset_profiles WHERE dataset_id = ?', (sample_dataset['id'],)
    )
    assert remaining == []


def test_type_detection_handles_text_and_empty_columns(client, upload):
    csv = (
        'code,note,empty_col\n'
        'A,This is a long unique free text value about trains,\n'
        'B,Another genuinely different note about railway operations,\n'
        'C,A third unique sentence that should not be categorical,\n'
    )
    dataset = upload('types.csv', csv.encode('utf-8'))
    profile = _profile(client, dataset['id']).get_json()['data']['profile']

    assert _column(profile, 'note')['type'] == 'text'
    assert _column(profile, 'empty_col')['type'] == 'empty'
    assert _column(profile, 'empty_col')['missing_percentage'] == 100.0


def test_profile_dataframe_is_pure_and_json_safe():
    import pandas as pd

    df = pd.DataFrame({'a': [1, 2, 3], 'b': ['x', 'y', None]})
    profile = profiling_service.profile_dataframe(df, 'unit-test')
    assert profile['rows'] == 3
    assert profile['columns'] == 2
    assert profile['column_profiles'][0]['stats']['mean'] == 2.0
    assert profile['column_profiles'][1]['missing'] == 1
