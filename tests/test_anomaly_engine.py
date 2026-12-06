"""Feature 03 — AI-powered anomaly detection tests.

The fixtures upload real CSV rows and inject known outliers, so these tests
fail if the detector ever stops deriving scores from the actual dataset.
"""
from datetime import datetime, timedelta
from pathlib import Path

from backend.services import dataset_service


def _dataset_csv(rows=60, inject=True, ghost_status=False, missing_platform=False):
    lines = [
        'train_id,train_name,station,arrival_time,departure_time,platform,'
        'delay_minutes,passengers,status'
    ]
    stations = ['Delhi', 'Mumbai', 'Chennai', 'Kolkata', 'Pune', 'Jaipur']
    statuses = ['On Time', 'Delayed', 'Early', 'Cancelled']
    base = datetime(2024, 1, 1, 10, 0)
    for i in range(rows):
        arrival = base + timedelta(minutes=i % 55)
        departure = arrival + timedelta(minutes=5)
        platform = (i % 5) + 1
        delay = (i * 3) % 20
        passengers = 100 + (i * 7) % 250
        status = statuses[i % len(statuses)]
        station = stations[i % len(stations)]
        if ghost_status and i == rows - 1:
            status = 'Ghost'
        if missing_platform and i == 2:
            platform = ''
        if inject and i == 30:
            platform = 999
            delay = 100000
            passengers = 999999
            status = 'Alien'
        lines.append(
            f'{i + 1},Train{i % 7},{station},{arrival.strftime("%Y-%m-%d %H:%M")},'
            f'{departure.strftime("%Y-%m-%d %H:%M")},{platform},{delay},{passengers},{status}'
        )
    return ('\n'.join(lines) + '\n').encode('utf-8')


def _detect(client, dataset_id, **params):
    query = '&'.join(f'{key}={value}' for key, value in params.items())
    suffix = f'?{query}' if query else ''
    return client.get(f'/api/v1/datasets/{dataset_id}/anomalies{suffix}')


def test_metadata_lists_methods_and_sensitivities(client):
    response = client.get('/api/v1/anomalies/meta')
    assert response.status_code == 200
    data = response.get_json()['data']
    assert 'hybrid' in data['methods']
    assert 'isolation_forest' in data['methods']
    assert 'statistical' in data['methods']
    assert set(data['sensitivities']) == {'low', 'medium', 'high'}
    assert data['default_method'] == 'hybrid'
    assert data['minimum_forest_rows'] == 8


def test_detector_flags_injected_outlier_with_reasons(client, upload):
    dataset = upload('anomalies.csv', _dataset_csv())
    response = _detect(client, dataset['id'])
    assert response.status_code == 200, response.get_data(as_text=True)
    result = response.get_json()['data']['anomalies']

    assert result['rows'] == 60
    assert result['analyzed_rows'] == 60
    assert result['sampled'] is False
    assert result['method_used'] == 'hybrid'
    assert result['model_available'] is True
    assert result['cached'] is False
    assert result['anomaly_count'] >= 1
    assert result['anomaly_percentage'] > 0

    injected = next(
        item for item in result['anomalies']
        if item['values']['passengers'] == '999999'
    )
    assert injected['risk_score'] >= 80
    assert injected['model_score'] is not None
    columns = {reason['column'] for reason in injected['reasons']}
    assert {'delay_minutes', 'passengers'} & columns
    assert any('extreme value' in reason['message'] for reason in injected['reasons'])
    # The rare 'Alien' status is an additional real signal.
    assert any(reason['kind'] == 'categorical' for reason in injected['reasons'])
    assert result['feature_summary']
    assert all(item['flagged'] >= 1 for item in result['feature_summary'])


def test_detector_reports_invalid_values_in_small_dataset(client, sample_dataset):
    response = _detect(client, sample_dataset['id'])
    assert response.status_code == 200, response.get_data(as_text=True)
    result = response.get_json()['data']['anomalies']
    # Four rows are below the Isolation Forest minimum, so the engine falls back honestly.
    assert result['method_used'] == 'statistical'
    assert result['model_available'] is False
    assert any('Isolation Forest was not applicable' in note for note in result['notes'])

    invalid_columns = {
        reason['column']
        for item in result['anomalies']
        for reason in item['reasons']
        if reason['kind'] == 'invalid'
    }
    assert 'passengers' in invalid_columns
    assert 'arrival_time' in invalid_columns


