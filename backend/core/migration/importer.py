"""Transactional SQLite -> PostgreSQL data import and read-only verification.

Phase 2.3 M2 performs the import that M1 only planned. The safety model is:

* the source is read through the same consistent, read-only snapshot the
  preflight validated, and the snapshot hash must equal the preflight hash;
* the target is an explicitly disposable PostgreSQL database. Supabase hosts and
  transaction poolers are always refused and a non-loopback server needs
  ``--allow-remote-target``;
* every insert runs in one PostgreSQL transaction together with a full row
  comparison. A mismatch or an error rolls the whole transaction back, so a
  failed import never leaves a partial target;
* a target that already contains exactly the source is a successful no-op
  (idempotent rerun). Any other non-empty target is refused unless the operator
  passes ``--truncate-target``, which replaces the contract tables atomically.

``--verify-only`` reuses the same comparison without opening a writable session.
"""
from __future__ import annotations

import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from backend.core.db.rows import identifier
from backend.core.db.sqlite_adapter import expected_schema
from backend.core.db.urls import database_url_options, redacted_database_url
from backend.core.migration.contract import (
    IMPORT_ORDER,
    SOURCE_REPAIRABLE_CODES,
    TARGET_NON_EMPTY_CODE,
)
from backend.core.migration.findings import (
    ERROR,
    REPAIRABLE,
    WARNING,
    Finding,
    FindingCollector,
)
from backend.core.migration.preflight import (
    PreflightError,
    PreflightReport,
    run_preflight,
)
from backend.core.migration.safety import MigrationSafetyError, assert_safe_target
from backend.core.migration.source import SourceDatabase, SourceError
from backend.core.migration.target import empty_target_report
from backend.core.migration.transforms import (
    ImportValueError,
    normalise_row,
    target_columns,
)
from backend.core.migration.verify import (
    describe_mismatch,
    empty_verification,
    mismatched_tables,
    verify_source_and_target,
)

WORKSPACE_PREFIX = 'railguard-import-'
BATCH_SIZE = 500

# A separate lock key from the schema-migration lock. ``xact`` means PostgreSQL
# releases it automatically on commit or rollback.
IMPORT_LOCK_ID = 0x5241494D  # "RAIM"

TRUNCATE_SQL = (
    'TRUNCATE TABLE '
    + ', '.join(f'"{identifier(table)}"' for table in IMPORT_ORDER)
)

_PASS_STATUSES = frozenset({'committed', 'already-current', 'verified'})


@dataclass(frozen=True)
class MigrationOperationReport:
    """A deterministic, serialisable import or verify result."""

    mode: str
    source: Dict[str, Any]
    target: Dict[str, Any]
    findings: Tuple[Finding, ...]
    verification: Dict[str, Any]
    operation: Dict[str, Any]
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
            return 'FAIL'
        if self.operation.get('status') in _PASS_STATUSES:
            return 'PASS'
        return 'FAIL'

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
            'mode': self.mode,
            'source': self.source,
            'target': self.target,
            'findings': [finding.to_dict() for finding in self.findings],
            'verification': self.verification,
            'operation': self.operation,
            'migration': self.migration,
            'summary': self.summary(),
        }


class ImportVerificationError(RuntimeError):
    """The post-insert comparison did not match, so the transaction rolled back."""

    def __init__(self, verification: Dict[str, Any]):
        self.verification = verification
        super().__init__(
            'post-insert verification did not match: '
            + describe_mismatch(verification)
        )


def _empty_source(source_path: Path) -> Dict[str, Any]:
    return {
        'path': str(source_path),
        'sha256': '',
        'sha256_after': '',
        'unchanged': False,
        'size_bytes': 0,
        'integrity_check': 'unknown',
        'foreign_key_violations': 0,
        'sqlite_version': '',
        'tables': [],
        'missing_tables': [],
        'extra_tables': [],
        'row_counts': {},
    }


