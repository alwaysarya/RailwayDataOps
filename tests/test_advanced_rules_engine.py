"""Feature 02 — Advanced Data Quality Rules Engine tests.

The assertions below are derived from the real sample CSV uploaded by the
fixtures, so they fail if the engine stops computing genuine violations.
"""
import shutil
from pathlib import Path

import pytest

from backend.services import dataset_service


def _evaluate(client, dataset_id, **params):
    qs = '&'.join(f'{k}={v}' for k, v in params.items())
    url = f'/api/v1/datasets/{dataset_id}/rules/evaluation' + (f'?{qs}' if qs else '')
    return client.get(url)


def _results(evaluation):
    return {result['rule_key'] or result['name']: result for result in evaluation['results']}


def _create_rule(client, **overrides):
    payload = {
        'name': 'Custom station rule',
        'description': 'Only Delhi is allowed in this test.',
        'dimension': 'validity',
        'rule_type': 'allowed_values',
        'column_name': 'station',
        'params': {'values': ['Delhi'], 'case_insensitive': True},
        'severity': 'high',
        'max_violation_percentage': 0,
        'enabled': True,
    }
    payload.update(overrides)
    response = client.post('/api/v1/rules', json=payload)
    return response


def test_builtin_rules_are_seeded_with_metadata(client):
    response = client.get('/api/v1/rules')
    assert response.status_code == 200
    data = response.get_json()['data']
    keys = {rule['rule_key'] for rule in data['rules']}
    assert data['count'] >= 10
    assert {'builtin.row_count', 'builtin.required_columns', 'builtin.duplicate_rows'} <= keys
    assert 'builtin.valid_status' in keys
    assert 'builtin.not_null.station' in keys
    assert all(rule['builtin'] for rule in data['rules'])

    meta = client.get('/api/v1/rules/meta').get_json()['data']
    assert 'completeness' in meta['dimensions']
    assert 'not_null' in meta['rule_types']
    assert 'comparison' in meta['rule_types']


def test_evaluation_computes_real_violations(client, sample_dataset):
    response = _evaluate(client, sample_dataset['id'])
    assert response.status_code == 200, response.get_data(as_text=True)
    evaluation = response.get_json()['data']['evaluation']

    assert evaluation['rows'] == 4
    assert evaluation['columns'] == 9
    assert evaluation['cached'] is False
    assert evaluation['rules_total'] >= 10
    assert evaluation['rules_failed'] >= 3
    assert evaluation['overall_score'] is not None
    assert 0 < evaluation['overall_score'] < 100

    results = _results(evaluation)
    assert results['builtin.duplicate_rows']['violations'] == 1
    assert results['builtin.duplicate_rows']['status'] == 'fail'

    # 'Weird' is not one of the configured status values.
    status = results['builtin.valid_status']
    assert status['violations'] == 1
    assert status['status'] == 'fail'

    # platform is missing in one row but every present value is valid.
    platform = results['builtin.numeric.platform']
    assert platform['violations'] == 0
    assert platform['status'] == 'pass'

    # delay_minutes has one missing row and no invalid values.
    delay = results['builtin.numeric.delay_minutes']
    assert delay['total'] == 3
    assert delay['violations'] == 0
    assert delay['status'] == 'pass'

    # 'notanumber' is the only invalid passenger count among the three present.
    passengers = results['builtin.numeric.passengers']
    assert passengers['total'] == 4
    assert passengers['violations'] == 1

    arrival = results['builtin.valid_date.arrival_time']
    assert arrival['violations'] == 1

    departure = results['builtin.valid_date.departure_time']
    assert departure['violations'] == 0

    comparison = results['builtin.departure_after_arrival']
    assert comparison['status'] == 'pass'
    assert comparison['target'] == 'table'

    # Dimension scores are derived from the results, not hard-coded.
    assert evaluation['dimensions']['uniqueness']['failed'] == 1
    assert evaluation['dimensions']['completeness']['rules'] >= 3
    assert evaluation['top_failures']


def test_evaluation_is_cached_and_refresh_forces_recompute(client, sample_dataset):
    first = _evaluate(client, sample_dataset['id']).get_json()['data']['evaluation']
    assert first['cached'] is False

    second = _evaluate(client, sample_dataset['id']).get_json()['data']['evaluation']
    assert second['cached'] is True
    assert second['evaluated_at'] == first['evaluated_at']
    assert second['overall_score'] == first['overall_score']

    refreshed = _evaluate(client, sample_dataset['id'], refresh=1).get_json()['data']['evaluation']
    assert refreshed['cached'] is False
    assert refreshed['evaluated_at'] >= first['evaluated_at']


def test_custom_rule_crud_changes_evaluation(client, sample_dataset):
    created = _create_rule(client)
    assert created.status_code == 201, created.get_data(as_text=True)
    rule = created.get_json()['data']['rule']
    assert rule['builtin'] is False
    assert rule['column_name'] == 'station'
    assert rule['params']['values'] == ['Delhi']

    evaluation = _evaluate(client, sample_dataset['id']).get_json()['data']['evaluation']
    result = _results(evaluation)[rule['rule_key']]
    # Delhi, Delhi are allowed; Mumbai and Chennai are not.
    assert result['total'] == 4
    assert result['violations'] == 2
    assert result['status'] == 'fail'
    assert result['threshold'] == 0

    updated = client.put(
        f"/api/v1/rules/{rule['id']}", json={'max_violation_percentage': 60}
    )
    assert updated.status_code == 200
    assert updated.get_json()['data']['rule']['max_violation_percentage'] == 60

    evaluation = _evaluate(client, sample_dataset['id'], refresh=1).get_json()['data']['evaluation']
    result = _results(evaluation)[rule['rule_key']]
    assert result['status'] == 'pass'  # 50% is within the 60% tolerance

    disabled = client.put(f"/api/v1/rules/{rule['id']}", json={'enabled': False})
    assert disabled.status_code == 200
    evaluation = _evaluate(client, sample_dataset['id'], refresh=1).get_json()['data']['evaluation']
    assert rule['rule_key'] not in _results(evaluation)

    removed = client.delete(f"/api/v1/rules/{rule['id']}")
    assert removed.status_code == 200
    assert client.get(f"/api/v1/rules/{rule['id']}").status_code == 404


