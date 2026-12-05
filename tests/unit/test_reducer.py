"""Unit tests for the Hadoop Streaming reducer and cleaning protocol."""
import json
import os
import subprocess
import sys
from pathlib import Path

from data_engine.mapreduce.protocols import clean_field, decode_record, encode_record

MAPREDUCE_DIR = Path(__file__).resolve().parents[2] / 'data_engine' / 'mapreduce'
MAPPER = MAPREDUCE_DIR / 'mapper.py'
REDUCER = MAPREDUCE_DIR / 'reducer.py'
HEADER = ['train_id', 'train_name', 'station', 'arrival_time', 'departure_time',
          'platform', 'delay_minutes', 'passengers', 'status']

CFG = {
    'header': HEADER,
    'numeric_columns': {'platform', 'delay_minutes', 'passengers'},
    'date_columns': {'arrival_time', 'departure_time'},
    'status_column': 'status',
    'delimiter': ',',
    'text_missing': 'Unknown',
    'numeric_missing': 'leave',
    'date_missing': 'leave',
}


def _env():
    env = dict(os.environ)
    env['RAILGUARD_HEADER'] = json.dumps(HEADER)
    env['RAILGUARD_NUMERIC_COLUMNS'] = json.dumps(['platform', 'delay_minutes', 'passengers'])
    env['RAILGUARD_DATE_COLUMNS'] = json.dumps(['arrival_time', 'departure_time'])
    env['RAILGUARD_STATUS_COLUMN'] = 'status'
    env['RAILGUARD_DELIMITER'] = ','
    return env


def test_clean_field_validates_dates_and_status():
    assert clean_field('arrival_time', 'notadate', CFG) == 'Invalid Date'
    assert clean_field('status', 'Weird', CFG) == 'Unknown'
    assert clean_field('status', 'on_time', CFG) == 'On Time'
    assert clean_field('passengers', 'notanumber', CFG) == 'Invalid'
    assert clean_field('passengers', '42', CFG) == '42'


def test_numeric_missing_zero_fills_blank():
    cfg = dict(CFG, numeric_missing='zero')
    assert clean_field('platform', '', cfg) == '0'


def test_encode_decode_roundtrip():
    fields = ['1', 'Rajdhani', 'Delhi', '2024-01-01 10:00']
    encoded = encode_record(fields)
    assert decode_record(encoded) == fields


def test_reducer_removes_duplicates_and_cleans():
    sample = (
        "train_id,train_name,station,arrival_time,departure_time,platform,"
        "delay_minutes,passengers,status\n"
        "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
        "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
        "2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,,15,20,Delayed\n"
        "3,Express,Chennai,notadate,2024-01-01 12:10,2,,200,Weird\n"
    )
    env = _env()
    mapped = subprocess.run([sys.executable, str(MAPPER)], input=sample,
                            capture_output=True, text=True, env=env, timeout=60)
    assert mapped.returncode == 0, mapped.stderr
    # Hadoop sorts by key before the reducer; emulate that here.
    sorted_lines = sorted(ln for ln in mapped.stdout.splitlines() if ln.strip())
    reduced = subprocess.run([sys.executable, str(REDUCER)], input='\n'.join(sorted_lines) + '\n',
                             capture_output=True, text=True, env=env, timeout=60)
    assert reduced.returncode == 0, reduced.stderr
    rows = [ln for ln in reduced.stdout.splitlines() if ln.strip()]
    assert len(rows) == 3  # duplicate Rajdhani collapsed
    joined = '\n'.join(rows)
    assert 'Invalid Date' in joined
    assert 'Unknown' in joined
    assert 'train_id' not in joined