def _empty_operation() -> Dict[str, Any]:
    return {
        'status': 'not-attempted',
        'committed': False,
        'rolled_back': False,
        'truncated': False,
        'truncate_requested': False,
        'already_current': False,
        'rows_inserted': {},
        'rows_inserted_total': 0,
        'target_rows_before': {},
        'post_commit_verified': False,
        'repairs_accepted': 0,
    }


def _migration_info(
    preflight: Optional[PreflightReport],
) -> Dict[str, Any]:
    if preflight is not None:
        return dict(preflight.migration)
    return {
        'import_order': list(IMPORT_ORDER),
        'postgres_migration_version': None,
    }


def _build_report(
    mode: str,
    source: Dict[str, Any],
    target: Dict[str, Any],
    findings: FindingCollector,
    verification: Dict[str, Any],
    operation: Dict[str, Any],
    migration: Dict[str, Any],
) -> MigrationOperationReport:
    return MigrationOperationReport(
        mode=mode,
        source=source,
        target=target,
        findings=findings.findings(),
        verification=verification,
        operation=operation,
        migration=migration,
    )


@contextmanager
def _workspace(workspace: Optional[Path]) -> Iterator[Path]:
    if workspace is None:
        with tempfile.TemporaryDirectory(prefix=WORKSPACE_PREFIX) as temporary:
            yield Path(temporary)
        return
    path = Path(workspace)
    path.mkdir(parents=True, exist_ok=True)
    yield path


def _default_write_connect(url: str) -> Any:
    from psycopg import connect
    from psycopg.rows import dict_row

    return connect(
        url,
        connect_timeout=15,
        application_name='railguard-data-import',
        row_factory=dict_row,
        autocommit=False,
    )


def _default_read_connect(url: str) -> Any:
    from psycopg import connect
    from psycopg.rows import dict_row

    options = ' '.join(
        part
        for part in (
            database_url_options(url),
            '-c default_transaction_read_only=on',
        )
        if part
    )
    return connect(
        url,
        connect_timeout=15,
        application_name='railguard-data-verify',
        row_factory=dict_row,
        autocommit=True,
        options=options,
    )


def _safe_close(connection: Any) -> None:
    if connection is None:
        return
    try:
        connection.close()
    except Exception:  # noqa: BLE001 - shutdown must not mask a finding  # nosec B110 - shutdown must not mask a finding
        pass


def _end_read_transaction(connection: Any) -> None:
    """Close the implicit read transaction opened by the inspection counts.

    ``psycopg`` starts a transaction on the first statement when
    ``autocommit=False``. Entering ``connection.transaction()`` while that
    transaction is open would only create a savepoint, so the writes would never
    be committed. Rolling the read transaction back first guarantees the import
    runs in its own top-level, commit-on-exit transaction.
    """
    try:
        connection.rollback()
    except Exception:  # noqa: BLE001 - fakes and drivers differ; commit is explicit  # nosec B110 - driver differences; commit is explicit
        pass


def _row_value(row: Any, key: str, fallback: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, fallback)
    try:
        return row[key]
    except (IndexError, KeyError, TypeError):
        return fallback


def _assert_read_only(
    connection: Any, findings: FindingCollector
) -> bool:
    try:
        connection.read_only = True
    except Exception:  # noqa: BLE001 - the server option is the real guard  # nosec B110 - the server option is the real guard
        pass
    try:
        row = connection.execute('SHOW transaction_read_only').fetchone()
    except Exception as exc:  # noqa: BLE001 - normalize driver failures
        findings.error(
            'VER-READ-ONLY-UNVERIFIED',
            'could not verify the target read-only session '
            f'({type(exc).__name__})',
            action='refusing to verify against a target whose session mode is '
                   'unknown',
        )
        return False
    value = str(
        _row_value(row, 'transaction_read_only', '')
    ).strip().lower()
    if value != 'on':
        findings.error(
            'VER-READ-ONLY-NOT-ENFORCED',
            'the target session is not read-only '
            f'(transaction_read_only={value or "unknown"!r})',
            action='refusing to run --verify-only against a writable session',
        )
        return False
    return True


