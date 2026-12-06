"""Spreadsheet formula-injection tests (M2 / Category 11.2)."""
from pathlib import Path

import pytest

from backend.core.config import BaseConfig
from backend.core.csv_safety import (
    safe_download_name,
    sanitize_spreadsheet_row,
    sanitize_spreadsheet_value,
)


@pytest.mark.parametrize('value', ['=1+1', '+1', '-1', '@SUM(A1)', '\tcmd', '\rcmd'])
def test_formula_values_are_prefixed(value):
    assert sanitize_spreadsheet_value(value) == "'" + value


@pytest.mark.parametrize('value', ['normal', '123', '', None, 42, 3.5])
def test_safe_values_are_unchanged(value):
    assert sanitize_spreadsheet_value(value) == value


def test_row_sanitises_every_cell():
    row = sanitize_spreadsheet_row(['=cmd', 'safe', '@x', 7])
    assert row == ["'=cmd", 'safe', "'@x", 7]


def test_safe_download_name_removes_header_breakouts():
    name = safe_download_name('a"b\r\nX-Injected: 1.csv')
    assert '\r' not in name and '\n' not in name and '"' not in name
    assert name.endswith('.csv')


def _upload(client, content, filename):
    import io
    return client.post(
        '/api/v1/uploads',
        data={'file': (io.BytesIO(content), filename)},
        content_type='multipart/form-data',
    )


def test_report_csv_neutralises_user_controlled_dataset_name(client):
    created = _upload(client, b'id,name\n1,Delhi\n', '=cmd.csv')
    assert created.status_code == 201
    dataset_id = created.get_json()['data']['dataset']['id']

    report = client.post(
        '/api/v1/reports',
        json={'dataset_id': dataset_id, 'format': 'csv'},
    )
    assert report.status_code == 201
    report_id = report.get_json()['data']['report']['id']

    download = client.get(f'/api/v1/reports/{report_id}/download')
    assert download.status_code == 200
    text = download.get_data(as_text=True)
    assert "'=cmd" in text
    # The prefix must be present so a spreadsheet treats it as text.
    assert '\nDataset Name,=cmd\n' not in text


def test_lineage_csv_neutralises_filename_in_description(client):
    created = _upload(client, b'id,name\n1,Delhi\n', '=cmd.csv')
    assert created.status_code == 201
    dataset_id = created.get_json()['data']['dataset']['id']

    response = client.get(
        f'/api/v1/datasets/{dataset_id}/lineage/export', query_string={'format': 'csv'}
    )
    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert "'=cmd.csv" in text


def test_cleaned_download_is_safe_but_stored_file_is_untouched(client, wait_for_job):
    created = _upload(client, b'id,name\n1,=1+1\n2,ok\n', 'formula.csv')
    assert created.status_code == 201
    dataset_id = created.get_json()['data']['dataset']['id']

    started = client.post('/api/v1/jobs', json={'dataset_id': dataset_id, 'mode': 'local'})
    assert started.status_code == 201
    job_id = started.get_json()['data']['job']['id']
    job = wait_for_job(job_id)
    assert job['status'] == 'completed'

    # Server-side data products keep the original value for analysis.
    cleaned_files = list(Path(BaseConfig.PROCESSED_DIR).glob('*_cleaned.csv'))
    assert cleaned_files
    stored = cleaned_files[0].read_text(encoding='utf-8')
    assert '=1+1' in stored
    assert "'=1+1" not in stored

    download = client.get(f'/api/v1/datasets/{dataset_id}/download/cleaned')
    assert download.status_code == 200
    body = download.get_data(as_text=True)
    assert "'=1+1" in body

    job_download = client.get(f'/api/v1/jobs/{job_id}/output')
    assert job_download.status_code == 200
    assert "'=1+1" in job_download.get_data(as_text=True)
