"""Coarse performance guards to catch accidental quadratic behaviour."""
import csv
import io
import time

import pandas as pd

from backend.services import job_service, quality_service


def _frame(rows=5000):
    stations = ['Delhi', 'Mumbai', 'Chennai', 'Pune', 'Kolkata']
    return pd.DataFrame({
        'train_id': [str(i) for i in range(rows)],
        'station': [stations[i % len(stations)] for i in range(rows)],
        'arrival_time': ['2024-01-01 10:00'] * rows,
        'departure_time': ['2024-01-01 10:05'] * rows,
        'platform': [i % 12 for i in range(rows)],
        'delay_minutes': [i % 30 for i in range(rows)],
        'passengers': [100 + (i % 500) for i in range(rows)],
        'status': ['On Time'] * rows,
    })


def test_quality_analysis_is_linear_enough():
    df = _frame(5000)
    start = time.perf_counter()
    result = quality_service.analyze_dataframe(df)
    elapsed = time.perf_counter() - start
    assert result['total_records'] == 5000
    assert elapsed < 5.0, f'analyze_dataframe took {elapsed:.2f}s'


def test_schema_detection_is_fast():
    columns = [str(c) for c in _frame(1).columns]
    start = time.perf_counter()
    schema = quality_service.detect_schema(columns)
    elapsed = time.perf_counter() - start
    assert schema['is_railway_schema'] is True
    assert elapsed < 1.0, f'detect_schema took {elapsed:.2f}s'


def _csv_bytes(rows=2000):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(['train_id', 'station', 'arrival_time', 'departure_time',
                     'platform', 'delay_minutes', 'passengers', 'status'])
    stations = ['Delhi', 'Mumbai', 'Chennai', 'Pune', 'Kolkata']
    for i in range(rows):
        writer.writerow([i, stations[i % len(stations)], '2024-01-01 10:00',
                         '2024-01-01 10:05', i % 12, i % 30,
                         100 + (i % 500), 'On Time'])
    return buffer.getvalue().encode('utf-8')


def test_upload_and_local_clean_throughput(client):
    start = time.perf_counter()
    response = client.post(
        '/api/v1/uploads',
        data={'file': (io.BytesIO(_csv_bytes(2000)), 'throughput.csv')},
        content_type='multipart/form-data',
    )
    upload_elapsed = time.perf_counter() - start
    assert response.status_code == 201
    dataset = response.get_json()['data']['dataset']

    start = time.perf_counter()
    job = job_service.create_job(dataset['id'], mode='local', background=False)
    clean_elapsed = time.perf_counter() - start

    assert job['status'] == 'completed'
    assert job['summary']['cleaned_records'] == 2000
    assert upload_elapsed < 10.0, f'upload took {upload_elapsed:.2f}s'
    assert clean_elapsed < 10.0, f'cleaning took {clean_elapsed:.2f}s'
