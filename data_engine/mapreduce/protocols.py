"""Shared protocol + cleaning rules for the RailGuard Hadoop Streaming job.

The Mapper emits a composite key derived from the *normalised full record*, so
that identical records always hash to the same reducer (giving correct global
de-duplication regardless of the number of reducers). The value carried with the
key is the same record encoded with the unit-separator character. The Reducer
applies per-field cleaning and emits plain CSV rows (no Hadoop protocol
artifacts).

Configuration is passed to the streaming tasks through ``-cmdenv`` variables,
read here via :func:`load_config`.
"""
import base64
import json
import os
import re
from datetime import datetime
from typing import Any, Dict, List

US = '\x1f'  # unit separator between fields inside the composite key/value
VALID_STATUSES = {'on time', 'on_time', 'ontime', 'delayed', 'cancelled',
                  'canceled', 'early', 'departed', 'arrived', 'running'}
MISSING_MARKERS = {'', 'nan', 'none', 'null', 'na', 'n/a', '?', 'unknown'}

STATUS_DISPLAY = {
    'on time': 'On Time', 'on_time': 'On Time', 'ontime': 'On Time',
    'delayed': 'Delayed', 'cancelled': 'Cancelled', 'canceled': 'Cancelled',
    'early': 'Early', 'departed': 'Departed', 'arrived': 'Arrived',
    'running': 'Running',
}

DATE_REGEXES = [
    re.compile(r'^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?$'),
    re.compile(r'^\d{2}:\d{2}(:\d{2})?$'),
    re.compile(r'^\d{2}/\d{2}/\d{4}( \d{2}:\d{2}(:\d{2})?)?$'),
]


def _json_env(key: str, default):
    raw = os.environ.get(key)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


def _base_config() -> Dict[str, Any]:
    """Decode the single base64 JSON token passed through ``-cmdenv``.

    ``stream.addenvironment`` separates assignments with spaces, so the whole
    configuration travels as one space-free token. Individual ``RAILGUARD_*``
    variables remain supported for direct/standalone runs and tests.
    """
    raw = os.environ.get('RAILGUARD_CONFIG_B64')
    if not raw:
        return {}
    try:
        padding = '=' * (-len(raw) % 4)
        decoded = base64.urlsafe_b64decode(raw + padding).decode('utf-8')
        value = json.loads(decoded)
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError, UnicodeDecodeError):
        return {}


def load_config() -> Dict[str, Any]:
    base = _base_config()
    return {
        'header': _json_env('RAILGUARD_HEADER', base.get('header') or []),
        'numeric_columns': set(_json_env('RAILGUARD_NUMERIC_COLUMNS',
                                         base.get('numeric_columns') or [])),
        'date_columns': set(_json_env('RAILGUARD_DATE_COLUMNS',
                                      base.get('date_columns') or [])),
        'status_column': os.environ.get('RAILGUARD_STATUS_COLUMN',
                                        base.get('status_column') or ''),
        'delimiter': os.environ.get('RAILGUARD_DELIMITER',
                                    base.get('delimiter') or ','),
        'text_missing': os.environ.get('RAILGUARD_TEXT_MISSING',
                                       base.get('text_missing') or 'Unknown'),
        'numeric_missing': os.environ.get('RAILGUARD_NUMERIC_MISSING',
                                          base.get('numeric_missing') or 'leave'),
        'date_missing': os.environ.get('RAILGUARD_DATE_MISSING',
                                       base.get('date_missing') or 'leave'),
    }


def normalise(value: Any) -> str:
    if value is None:
        return ''
    return ' '.join(str(value).split())


def is_missing(value: str) -> bool:
    return value.strip().lower() in MISSING_MARKERS


def valid_date(value: str) -> bool:
    v = value.strip()
    if not any(rx.match(v) for rx in DATE_REGEXES):
        return False
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d',
                '%H:%M:%S', '%H:%M', '%d/%m/%Y %H:%M', '%d/%m/%Y'):
        try:
            datetime.strptime(v, fmt)
            return True
        except ValueError:
            continue
    return False


def is_number(value: str) -> bool:
    try:
        float(value)
        return True
    except (ValueError, TypeError):
        return False


def clean_field(name: str, value: str, cfg: Dict[str, Any]) -> str:
    value = normalise(value)
    if is_missing(value):
        if name in cfg['numeric_columns']:
            strategy = cfg['numeric_missing']
            if strategy == 'leave':
                return ''
            if strategy == 'zero':
                return '0'
            if strategy in ('median', 'mean'):
                return ''
            return strategy
        if name in cfg['date_columns']:
            return '' if cfg['date_missing'] == 'leave' else cfg['date_missing']
        return '' if cfg['text_missing'] == 'leave' else cfg['text_missing']
    if name in cfg['date_columns'] and not valid_date(value):
        return 'Invalid Date'
    if name in cfg['numeric_columns'] and not is_number(value):
        return 'Invalid'
    if name == cfg['status_column']:
        key = value.strip().lower().replace('_', ' ')
        if key in VALID_STATUSES:
            return STATUS_DISPLAY.get(key, value)
        return 'Unknown'
    return value


def encode_record(fields: List[str]) -> str:
    safe = [f.replace('\t', ' ').replace('\n', ' ').replace(US, ' ') for f in fields]
    return US.join(safe)


def decode_record(encoded: str) -> List[str]:
    return encoded.split(US)
