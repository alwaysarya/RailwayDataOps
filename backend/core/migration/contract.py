"""Stable contract shared by the migration preflight, importer and verifier.

Keeping the import order, repair codes and numeric verification columns in one
place means the dry run, the importer and ``--verify-only`` cannot drift apart.
"""
from __future__ import annotations

from typing import Dict, Tuple

# The import order respects the declared foreign keys. ``reports`` is last
# because its dataset/job references are checked by the preflight, although the
# table itself has no foreign key.
IMPORT_ORDER: Tuple[str, ...] = (
    'datasets',
    'jobs',
    'dataset_profiles',
    'quality_rules',
    'rule_evaluations',
    'anomaly_runs',
    'reports',
)

# Source findings that the importer can normalise only when ``--repair`` is
# passed. They are never fixed silently.
SOURCE_REPAIRABLE_CODES = frozenset({
    'JOB-EXECUTION-MODE-MISSING',
    'VALUE-BOOLEAN-TEXT',
    'VALUE-EMPTY-PATH',
    'VALUE-FLOAT-INTEGER',
    'VALUE-NUMERIC-TEXT',
})

# The target finding that means the target already contains rows. It is
# cleared by ``--truncate-target``, not by ``--repair``.
TARGET_NON_EMPTY_CODE = 'TGT-NOT-EMPTY'

# Numeric columns compared by aggregate sum during verification. Booleans are
# included on purpose: ``enabled``/``builtin`` are SMALLINT 0/1 under ADR-0010.
NUMERIC_SUM_COLUMNS: Dict[str, Tuple[str, ...]] = {
    'datasets': (
        'file_size', 'row_count', 'column_count', 'missing_values',
        'duplicate_count', 'invalid_dates', 'invalid_numeric',
        'quality_score', 'completeness',
    ),
    'jobs': ('progress', 'duration_seconds'),
    'dataset_profiles': ('source_mtime', 'rows', 'columns'),
    'quality_rules': (
        'max_violation_percentage', 'enabled', 'builtin',
    ),
    'rule_evaluations': (
        'source_mtime', 'rows', 'rules_total', 'rules_passed',
        'rules_failed', 'rules_skipped', 'overall_score',
    ),
    'anomaly_runs': (
        'source_mtime', 'rows', 'columns', 'anomaly_count',
    ),
    'reports': (),
}

# Checksum algorithm version. Bump only with a deliberate, documented change;
# an old report must not silently compare against a new representation.
CHECKSUM_VERSION = 'railguard-migration-checksum-v1'

__all__ = [
    'CHECKSUM_VERSION',
    'IMPORT_ORDER',
    'NUMERIC_SUM_COLUMNS',
    'SOURCE_REPAIRABLE_CODES',
    'TARGET_NON_EMPTY_CODE',
]
