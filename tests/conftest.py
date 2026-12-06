"""Shared pytest fixtures.

The environment is redirected to a throwaway directory *before* any backend
module is imported, so tests never touch the real database or storage folders.
"""
import os
import tempfile
import time
from pathlib import Path

_TEST_TMP = Path(tempfile.mkdtemp(prefix='railguard-test-'))
os.environ['DATABASE_PATH'] = str(_TEST_TMP / 'db' / 'test.db')
os.environ['UPLOAD_FOLDER'] = str(_TEST_TMP / 'raw')
os.environ['PROCESSED_FOLDER'] = str(_TEST_TMP / 'processed')
os.environ['QUARANTINE_FOLDER'] = str(_TEST_TMP / 'quarantine')
os.environ['OUTPUT_FOLDER'] = str(_TEST_TMP / 'reports')

import pytest  # noqa: E402

from backend.app.factory import create_app  # noqa: E402
from backend.core import database  # noqa: E402
from backend.core.config import BaseConfig  # noqa: E402

SAMPLE_CSV = (
    "train_id,train_name,station,arrival_time,departure_time,platform,"
    "delay_minutes,passengers,status\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,,15,notanumber,Delayed\n"
    "3,Express,Chennai,notadate,2024-01-01 12:10,2,,200,Weird\n"
)


@pytest.fixture(scope='session')
def app():
    BaseConfig.ensure_dirs()
    database.init_db()
    application = create_app('testing')
    application.config.update(TESTING=True)
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def clean_state(app):
    """Give every test an empty database and empty storage directories."""
    for table in ('anomaly_runs', 'rule_evaluations', 'dataset_profiles', 'reports', 'jobs', 'datasets'):
        try:
            database.execute(f'DELETE FROM {table}')
        except Exception:  # noqa: BLE001
            pass
    try:
        database.execute('DELETE FROM quality_rules WHERE builtin = 0')
    except Exception:  # noqa: BLE001
        pass
    for directory in (BaseConfig.UPLOAD_DIR, BaseConfig.PROCESSED_DIR,
                      BaseConfig.QUARANTINE_DIR, BaseConfig.OUTPUT_DIR):
        if Path(directory).exists():
            for item in Path(directory).glob('*'):
                if item.is_file():
                    try:
                        item.unlink()
                    except OSError:
                        pass
    yield


@pytest.fixture()
def sample_csv_bytes():
    return SAMPLE_CSV.encode('utf-8')


@pytest.fixture()
def upload(client, sample_csv_bytes):
    """Return a callable that uploads CSV content and returns the dataset dict."""
    import io

    def _upload(filename='sample.csv', content=None):
        content = content if content is not None else sample_csv_bytes
        response = client.post(
            '/api/v1/uploads',
            data={'file': (io.BytesIO(content), filename)},
            content_type='multipart/form-data',
        )
        assert response.status_code == 201, response.get_data(as_text=True)
        return response.get_json()['data']['dataset']

    return _upload


@pytest.fixture()
def sample_dataset(upload):
    return upload('sample.csv')


@pytest.fixture()
def wait_for_job():
    """Poll a job until it reaches a terminal state."""
    from backend.services import job_service

    def _wait(job_id, timeout=30.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            job = job_service.get_job(job_id)
            if job['status'] in ('completed', 'failed', 'cancelled'):
                return job
            time.sleep(0.1)
        return job_service.get_job(job_id)

    return _wait
