"""Limit/offset pagination for list endpoints."""


def _names(payload):
    return [item['name'] for item in payload['datasets']]


def test_dataset_pagination_returns_disjoint_pages(client, upload):
    for name in ('alpha.csv', 'bravo.csv', 'charlie.csv'):
        upload(name)

    first = client.get('/api/v1/datasets?limit=2&offset=0').get_json()['data']
    second = client.get('/api/v1/datasets?limit=2&offset=2').get_json()['data']

    assert first['count'] == 2
    assert second['count'] == 1
    assert set(_names(first)).isdisjoint(_names(second))
    assert len(_names(first) + _names(second)) == 3


def test_pagination_bounds_are_safe(client, upload):
    upload('alpha.csv')
    # Over-large limits are clamped, negative offsets are treated as zero.
    payload = client.get('/api/v1/datasets?limit=100000&offset=-5').get_json()['data']
    assert payload['count'] == 1

    jobs = client.get('/api/v1/jobs?limit=100000&offset=-1').get_json()['data']
    assert jobs['count'] == 0

    reports = client.get('/api/v1/reports?limit=100000&offset=-1').get_json()['data']
    assert reports['count'] == 0