def test_rare_category_and_missing_value_signals(client, upload):
    dataset = upload('signals.csv', _dataset_csv(inject=False, ghost_status=True, missing_platform=True))
    response = _detect(
        client, dataset['id'], method='statistical', sensitivity='high'
    )
    assert response.status_code == 200, response.get_data(as_text=True)
    result = response.get_json()['data']['anomalies']
    assert result['method_used'] == 'statistical'

    ghost = next(
        item for item in result['anomalies'] if item['values']['status'] == 'Ghost'
    )
    assert any(reason['kind'] == 'categorical' for reason in ghost['reasons'])

    missing = next(
        item for item in result['anomalies'] if item['values']['platform'] == ''
    )
    assert any(reason['kind'] == 'missing' for reason in missing['reasons'])

    kinds = {reason['kind'] for item in result['anomalies'] for reason in item['reasons']}
    assert {'categorical', 'missing'} <= kinds


def test_results_are_cached_then_refreshed(client, upload):
    dataset = upload('cache.csv', _dataset_csv())
    first = _detect(client, dataset['id']).get_json()['data']['anomalies']
    assert first['cached'] is False

    second = _detect(client, dataset['id']).get_json()['data']['anomalies']
    assert second['cached'] is True
    assert second['evaluated_at'] == first['evaluated_at']
    assert second['anomaly_count'] == first['anomaly_count']

    refreshed = _detect(client, dataset['id'], refresh=1).get_json()['data']['anomalies']
    assert refreshed['cached'] is False
    assert refreshed['evaluated_at'] >= first['evaluated_at']

    # A different sensitivity is a different analysis, so it must not reuse the cache.
    different = _detect(
        client, dataset['id'], sensitivity='high'
    ).get_json()['data']['anomalies']
    assert different['cached'] is False
    assert different['sensitivity'] == 'high'


def test_history_is_persisted_with_real_counts(client, upload):
    dataset = upload('history.csv', _dataset_csv())
    _detect(client, dataset['id'])
    _detect(client, dataset['id'], refresh=1)

    response = client.get(f"/api/v1/datasets/{dataset['id']}/anomalies/history")
    assert response.status_code == 200
    data = response.get_json()['data']
    assert data['count'] == 2
    latest = data['runs'][0]
    assert latest['dataset_id'] == dataset['id']
    assert latest['source'] == 'original'
    assert latest['rows'] == 60
    assert latest['method'] == 'hybrid'
    assert latest['anomaly_count'] >= 1
    assert latest['created_at']

    limited = client.get(
        f"/api/v1/datasets/{dataset['id']}/anomalies/history?limit=1"
    ).get_json()['data']
    assert limited['count'] == 1
    assert client.get(
        f"/api/v1/datasets/{dataset['id']}/anomalies/history?limit=abc"
    ).status_code == 400


def test_cleaned_source_is_analysed_when_available(client, upload):
    dataset = upload('cleaned-source.csv', _dataset_csv())
    record = dataset_service.get_dataset(dataset['id'], include_quality=False)
    raw = Path(record['raw_path'])
    cleaned = raw.parent / f'{raw.stem}-cleaned{raw.suffix}'
    cleaned.write_text(
        'train_id,train_name,station,arrival_time,departure_time,platform,'
        'delay_minutes,passengers,status\n'
        '1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n',
        encoding='utf-8',
    )
    try:
        dataset_service.set_cleaned_path(dataset['id'], str(cleaned))
        response = _detect(client, dataset['id'], source='cleaned')
        assert response.status_code == 200, response.get_data(as_text=True)
        result = response.get_json()['data']['anomalies']
        assert result['source'] == 'cleaned'
        assert result['rows'] == 1
        assert result['anomaly_count'] == 0
    finally:
        cleaned.unlink(missing_ok=True)

    assert _detect(client, dataset['id'], source='cleaned').status_code == 404


def test_validation_errors_are_honest(client, upload):
    dataset = upload('validation.csv', _dataset_csv(rows=12))
    assert _detect(client, dataset['id'], source='scratch').status_code == 400
    assert _detect(client, dataset['id'], method='magic').status_code == 400
    assert _detect(client, dataset['id'], sensitivity='insane').status_code == 400
    assert _detect(client, 'does-not-exist').status_code == 404
    assert client.get('/api/v1/datasets/does-not-exist/anomalies/history').status_code == 404

    # Isolation Forest alone cannot run on a 4-row file.
    small = upload('small.csv', _dataset_csv(rows=4, inject=False))
    response = _detect(client, small['id'], method='isolation_forest')
    assert response.status_code == 400
    assert 'Isolation Forest' in response.get_json()['error']
