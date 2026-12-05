"""Unit tests for the Hadoop Streaming mapper."""
import json
import os
import subprocess
import sys
from pathlib import Path

from data_engine.mapreduce.mapper import map_line

MAPPER = Path(__file__).resolve().parents[2] / 'data_engine' / 'mapreduce' / 'mapper.py'
HEADER = ['train_id', 'train_name', 'station', 'arrival_time', 'departure_time',
          'platform', 'delay_minutes', 'passengers', 'status']
SAMPLE = (
    "train_id,train_name,station,arrival_time,departure_time,platform,"
    "delay_minutes,passengers,status\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time\n"
    "2,Shatabdi,Mumbai,2024-01-01 11:00,2024-01-01 11:10,,15,20,Delayed\n"
)


def test_header_line_is_skipped():
    line = ','.join(HEADER)
    assert map_line(line, HEADER) is None


def test_data_line_emits_key_and_value():
    out = map_line('1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time', HEADER)
    assert out is not None
    key, value = out.split('\t', 1)
    assert key == value
    assert key.count('\x1f') == len(HEADER) - 1


def test_identical_records_produce_identical_keys():
    line = '1,Rajdhani,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time'
    assert map_line(line, HEADER).split('\t')[0] == map_line(line, HEADER).split('\t')[0]


def test_whitespace_is_normalised_in_key():
    out = map_line('  1 ,  Rajdhani  ,Delhi,2024-01-01 10:00,2024-01-01 10:05,1,0,100,On Time', HEADER)
    key = out.split('\t')[0]
    assert key.startswith('1\x1fRajdhani\x1fDelhi')


def test_blank_lines_are_skipped():
    assert map_line('   ', HEADER) is None
    assert map_line('', HEADER) is None


def test_hadoop_cmdenv_payload_is_space_free_and_skips_header():
    from data_engine.mapreduce.job_config import build_cmdenv

    schema = {
        'numeric_columns': ['platform', 'delay_minutes', 'passengers'],
        'date_columns': ['arrival_time', 'departure_time'],
        'status_column': 'status',
    }
    env = dict(os.environ)
    env.update(build_cmdenv(HEADER, schema, {}))
    assert ' ' not in env['RAILGUARD_CONFIG_B64']
    result = subprocess.run(
        [sys.executable, str(MAPPER)],
        input=SAMPLE, capture_output=True, text=True, env=env, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    lines = [ln for ln in result.stdout.splitlines() if ln.strip()]
    assert len(lines) == 3
    assert 'train_id' not in result.stdout


def test_mapper_subprocess_end_to_end():
    env = dict(os.environ)
    env['RAILGUARD_HEADER'] = json.dumps(HEADER)
    env['RAILGUARD_DELIMITER'] = ','
    result = subprocess.run(
        [sys.executable, str(MAPPER)],
        input=SAMPLE, capture_output=True, text=True, env=env, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    lines = [ln for ln in result.stdout.splitlines() if ln.strip()]
    assert len(lines) == 3  # duplicate preserved here; dedup happens in reducer
    for line in lines:
        assert '\t' in line
        key, value = line.split('\t', 1)
        assert key == value
    assert 'train_id' not in result.stdout
