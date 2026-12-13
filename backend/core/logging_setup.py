"""Apply the logging configuration from ``configs/logging.yaml``.

Set ``LOG_FORMAT=json`` to emit one JSON object per line for log shippers while
keeping the human-readable default for local development.
"""
import copy
import json
import logging
import logging.config
import os
from pathlib import Path

from backend.core.settings import BASE_DIR, load_config_file


class JsonFormatter(logging.Formatter):
    """Render a log record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            'timestamp': self.formatTime(record, '%Y-%m-%dT%H:%M:%S%z'),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
        }
        request_id = getattr(record, 'request_id', None)
        if request_id:
            payload['request_id'] = request_id
        if record.exc_info:
            payload['exception'] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = None) -> None:
    """Configure application logging, falling back to a console handler."""
    config = load_config_file('logging.yaml')
    if not config:
        logging.basicConfig(level=level or 'INFO')
        return

    config = copy.deepcopy(config)
    if level:
        config.setdefault('root', {})['level'] = level

    for handler in config.get('handlers', {}).values():
        filename = handler.get('filename')
        if filename and not Path(filename).is_absolute():
            target = BASE_DIR / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            handler['filename'] = str(target)

    if os.environ.get('LOG_FORMAT', '').strip().lower() == 'json':
        config.setdefault('formatters', {})['json'] = {
            '()': 'backend.core.logging_setup.JsonFormatter',
        }
        for handler in config.get('handlers', {}).values():
            handler['formatter'] = 'json'

    try:
        logging.config.dictConfig(config)
    except Exception:  # noqa: BLE001 - logging must never crash the app
        logging.basicConfig(level=level or 'INFO')