def _target_counts(connection: Any) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for table in IMPORT_ORDER:
        safe_table = identifier(table)
        row = connection.execute(
            f'SELECT COUNT(*) AS count FROM "{safe_table}"'  # nosec B608 - identifier allow-listed above
        ).fetchone()
        counts[table] = int(_row_value(row, 'count', 0) or 0)
    return counts


def _insert_table(
    connection: Any,
    source: SourceDatabase,
    table: str,
    expected: Dict[str, Any],
    repair: bool,
) -> int:
    columns = target_columns(table, expected)
    safe_table = identifier(table)
    selected = ', '.join(f'"{column}"' for column in columns)
    placeholders = ', '.join(['%s'] * len(columns))
    sql = (
        f'INSERT INTO "{safe_table}" ({selected}) VALUES ({placeholders})'  # nosec B608 - identifier and column list allow-listed above
    )

    inserted = 0
    batch: List[Tuple[Any, ...]] = []
    # psycopg 3 exposes ``executemany`` on a cursor, not on the connection.
    with connection.cursor() as cursor:
        for row in source.rows(table):
            batch.append(normalise_row(table, row, expected, repair))
            if len(batch) >= BATCH_SIZE:
                cursor.executemany(sql, batch)
                inserted += len(batch)
                batch = []
        if batch:
            cursor.executemany(sql, batch)
            inserted += len(batch)

    expected_rows = int(source.row_counts.get(table, 0))
    if inserted != expected_rows:
        raise ImportValueError(
            f'{table}: inserted {inserted} row(s) but the source snapshot '
            f'inventory has {expected_rows}'
        )
    return inserted


def _verification_findings(
    findings: FindingCollector, verification: Dict[str, Any]
) -> None:
    for table in mismatched_tables(verification):
        detail = (verification.get('tables') or {}).get(table) or {}
        findings.error(
            'VER-TABLE-MISMATCH',
            f'{table}: {detail.get("mismatch") or "checksums differ"}',
            table=table,
            action='compare the source and target rows, correct the source, '
                   'then rerun the import',
        )


def _run_verification(
    source: SourceDatabase,
    connection: Any,
    expected: Dict[str, Any],
    repair: bool,
) -> Dict[str, Any]:
    return verify_source_and_target(source, connection, expected, repair)


def _repaired_codes(preflight: PreflightReport) -> List[str]:
    return sorted({
        finding.code
        for finding in preflight.repairable
        if finding.code in SOURCE_REPAIRABLE_CODES
    })


def _unexpected_repairs(preflight: PreflightReport) -> List[Finding]:
    return [
        finding
        for finding in preflight.repairable
        if finding.code not in SOURCE_REPAIRABLE_CODES
        and finding.code != TARGET_NON_EMPTY_CODE
    ]


def _extend_preflight_findings(
    findings: FindingCollector, preflight: PreflightReport
) -> None:
    for finding in preflight.findings:
        if finding.code == TARGET_NON_EMPTY_CODE:
            continue
        findings.add(finding)


