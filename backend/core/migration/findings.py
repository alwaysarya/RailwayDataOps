"""Stable findings and result types for the migration preflight.

A finding is deliberately small and serialisable. ``severity`` separates
conditions that abort an import (``error``), conditions that M2 can repair with
an explicit flag (``repairable``) and advisory observations (``warning``).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple

ERROR = 'error'
REPAIRABLE = 'repairable'
WARNING = 'warning'

SEVERITIES = (ERROR, REPAIRABLE, WARNING)
_SEVERITY_ORDER = {ERROR: 0, REPAIRABLE: 1, WARNING: 2}

# Keep one pathological row or column from producing an unbounded report. The
# suppressed remainder is still counted, so the result stays actionable.
MAX_SAMPLES_PER_GROUP = 200


@dataclass(frozen=True)
class Finding:
    """One actionable preflight observation."""

    code: str
    severity: str
    message: str
    action: str = ''
    table: str = ''
    row_id: str = ''
    column: str = ''

    def to_dict(self) -> Dict[str, str]:
        return {
            'code': self.code,
            'severity': self.severity,
            'message': self.message,
            'action': self.action,
            'table': self.table,
            'row_id': self.row_id,
            'column': self.column,
        }


def _sort_key(finding: Finding) -> Tuple[int, str, str, str, str, str]:
    return (
        _SEVERITY_ORDER.get(finding.severity, len(SEVERITIES)),
        finding.code,
        finding.table,
        finding.column,
        finding.row_id,
        finding.message,
    )


class FindingCollector:
    """Collect findings, cap repeated samples and return a stable order."""

    def __init__(self, max_samples: int = MAX_SAMPLES_PER_GROUP):
        self._max_samples = max(1, int(max_samples))
        self._findings: List[Finding] = []
        self._samples: Dict[Tuple[str, str, str, str], int] = {}
        self._suppressed: Dict[Tuple[str, str, str, str], int] = {}

    def add(self, finding: Finding) -> None:
        key = (finding.code, finding.table, finding.column, finding.severity)
        seen = self._samples.get(key, 0)
        if seen >= self._max_samples:
            self._suppressed[key] = self._suppressed.get(key, 0) + 1
            return
        self._samples[key] = seen + 1
        self._findings.append(finding)

    def error(self, code: str, message: str, **kwargs: str) -> None:
        self.add(Finding(code, ERROR, message, **kwargs))

    def repairable(self, code: str, message: str, **kwargs: str) -> None:
        self.add(Finding(code, REPAIRABLE, message, **kwargs))

    def warning(self, code: str, message: str, **kwargs: str) -> None:
        self.add(Finding(code, WARNING, message, **kwargs))

    def extend(self, findings: Iterable[Finding]) -> None:
        for finding in findings:
            self.add(finding)

    def findings(self) -> Tuple[Finding, ...]:
        combined = list(self._findings)
        for (code, table, column, severity), count in sorted(
            self._suppressed.items()
        ):
            combined.append(Finding(
                code=f'{code}-MORE',
                severity=severity,
                message=(
                    f'{count} more {code} finding(s) were suppressed after '
                    f'the first {self._max_samples} samples'
                ),
                action='fix the reported samples first, then rerun the dry run',
                table=table,
                column=column,
            ))
        return tuple(sorted(combined, key=_sort_key))


__all__ = [
    'ERROR',
    'Finding',
    'FindingCollector',
    'MAX_SAMPLES_PER_GROUP',
    'REPAIRABLE',
    'SEVERITIES',
    'WARNING',
]