def test_rule_validation_errors_are_reported(client):
    assert _create_rule(client, name='').status_code == 400
    assert _create_rule(client, dimension='not-a-dimension').status_code == 400
    assert _create_rule(client, severity='urgent').status_code == 400
    assert _create_rule(client, max_violation_percentage=150).status_code == 400
    assert _create_rule(
        client, rule_type='regex', column_name='status', params={'pattern': '('}
    ).status_code == 400
    assert _create_rule(
        client, rule_type='numeric', column_name='platform',
        params={'min': 10, 'max': 5},
    ).status_code == 400
    assert _create_rule(
        client, rule_type='comparison', column_name=None,
        params={'left': 'a', 'right': 'b', 'operator': '~'},
    ).status_code == 400

    rules = client.get('/api/v1/rules').get_json()['data']['rules']
    builtin = next(rule for rule in rules if rule['builtin'])
    # Built-in rules may be tuned but not deleted or structurally changed.
    assert client.delete(f"/api/v1/rules/{builtin['id']}").status_code == 400
    assert client.put(
        f"/api/v1/rules/{builtin['id']}", json={'rule_type': 'unique'}
    ).status_code == 400
    assert client.get('/api/v1/rules/does-not-exist').status_code == 404
    assert _evaluate(client, 'does-not-exist').status_code == 404


def test_missing_column_is_skipped_not_failed(client, sample_dataset):
    created = _create_rule(
        client,
        name='Column that is absent',
        rule_type='not_null',
        column_name='not_a_real_column',
    )
    assert created.status_code == 201
    rule = created.get_json()['data']['rule']

    evaluation = _evaluate(client, sample_dataset['id']).get_json()['data']['evaluation']
    result = _results(evaluation)[rule['rule_key']]
    assert result['status'] == 'skipped'
    assert result['score'] is None
    assert evaluation['rules_skipped'] >= 1


def test_evaluation_history_is_persisted(client, sample_dataset):
    _evaluate(client, sample_dataset['id'])
    _evaluate(client, sample_dataset['id'], refresh=1)

    response = client.get(f"/api/v1/datasets/{sample_dataset['id']}/rules/history")
    assert response.status_code == 200
    data = response.get_json()['data']
    assert data['count'] == 2
    latest = data['evaluations'][0]
    assert latest['dataset_id'] == sample_dataset['id']
    assert latest['source'] == 'original'
    assert latest['rows'] == 4
    assert latest['rules_total'] >= 10
    assert latest['overall_score'] is not None

    limited = client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/rules/history?limit=1"
    ).get_json()['data']
    assert limited['count'] == 1
    assert client.get(
        f"/api/v1/datasets/{sample_dataset['id']}/rules/history?limit=abc"
    ).status_code == 400


def test_cleaned_source_is_evaluated_when_available(client, sample_dataset):
    dataset = dataset_service.get_dataset(sample_dataset['id'], include_quality=False)
    raw = Path(dataset['raw_path'])
    cleaned = raw.parent / f"{raw.stem}-cleaned{raw.suffix}"
    cleaned.write_text(
        'train_id,train_name,station,arrival_time,departure_time,platform,'
        'delay_minutes,passengers,status\n'
        '1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n',
        encoding='utf-8',
    )
    try:
        dataset_service.set_cleaned_path(sample_dataset['id'], str(cleaned))
        response = _evaluate(client, sample_dataset['id'], source='cleaned')
        assert response.status_code == 200, response.get_data(as_text=True)
        evaluation = response.get_json()['data']['evaluation']
        assert evaluation['source'] == 'cleaned'
        assert evaluation['rows'] == 1
        results = _results(evaluation)
        assert results['builtin.duplicate_rows']['violations'] == 0
        assert results['builtin.valid_status']['violations'] == 0
    finally:
        cleaned.unlink(missing_ok=True)

    # Without cleaned data the endpoint must refuse honestly.
    assert _evaluate(client, sample_dataset['id'], source='cleaned').status_code == 404


def test_invalid_source_is_rejected(client, sample_dataset):
    assert _evaluate(client, sample_dataset['id'], source='scratch').status_code == 400


def test_rule_parameters_are_persisted_and_typed(client):
    response = _create_rule(
        client,
        name='Platform range',
        rule_type='numeric',
        column_name='platform',
        params={'min': '1', 'max': '20', 'allow_negative': 'false'},
        severity='critical',
        max_violation_percentage=5,
    )
    assert response.status_code == 201
    rule = response.get_json()['data']['rule']
    assert rule['params']['min'] == 1
    assert rule['params']['max'] == 20
    assert rule['params']['allow_negative'] is False
    assert rule['severity'] == 'critical'
    assert rule['max_violation_percentage'] == 5

    fetched = client.get(f"/api/v1/rules/{rule['id']}").get_json()['data']['rule']
    assert fetched['params'] == rule['params']
