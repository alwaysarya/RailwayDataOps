"""Minimal in-process metrics registry with a Prometheus text exposition.

No third-party client is required: the registry keeps monotonic counters and
gauges in memory and renders the Prometheus text format. Labels are escaped
according to the exposition spec. ``reset`` exists for tests.

The metrics are intentionally low-cardinality: HTTP method/status/endpoint and
job/tenant event names. No user identifiers, dataset IDs or request IDs are
used as labels.
"""
from __future__ import annotations

import threading
from typing import Dict, Iterable, Optional, Tuple

_HELP = {
    'railguard_http_requests_total': 'HTTP requests handled by the API.',
    'railguard_jobs_created_total': 'Processing jobs created.',
    'railguard_jobs_completed_total': 'Processing jobs that completed.',
    'railguard_jobs_failed_total': 'Processing jobs that failed or were cancelled.',
    'railguard_auth_denied_total': 'Requests rejected by authentication or authorisation.',
    'railguard_admin_override_total': 'Explicit administrator ownership overrides.',
    'railguard_legacy_owner_access_total': 'Administrator accesses to unowned legacy datasets.',
}

_KIND = {
    name: ('counter' if name.endswith('_total') else 'gauge') for name in _HELP
}


class _Registry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: Dict[Tuple[str, Tuple[Tuple[str, str], ...]], float] = {}

    def inc(self, name: str, labels: Optional[Dict[str, str]] = None,
            amount: float = 1.0) -> None:
        if name not in _HELP or amount < 0:
            return
        key = (name, tuple(sorted((str(k), str(v)) for k, v in (labels or {}).items())))
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + amount

    def set(self, name: str, value: float,
            labels: Optional[Dict[str, str]] = None) -> None:
        if name not in _HELP:
            return
        key = (name, tuple(sorted((str(k), str(v)) for k, v in (labels or {}).items())))
        with self._lock:
            self._values[key] = float(value)

    def reset(self) -> None:
        with self._lock:
            self._values.clear()

    def snapshot(self) -> Dict[str, float]:
        with self._lock:
            return {
                _render_key(name, dict(labels)): value
                for (name, labels), value in self._values.items()
            }

    def render(self) -> str:
        with self._lock:
            items = sorted(self._values.items())
        lines = []
        emitted = set()
        for (name, labels), value in items:
            if name not in emitted:
                lines.append(f'# HELP {name} {_HELP[name]}')
                lines.append(f'# TYPE {name} {_KIND[name]}')
                emitted.add(name)
            label_text = _render_labels(dict(labels))
            lines.append(f'{name}{label_text} {_format(value)}')
        for name in sorted(_HELP):
            if name not in emitted:
                lines.append(f'# HELP {name} {_HELP[name]}')
                lines.append(f'# TYPE {name} {_KIND[name]}')
        return '\n'.join(lines) + '\n'


def _escape(value: str) -> str:
    return value.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')


def _render_labels(labels: Dict[str, str]) -> str:
    if not labels:
        return ''
    rendered = ','.join(f'{key}="{_escape(value)}"' for key, value in labels.items())
    return '{' + rendered + '}'


def _render_key(name: str, labels: Dict[str, str]) -> str:
    return f'{name}{_render_labels(labels)}'


def _format(value: float) -> str:
    if value == int(value):
        return str(int(value))
    return repr(value)


REGISTRY = _Registry()


def inc(name: str, labels: Optional[Dict[str, str]] = None, amount: float = 1.0) -> None:
    REGISTRY.inc(name, labels, amount)


def set_value(name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
    REGISTRY.set(name, value, labels)


def render() -> str:
    return REGISTRY.render()


def snapshot() -> Dict[str, float]:
    return REGISTRY.snapshot()


def reset() -> None:
    REGISTRY.reset()


def metric_names() -> Iterable[str]:
    return tuple(_HELP)
