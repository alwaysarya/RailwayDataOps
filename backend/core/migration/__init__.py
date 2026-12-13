"""Phase 2.3 SQLite -> PostgreSQL migration tooling.

M1 implements the deterministic, read-only preflight and dry run. M2 adds the
transactional data importer and the read-only ``--verify-only`` comparison.
The migration safety guards, value normalisation, checksum contract and report
types are re-exported here so scripts and tests do not depend on module layout.
"""
from backend.core.migration.contract import (
    CHECKSUM_VERSION,
    IMPORT_ORDER,
    SOURCE_REPAIRABLE_CODES,
    TARGET_NON_EMPTY_CODE,
)
from backend.core.migration.findings import Finding, FindingCollector
from backend.core.migration.importer import (
    IMPORT_LOCK_ID,
    ImportVerificationError,
    MigrationOperationReport,
    run_import,
    run_verify,
)
from backend.core.migration.preflight import (
    CHECK_NAMES,
    PreflightError,
    PreflightReport,
    run_preflight,
)
from backend.core.migration.safety import (
    MigrationSafetyError,
    assert_safe_target,
)
from backend.core.migration.transforms import ImportValueError, normalise_row
from backend.core.migration.verify import verify_source_and_target

__all__ = [
    'CHECKSUM_VERSION',
    'CHECK_NAMES',
    'Finding',
    'FindingCollector',
    'IMPORT_LOCK_ID',
    'IMPORT_ORDER',
    'ImportValueError',
    'ImportVerificationError',
    'MigrationOperationReport',
    'MigrationSafetyError',
    'PreflightError',
    'PreflightReport',
    'SOURCE_REPAIRABLE_CODES',
    'TARGET_NON_EMPTY_CODE',
    'assert_safe_target',
    'normalise_row',
    'run_import',
    'run_preflight',
    'run_verify',
    'verify_source_and_target',
]
