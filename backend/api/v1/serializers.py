"""Serialisers that strip server filesystem paths from API payloads."""
from pathlib import Path

# Only server-side storage metadata. Business fields (names, sizes, metrics,
# timestamps, counters) are preserved verbatim.
_SENSITIVE_KEYS = frozenset({
    'path',
    'stored_filename',
    # Internal tenant identifier: never exposed to API clients.
    'owner_id',
})
_SENSITIVE_SUFFIXES = ('_path',)


def _is_sensitive_key(key: str) -> bool:
    return key in _SENSITIVE_KEYS or key.endswith(_SENSITIVE_SUFFIXES)


def _strip_server_paths(value):
    """Recursively remove filesystem path fields from a JSON-like value."""
    if isinstance(value, dict):
        return {
            key: _strip_server_paths(item)
            for key, item in value.items()
            if not _is_sensitive_key(str(key))
        }
    if isinstance(value, (list, tuple)):
        return [_strip_server_paths(item) for item in value]
    return value


def public_dataset(dataset):
    if not dataset:
        return dataset
    source = dict(dataset)
    raw_path = source.get('raw_path')
    cleaned_path = source.get('cleaned_path')
    out = _strip_server_paths(source)
    out['has_original'] = bool(raw_path)
    out['has_cleaned'] = bool(cleaned_path and Path(cleaned_path).exists())
    return out


def public_job(job):
    if not job:
        return job
    source = dict(job)
    output_path = source.get('output_path')
    out = _strip_server_paths(source)
    out['has_output'] = bool(output_path) and source.get('status') == 'completed'
    return out


def public_report(report):
    if not report:
        return report
    return _strip_server_paths(dict(report))
