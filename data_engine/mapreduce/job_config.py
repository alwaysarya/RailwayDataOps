"""Build the configuration passed to the Hadoop Streaming tasks.

Hadoop Streaming stores ``-cmdenv`` assignments in ``stream.addenvironment`` as
a single space-separated string. Any value containing a space is split apart and
silently lost, which used to mean the mapper never received the header/rules and
the header row leaked into the cleaned output. The configuration is therefore
serialised as one compact base64 JSON token, which never contains a space.
"""
import base64
import json
from typing import Any, Dict


def build_cmdenv(header, schema: Dict[str, Any], cleaning_config: Dict[str, Any]) -> Dict[str, str]:
    """Return the environment variables for mapper/reducer cleaning rules."""
    payload = {
        'header': list(header),
        'numeric_columns': list(schema.get('numeric_columns', [])),
        'date_columns': list(schema.get('date_columns', [])),
        'status_column': str(schema.get('status_column') or ''),
        'delimiter': ',',
        'text_missing': str(cleaning_config.get('text_missing', 'Unknown')),
        'numeric_missing': str(cleaning_config.get('numeric_missing', 'leave')),
        'date_missing': str(cleaning_config.get('date_missing', 'leave')),
    }
    raw = json.dumps(payload, separators=(',', ':'), ensure_ascii=True).encode('utf-8')
    encoded = base64.urlsafe_b64encode(raw).decode('ascii')
    return {'RAILGUARD_CONFIG_B64': encoded}
