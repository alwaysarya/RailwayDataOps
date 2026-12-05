"""Lightweight loader for the YAML configuration files in ``configs/``.

Environment variables always take precedence over these files; the files provide
sane defaults and are the single place to document tunable behaviour.
"""
from pathlib import Path
from typing import Any, Dict

import yaml

BASE_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = BASE_DIR / 'configs'
_CACHE: Dict[str, Dict[str, Any]] = {}


def load_config_file(name: str, default: Any = None) -> Dict[str, Any]:
    """Load ``configs/<name>`` (or an absolute path) as a dictionary."""
    key = str(name)
    if key in _CACHE:
        return _CACHE[key]

    path = Path(name)
    if not path.is_absolute():
        path = CONFIG_DIR / name
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            data = yaml.safe_load(handle) or {}
        if not isinstance(data, dict):
            data = {}
    except (FileNotFoundError, OSError, yaml.YAMLError):
        data = dict(default) if isinstance(default, dict) else {}

    _CACHE[key] = data
    return data


def clear_cache() -> None:
    _CACHE.clear()
