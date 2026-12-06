"""Row and value helpers shared by database adapters.

These functions reproduce the helpers that used to live in
``backend.core.database`` exactly. They deliberately do **not** coerce
booleans, timestamps or other values: services own that interpretation.
"""
import json
import re
from typing import Any, Dict

_IDENTIFIER_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def identifier(name: str) -> str:
    """Validate a SQL identifier before interpolating it into a statement.

    Table and column names cannot be bound as ``?`` parameters, so the only safe
    option is an allow-list. Callers pass internal schema names, never user
    input, but validating here makes that guarantee explicit.
    """
    if not isinstance(name, str) or not _IDENTIFIER_RE.match(name):
        raise ValueError(f'Unsafe SQL identifier: {name!r}')
    return name


def normalise_row(row: Any) -> Dict[str, Any]:
    """Return a plain dictionary for a database row, preserving column order."""
    return {key: row[key] for key in row.keys()}


def encode_value(value: Any) -> Any:
    """JSON-encode dictionaries and lists; leave every other value untouched."""
    if isinstance(value, (dict, list)):
        return json.dumps(value)
    return value


def json_load(value: Any, default: Any = None) -> Any:
    """Decode a JSON text column, falling back to ``default`` on bad input."""
    if value is None or value == '':
        return default if default is not None else {}
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return default if default is not None else {}