def _import_with_source(
    source: SourceDatabase,
    database_url: str,
    preflight: PreflightReport,
    expected: Dict[str, Any],
    findings: FindingCollector,
    *,
    repair: bool,
    truncate_target: bool,
    connect: Optional[Callable[[str], Any]],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Import from an open snapshot; return ``(verification, operation)``."""
    verification = empty_verification()
    operation = _empty_operation()
    operation['truncate_requested'] = bool(truncate_target)
    operation['repairs_accepted'] = len(_repaired_codes(preflight)) if repair else 0

    if source.sha256_before != preflight.source.get('sha256'):
        findings.error(
            'IMP-SOURCE-CHANGED',
            'the source changed between the preflight and the import snapshot',
            action='stop, take a fresh verified backup and rerun the dry run '
                   'and import on a quiescent database',
        )
        return verification, operation

    connection = None
    try:
        connection = (connect or _default_write_connect)(database_url)
    except Exception as exc:  # noqa: BLE001 - never leak a DSN
        findings.error(
            'IMP-TARGET-UNREACHABLE',
            f'could not open the PostgreSQL target ({type(exc).__name__})',
            action='verify the DSN, network access and server availability',
        )
        return verification, operation

    try:
        try:
            counts_before = _target_counts(connection)
        except Exception as exc:  # noqa: BLE001 - never leak a DSN
            findings.error(
                'IMP-TARGET-UNREACHABLE',
                'could not read the PostgreSQL target '
                f'({type(exc).__name__})',
                action='verify the DSN, target schema and server availability',
            )
            return verification, operation
        operation['target_rows_before'] = counts_before
        _end_read_transaction(connection)
        non_empty = any(value for value in counts_before.values())

        if non_empty and not truncate_target:
            try:
                current = _run_verification(
                    source, connection, expected, repair
                )
            except ImportValueError as exc:
                findings.error(
                    'VER-VALUE-REJECTED',
                    str(exc),
                    action='correct the source value or rerun with --repair '
                           'when the dry run classifies it as repairable',
                )
                return verification, operation
            except Exception as exc:  # noqa: BLE001 - normalize driver failures
                findings.error(
                    'VER-FAILED',
                    'could not compare the existing target '
                    f'({type(exc).__name__})',
                    action='stop and inspect the target before importing',
                )
                return verification, operation

            verification = current
            if current.get('matched'):
                operation['status'] = 'already-current'
                operation['already_current'] = True
                findings.warning(
                    'IMP-ALREADY-CURRENT',
                    'the target already contains exactly this source snapshot; '
                    'no rows were written',
                    action='nothing to do; pass --truncate-target only to '
                           'rebuild the target deliberately',
                )
                return verification, operation

            _verification_findings(findings, current)
            findings.error(
                'IMP-TARGET-CONFLICT',
                'the target is not empty and does not match the source; '
                'refusing to merge or overwrite it implicitly',
                action='use a clean disposable database, or pass '
                       '--truncate-target to replace the seven contract tables',
            )
            return verification, operation

        if truncate_target and not non_empty:
            findings.warning(
                'IMP-TRUNCATE-UNNECESSARY',
                '--truncate-target was passed but the target is already empty',
                action='rerun without --truncate-target',
            )

        rows_inserted: Dict[str, int] = {}
        committed = False
        rolled_back = False
        try:
            with connection.transaction():
                connection.execute(
                    'SELECT pg_advisory_xact_lock(%s)', (IMPORT_LOCK_ID,)
                )
                if truncate_target:
                    connection.execute(TRUNCATE_SQL)
                    operation['truncated'] = bool(non_empty)
                for table in IMPORT_ORDER:
                    rows_inserted[table] = _insert_table(
                        connection, source, table, expected, repair
                    )
                verification = _run_verification(
                    source, connection, expected, repair
                )
                if not verification.get('matched'):
                    raise ImportVerificationError(verification)
            committed = True
        except ImportVerificationError as exc:
            rolled_back = True
            _verification_findings(findings, exc.verification)
            findings.error(
                'IMP-VERIFY-FAILED',
                'the inserted rows did not match the source snapshot, so the '
                'whole transaction was rolled back',
                action='correct the source or target and rerun; no rows were '
                       'committed',
            )
        except ImportValueError as exc:
            rolled_back = True
            findings.error(
                'IMP-VALUE-REJECTED',
                str(exc),
                action='correct the source value, then rerun the dry run and '
                       'the import',
            )
        except Exception as exc:  # noqa: BLE001 - never leak a DSN
            rolled_back = True
            findings.error(
                'IMP-FAILED',
                'the import failed and the transaction was rolled back '
                f'({type(exc).__name__})',
                action='inspect the target server logs, correct the cause and '
                       'rerun; no rows were committed',
            )

        operation['rows_inserted'] = rows_inserted
        operation['rows_inserted_total'] = sum(rows_inserted.values())
        operation['committed'] = committed
        operation['rolled_back'] = rolled_back
        operation['status'] = 'committed' if committed else 'failed'

        if committed:
            try:
                post_commit = _run_verification(
                    source, connection, expected, repair
                )
                operation['post_commit_verified'] = bool(
                    post_commit.get('matched')
                )
                if not post_commit.get('matched'):
                    verification['post_commit'] = {
                        'matched': False,
                        'tables': {
                            table: detail
                            for table, detail in (
                                post_commit.get('tables') or {}
                            ).items()
                            if not detail.get('match')
                        },
                    }
                    _verification_findings(findings, post_commit)
                    findings.error(
                        'IMP-POST-COMMIT-VERIFY',
                        'the committed target no longer matches the source; a '
                        'concurrent writer may have changed it',
                        action='stop the application, restore a clean target and '
                               'rerun the import',
                    )
            except Exception as exc:  # noqa: BLE001 - never leak a DSN
                findings.error(
                    'IMP-POST-COMMIT-VERIFY-FAILED',
                    'could not re-verify the committed target '
                    f'({type(exc).__name__})',
                    action='run --verify-only before cutover',
                )
        return verification, operation
    finally:
        _safe_close(connection)


def run_import(
    source_path: Path,
    database_url: str = '',
    *,
    repair: bool = False,
    truncate_target: bool = False,
    allow_remote_target: bool = False,
    workspace: Optional[Path] = None,
    connect: Optional[Callable[[str], Any]] = None,
    connect_target: Optional[Callable[[str], Any]] = None,
) -> MigrationOperationReport:
    """Import every contract table into a disposable PostgreSQL target.

    ``connect`` (writable import) and ``connect_target`` (read-only preflight)
    are injectable for tests. Production uses ``psycopg`` connections.
    """
    source_path = Path(source_path)
    url = str(database_url or '').strip()
    findings = FindingCollector()
    source_report = _empty_source(source_path)
    target_report = empty_target_report()
    verification = empty_verification()
    operation = _empty_operation()
    migration = _migration_info(None)

    if not url:
        findings.error(
            'IMP-TARGET-MISSING',
            'no PostgreSQL target DSN was provided',
            action='pass --database-url or set DATABASE_URL for a disposable '
                   'database',
        )
        return _build_report(
            'import', source_report, target_report, findings,
            verification, operation, migration,
        )

    try:
        assert_safe_target(url, allow_remote=allow_remote_target)
    except MigrationSafetyError as exc:
        findings.error(
            'IMP-TARGET-UNSAFE',
            str(exc),
            action='use an explicitly disposable PostgreSQL database',
        )
        target_report['configured'] = True
        target_report['redacted_url'] = redacted_database_url(url)
        return _build_report(
            'import', source_report, target_report, findings,
            verification, operation, migration,
        )

    with _workspace(workspace) as workspace_path:
        try:
            preflight = run_preflight(
                source_path, url, workspace=workspace_path,
                connect_target=connect_target,
            )
        except PreflightError as exc:
            findings.error(
                'IMP-PREFLIGHT-FAILED',
                str(exc),
                action='fix the source path or database and rerun the dry run',
            )
            return _build_report(
                'import', source_report, target_report, findings,
                verification, operation, migration,
            )

        source_report = dict(preflight.source)
        target_report = dict(preflight.target)
        migration = _migration_info(preflight)
        _extend_preflight_findings(findings, preflight)

        if preflight.errors:
            return _build_report(
                'import', source_report, target_report, findings,
                verification, operation, migration,
            )

        unexpected = _unexpected_repairs(preflight)
        if unexpected:
            findings.error(
                'IMP-UNEXPECTED-REPAIRABLE',
                'the preflight reported repairable findings this import does '
                'not know how to apply',
                action='inspect the finding codes and update the importer',
            )
            return _build_report(
                'import', source_report, target_report, findings,
                verification, operation, migration,
            )

        repaired_codes = _repaired_codes(preflight)
        if repaired_codes and not repair:
            findings.error(
                'IMP-REPAIR-FLAG-REQUIRED',
                'the source needs explicit repairs before it can be imported: '
                + ', '.join(repaired_codes),
                action='review the dry-run findings, then rerun the import with '
                       '--repair to apply only those normalisations',
            )
            return _build_report(
                'import', source_report, target_report, findings,
                verification, operation, migration,
            )

        expected = expected_schema()
        try:
            with SourceDatabase(source_path, workspace_path) as source:
                verification, operation = _import_with_source(
                    source,
                    url,
                    preflight,
                    expected,
                    findings,
                    repair=repair,
                    truncate_target=truncate_target,
                    connect=connect,
                )
        except SourceError as exc:
            findings.error(
                'IMP-SOURCE-ERROR',
                str(exc),
                action='restore the source from a verified backup and rerun',
            )
            return _build_report(
                'import', source_report, target_report, findings,
                verification, operation, migration,
            )

        source_report['sha256_after'] = source.sha256_after
        source_report['unchanged'] = source.unchanged
        if not source.unchanged:
            findings.warning(
                'IMP-SOURCE-CHANGED-DURING-IMPORT',
                'the source file changed while the import snapshot was being '
                'written; the imported snapshot itself was consistent',
                action='stop application writes and rerun the import from a '
                       'quiescent database before cutover',
            )

    return _build_report(
        'import', source_report, target_report, findings,
        verification, operation, migration,
    )


def run_verify(
    source_path: Path,
    database_url: str = '',
    *,
    repair: bool = False,
    allow_remote_target: bool = False,
    workspace: Optional[Path] = None,
    connect: Optional[Callable[[str], Any]] = None,
    connect_target: Optional[Callable[[str], Any]] = None,
) -> MigrationOperationReport:
    """Compare an existing target with the source without writing anything."""
    source_path = Path(source_path)
    url = str(database_url or '').strip()
    findings = FindingCollector()
    source_report = _empty_source(source_path)
    target_report = empty_target_report()
    verification = empty_verification()
    operation = _empty_operation()
    migration = _migration_info(None)

    if not url:
        findings.error(
            'VER-TARGET-MISSING',
            'no PostgreSQL target DSN was provided',
            action='pass --database-url or set DATABASE_URL for a disposable '
                   'database',
        )
        return _build_report(
            'verify-only', source_report, target_report, findings,
            verification, operation, migration,
        )

    try:
        assert_safe_target(url, allow_remote=allow_remote_target)
    except MigrationSafetyError as exc:
        findings.error(
            'VER-TARGET-UNSAFE',
            str(exc),
            action='use an explicitly disposable PostgreSQL database',
        )
        target_report['configured'] = True
        target_report['redacted_url'] = redacted_database_url(url)
        return _build_report(
            'verify-only', source_report, target_report, findings,
            verification, operation, migration,
        )

    with _workspace(workspace) as workspace_path:
        try:
            preflight = run_preflight(
                source_path, url, workspace=workspace_path,
                connect_target=connect_target,
            )
        except PreflightError as exc:
            findings.error(
                'VER-PREFLIGHT-FAILED',
                str(exc),
                action='fix the source path or database and rerun the dry run',
            )
            return _build_report(
                'verify-only', source_report, target_report, findings,
                verification, operation, migration,
            )

        source_report = dict(preflight.source)
        target_report = dict(preflight.target)
        migration = _migration_info(preflight)
        _extend_preflight_findings(findings, preflight)

        if preflight.errors:
            return _build_report(
                'verify-only', source_report, target_report, findings,
                verification, operation, migration,
            )

        unexpected = _unexpected_repairs(preflight)
        if unexpected:
            findings.error(
                'VER-UNEXPECTED-REPAIRABLE',
                'the preflight reported repairable findings this verifier does '
                'not know how to apply',
                action='inspect the finding codes and update the verifier',
            )
            return _build_report(
                'verify-only', source_report, target_report, findings,
                verification, operation, migration,
            )

        repaired_codes = _repaired_codes(preflight)
        if repaired_codes and not repair:
            findings.error(
                'VER-REPAIR-FLAG-REQUIRED',
                'the source needs explicit repairs before it can be compared: '
                + ', '.join(repaired_codes),
                action='rerun --verify-only with the same --repair choice used '
                       'by the import',
            )
            return _build_report(
                'verify-only', source_report, target_report, findings,
                verification, operation, migration,
            )

        expected = expected_schema()
        try:
            with SourceDatabase(source_path, workspace_path) as source:
                if source.sha256_before != preflight.source.get('sha256'):
                    findings.error(
                        'VER-SOURCE-CHANGED',
                        'the source changed between the preflight and the '
                        'verification snapshot',
                        action='stop writes and rerun the dry run and '
                               'verification on a quiescent database',
                    )
                    verification = empty_verification(
                        'the source changed before verification'
                    )
                else:
                    connection = None
                    try:
                        connection = (connect or _default_read_connect)(url)
                        if _assert_read_only(connection, findings):
                            try:
                                verification = _run_verification(
                                    source, connection, expected, repair
                                )
                            except ImportValueError as exc:
                                findings.error(
                                    'VER-VALUE-REJECTED',
                                    str(exc),
                                    action='correct the source value or rerun '
                                           'with --repair',
                                )
                            except Exception as exc:  # noqa: BLE001
                                findings.error(
                                    'VER-FAILED',
                                    'could not compare the target '
                                    f'({type(exc).__name__})',
                                    action='verify the DSN and target '
                                           'availability, then rerun',
                                )
                    except Exception as exc:  # noqa: BLE001
                        findings.error(
                            'VER-TARGET-UNREACHABLE',
                            'could not open the PostgreSQL target '
                            f'({type(exc).__name__})',
                            action='verify the DSN and network access',
                        )
                    finally:
                        _safe_close(connection)
        except SourceError as exc:
            findings.error(
                'VER-SOURCE-ERROR',
                str(exc),
                action='restore the source from a verified backup and rerun',
            )
            return _build_report(
                'verify-only', source_report, target_report, findings,
                verification, operation, migration,
            )

        source_report['sha256_after'] = source.sha256_after
        source_report['unchanged'] = source.unchanged
        if not source.unchanged:
            findings.warning(
                'VER-SOURCE-CHANGED-DURING-VERIFY',
                'the source file changed while verification was reading its '
                'snapshot; the compared snapshot itself was consistent',
                action='stop application writes and rerun verification before '
                       'cutover',
            )

    if verification.get('checked'):
        if verification.get('matched'):
            operation['status'] = 'verified'
        else:
            operation['status'] = 'mismatch'
            _verification_findings(findings, verification)
            findings.error(
                'VER-MISMATCH',
                'the target does not match the source snapshot: '
                + describe_mismatch(verification),
                action='do not cut over; correct the difference or rerun the '
                       'import',
            )
    else:
        operation['status'] = 'failed'

    return _build_report(
        'verify-only', source_report, target_report, findings,
        verification, operation, migration,
    )


__all__ = [
    'IMPORT_LOCK_ID',
    'ImportVerificationError',
    'MigrationOperationReport',
    'TRUNCATE_SQL',
    'run_import',
    'run_verify',
]
