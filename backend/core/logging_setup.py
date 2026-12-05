"""Apply the logging configuration from ``configs/logging.yaml``."""
import copy
import logging
import logging.config
from pathlib import Path

from backend.core.settings import BASE_DIR, load_config_file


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

    try:
        logging.config.dictConfig(config)
    except Exception:  # noqa: BLE001 - logging must never crash the app
        logging.basicConfig(level=level or 'INFO')
