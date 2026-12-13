"""Phase 2.3 M1 migration preflight and deterministic dry run.

This module orchestrates read-only source checks and read-only target checks.
The import itself is deliberately absent: M1 establishes whether an import is
safe, and M2 performs it.
"""
from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from backend.core.db.migrations import latest_version
from backend.core.db.schema import TABLES
from backend.core.db.sqlite_adapter import expected_schema
from backend.core.migration.checks import (
    check_integrity,
    check_primary_keys,
    check_referential,
    check_required_nulls,
    check_schema,
    check_uniqueness,
    check_values,
)
from backend.core.migration.contract import IMPORT_ORDER
from backend.core.migration.findings import (
    ERROR,
    REPAIRABLE,
    WARNING,
    Finding,
    FindingCollector,
)
from backend.core.migration.source import SourceDatabase, SourceError
from backend.core.migration.target import check_target

CHECK_NAMES: Tuple[str, ...] = (
    'integrity',
    'schema',
    'primary_keys',
    'required_nulls',
    'referential',
    'uniqueness',
    'values',
    'target',
)


class PreflightError(RuntimeError):
    """The preflight could not run at all, so no verdict is available."""


@dataclass(frozen=True)
class PreflightReport:
    """A deterministic, serialisable preflight result."""

    source: Dict[str, Any]
    target: Dict[str, Any]
    findings: Tuple[Finding, ...]
    checks: Tuple[str, ...]
    migration: Dict[str, Any]

    @property
    def errors(self) -> Tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == ERROR)

    @property
    def repairable(self) -> Tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == REPAIRABLE)

    @property
    def warnings(self) -> Tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == WARNING)

    @property
    def verdict(self) -> str:
        if self.errors:
            return 'NOT READY'
        if self.repairable:
            return 'READY WITH REPAIRS'
        return 'READY'

    def summary(self) -> Dict[str, Any]:
        return {
            'errors': len(self.errors),
            'repairable': len(self.repairable),
            'warnings': len(self.warnings),
            'findings': len(self.findings),
            'verdict': self.verdict,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            'mode': 'dry-run',
            'source': self.source,
            'target': self.target,
            'checks': list(self.checks),
            'findings': [finding.to_dict() for finding in self.findings],
            'summary': self.summary(),
            'migration': self.migration,
        }


def _source_report(source: SourceDatabase, expected: Dict[str, Any]) -> Dict[str, Any]:
    actual_tables = set(source.schema['tables'])
    expected_tables = set(expected['tables'])
    return {
        'path': str(source.path),
        'sha256': source.sha256_before,
        'sha256_after': source.sha256_after,
        'unchanged': source.unchanged,
        'size_bytes': source.size_bytes,
        'integrity_check': source.integrity_check,
        'foreign_key_violations': source.foreign_key_violations,
        'sqlite_version': source.sqlite_version,
        'tables': sorted(actual_tables),
        'missing_tables': sorted(expected_tables - actual_tables),
        'extra_tables': sorted(actual_tables - expected_tables),
        'row_counts': {
            table: int(source.row_counts.get(table, 0))
            for table in TABLES
        },
    }


def _migration_report() -> Dict[str, Any]:
    try:
        postgres_version: Optional[str] = latest_version()
    except Exception:  # noqa: BLE001 - the source tree is a local read
        postgres_version = None
    return {
        'import_order': list(IMPORT_ORDER),
        'postgres_migration_version': postgres_version,
    }


def _run(
    source_path: Path,
    database_url: str,
    workspace: Path,
    connect_target: Optional[Callable[[str], Any]],
) -> PreflightReport:
    findings = FindingCollector()
    expected = expected_schema()
    try:
        with SourceDatabase(source_path, workspace) as source:
            check_integrity(source, findings)
            check_schema(source, expected, findings)
            check_primary_keys(source, expected, findings)
            check_required_nulls(source, expected, findings)
            check_referential(source, findings)
            check_uniqueness(source, findings)
            check_values(source, expected, findings)

            target_report, target_findings = check_target(
                database_url, connect=connect_target
            )
            findings.extend(target_findings)

            source_report = _source_report(source, expected)
    except SourceError as exc:
        raise PreflightError(str(exc)) from exc

    source_report['sha256_after'] = source.sha256_after
    source_report['unchanged'] = source.unchanged
    if not source.unchanged:
        findings.error(
            'SRC-SOURCE-CHANGED',
            'the source database changed while the preflight was reading it',
            action='stop, take a verified backup and rerun the dry run on a '
                   'quiescent database',
        )
        source_report['unchanged'] = False

    return PreflightReport(
        source=source_report,
        target=target_report,
        findings=findings.findings(),
        checks=CHECK_NAMES,
        migration=_migration_report(),
    )


def run_preflight(
    source_path: Path,
    database_url: str = '',
    workspace: Optional[Path] = None,
    connect_target: Optional[Callable[[str], Any]] = None,
) -> PreflightReport:
    """Run every preflight check without writing to the source or target."""
    source_path = Path(source_path)
    if workspace is None:
        with tempfile.TemporaryDirectory(
            prefix='railguard-preflight-'
        ) as temporary:
            return _run(
                source_path, database_url, Path(temporary), connect_target
            )
    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    return _run(source_path, database_url, workspace, connect_target)


__all__ = [
    'CHECK_NAMES',
    'IMPORT_ORDER',
    'PreflightError',
    'PreflightReport',
    'run_preflight',
]
