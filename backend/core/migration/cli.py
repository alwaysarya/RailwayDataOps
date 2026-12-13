"""Command-line entry point for the Phase 2.3 migration tool.

Three modes are supported:

* ``--dry-run`` (M1): read-only preflight, unchanged output contract;
* ``--verify-only`` (M2): compare an existing target with the source, read-only;
* no mode flag (M2): perform the transactional import.

The DSN and every password are kept out of stdout, stderr, findings and JSON.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Optional, TextIO

from backend.core.config import BaseConfig
from backend.core.migration.findings import ERROR, REPAIRABLE, WARNING
from backend.core.migration.importer import run_import, run_verify
from backend.core.migration.preflight import PreflightError, run_preflight
from backend.core.migration.safety import (
    MigrationSafetyError,
    assert_safe_target,
)

EXIT_READY = 0
EXIT_NOT_READY = 1
EXIT_USAGE = 2

_VERDICT_LABELS = {
    'READY': 'READY FOR M2',
    'READY WITH REPAIRS': 'READY FOR M2 WITH REPAIRS',
    'NOT READY': 'NOT READY FOR M2',
}
_SEVERITY_LABELS = {ERROR: 'ERROR', REPAIRABLE: 'REPAIRABLE', WARNING: 'WARNING'}
_STATUS_LABELS = {
    'committed': 'COMMITTED',
    'already-current': 'ALREADY CURRENT',
    'verified': 'VERIFIED',
    'mismatch': 'MISMATCH',
    'failed': 'FAILED',
    'not-attempted': 'NOT ATTEMPTED',
}


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            'Validate, import or verify a SQLite -> PostgreSQL migration. '
            'Without a mode flag the importer runs inside one transaction. '
            '--dry-run and --verify-only never write to PostgreSQL.'
        )
    )
    parser.add_argument(
        '--sqlite',
        default=None,
        help='Path to the SQLite database (default: configured DATABASE_PATH).',
    )
    parser.add_argument(
        '--database-url',
        default=None,
        help=(
            'Disposable PostgreSQL target DSN. Defaults to DATABASE_URL. The '
            'DSN is never printed.'
        ),
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        '--dry-run',
        action='store_true',
        help='Run the read-only preflight and stop.',
    )
    mode.add_argument(
        '--verify-only',
        action='store_true',
        help='Compare an existing target with the source without writing.',
    )
    parser.add_argument(
        '--repair',
        action='store_true',
        help=(
            'During import/verify-only, apply only the normalisations the '
            'preflight classified as repairable. Never implied.'
        ),
    )
    parser.add_argument(
        '--truncate-target',
        action='store_true',
        help=(
            'Destructive: replace all seven contract tables in one transaction '
            'before importing. Only use on a disposable target.'
        ),
    )
    parser.add_argument(
        '--allow-remote-target',
        action='store_true',
        help=(
            'Acknowledge a deliberately disposable non-loopback PostgreSQL '
            'test server. Supabase hosts and transaction poolers stay blocked.'
        ),
    )
    parser.add_argument(
        '--json',
        default=None,
        help='Write the machine-readable report to this path.',
    )
    return parser.parse_args(argv)


def _write_json(path: Path, report) -> None:
    path = Path(path)
    if path.parent and str(path.parent) not in ('', '.'):
        path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(report.to_dict(), handle, indent=2, sort_keys=True)
        handle.write('\n')


def _print_findings(findings, out: TextIO) -> None:
    print('Findings:', file=out)
    if not findings:
        print('  none', file=out)
    for finding in findings:
        label = _SEVERITY_LABELS.get(finding.severity, finding.severity.upper())
        location = '/'.join(
            value
            for value in (finding.table, finding.row_id, finding.column)
            if value
        )
        suffix = f' [{location}]' if location else ''
        print(
            f'  {label:10} {finding.code}{suffix}: {finding.message}',
            file=out,
        )
        if finding.action:
            print(f'             action: {finding.action}', file=out)


def _print_source(source, out: TextIO) -> None:
    print(f'Source: {source.get("path", "")}', file=out)
    print(f'Source SHA-256: {source.get("sha256", "")}', file=out)
    unchanged = source.get('unchanged')
    print(
        f'Source unchanged: {"yes" if unchanged else "NO"}',
        file=out,
    )
    print(f'Integrity: {source.get("integrity_check", "unknown")}', file=out)
    print(
        f'Foreign-key violations: {source.get("foreign_key_violations", 0)}',
        file=out,
    )
    print(f'SQLite version: {source.get("sqlite_version", "")}', file=out)
    tables = source.get('tables') or []
    print(
        f'Tables: {len(tables)}' + (f' ({", ".join(tables)})' if tables else ''),
        file=out,
    )
    counts = source.get('row_counts') or {}
    if counts:
        print(
            'Rows: '
            + ', '.join(f'{table}={counts[table]}' for table in sorted(counts)),
            file=out,
        )


def _print_target(target, out: TextIO) -> None:
    if not target.get('configured'):
        print('Target: not configured (source-only preflight)', file=out)
        return
    state = 'reachable' if target.get('reachable') else 'unreachable'
    if target.get('read_only'):
        mode = 'read-only verified'
    elif target.get('read_only') is False:
        mode = 'read-only NOT verified'
    else:
        mode = 'session mode inspected during the write phase'
    print(
        f'Target: {target.get("redacted_url") or "(redacted)"} '
        f'({state}, {mode})',
        file=out,
    )
    migration = target.get('migration') or {}
    if migration:
        applied = migration.get('applied') or []
        version = applied[-1] if applied else '(none)'
        print(f'Target migration: {version}', file=out)
    counts = target.get('row_counts') or {}
    if counts:
        print(
            'Target rows before: '
            + ', '.join(f'{table}={counts[table]}' for table in sorted(counts)),
            file=out,
        )


def _print_report(report, out: TextIO) -> None:
    print(
        'RailGuard SQLite -> PostgreSQL migration preflight (dry run)',
        file=out,
    )
    _print_source(report.source, out)
    _print_target(report.target, out)
    _print_findings(report.findings, out)
    summary = report.summary()
    print(
        f'Summary: {summary["errors"]} error(s), '
        f'{summary["repairable"]} repairable, '
        f'{summary["warnings"]} warning(s); '
        f'{len(report.checks)} check group(s)',
        file=out,
    )
    print(
        f'Verdict: {_VERDICT_LABELS.get(report.verdict, report.verdict)}',
        file=out,
    )


def _print_operation(report, out: TextIO) -> None:
    title = (
        'RailGuard SQLite -> PostgreSQL data import'
        if report.mode == 'import'
        else 'RailGuard SQLite -> PostgreSQL verification'
    )
    print(title, file=out)
    _print_source(report.source, out)
    _print_target(report.target, out)

    verification = report.verification or {}
    if verification.get('checked'):
        summary = verification.get('summary') or {}
        print(
            'Verification: '
            f'{summary.get("matched", 0)}/{summary.get("tables", 0)} table(s) '
            f'matched, {summary.get("rows", 0)} source row(s), checksum '
            f'{verification.get("checksum_version", "")}',
            file=out,
        )
        for table in report.verification.get('import_order') or []:
            detail = (verification.get('tables') or {}).get(table)
            if not detail:
                continue
            state = 'match' if detail.get('match') else 'MISMATCH'
            print(
                f'  {table:18} {state:8} '
                f'source={detail.get("source_rows")} '
                f'target={detail.get("target_rows")}',
                file=out,
            )
    else:
        print('Verification: not completed', file=out)

    operation = report.operation or {}
    status = operation.get('status', 'not-attempted')
    print(
        f'Status: {_STATUS_LABELS.get(status, str(status).upper())}',
        file=out,
    )
    if operation.get('rows_inserted'):
        print(
            'Rows inserted: '
            + ', '.join(
                f'{table}={count}'
                for table, count in sorted(operation['rows_inserted'].items())
            ),
            file=out,
        )
    if operation.get('rolled_back'):
        print(
            'Rollback: the transaction was rolled back; no rows were committed.',
            file=out,
        )

    _print_findings(report.findings, out)
    summary = report.summary()
    print(
        f'Summary: {summary["errors"]} error(s), '
        f'{summary["repairable"]} repairable, '
        f'{summary["warnings"]} warning(s)',
        file=out,
    )
    print(f'Verdict: {report.verdict}', file=out)


def _resolve_source_path(args) -> Path:
    return Path(args.sqlite) if args.sqlite else Path(BaseConfig.DATABASE_PATH)


def _resolve_database_url(args) -> str:
    if args.database_url is not None:
        return args.database_url.strip()
    return str(os.environ.get('DATABASE_URL', '') or '').strip()


def main(argv=None, out: Optional[TextIO] = None,
         err: Optional[TextIO] = None) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    args = _parse_args(argv)

    if args.truncate_target and (args.dry_run or args.verify_only):
        print(
            'ERROR: --truncate-target is only valid for an import; it cannot '
            'be combined with --dry-run or --verify-only.',
            file=err,
        )
        return EXIT_USAGE

    source_path = _resolve_source_path(args)
    database_url = _resolve_database_url(args)

    if args.dry_run:
        try:
            report = run_preflight(source_path, database_url)
        except PreflightError as exc:
            print(f'ERROR: {exc}', file=err)
            return EXIT_USAGE
        except Exception as exc:  # noqa: BLE001 - never leak a DSN
            print(
                f'ERROR: preflight failed ({type(exc).__name__})',
                file=err,
            )
            return EXIT_USAGE

        if args.json:
            try:
                _write_json(Path(args.json), report)
            except OSError as exc:
                print(f'ERROR: cannot write the JSON report: {exc}', file=err)
                return EXIT_USAGE

        _print_report(report, out)
        return EXIT_READY if report.verdict != 'NOT READY' else EXIT_NOT_READY

    if not database_url:
        print(
            'ERROR: an explicit PostgreSQL target is required. Pass '
            '--database-url or set DATABASE_URL to a disposable database.',
            file=err,
        )
        return EXIT_USAGE
    try:
        assert_safe_target(
            database_url, allow_remote=args.allow_remote_target
        )
    except MigrationSafetyError as exc:
        print(f'ERROR: {exc}', file=err)
        return EXIT_USAGE

    try:
        if args.verify_only:
            report = run_verify(
                source_path,
                database_url,
                repair=args.repair,
                allow_remote_target=args.allow_remote_target,
            )
        else:
            report = run_import(
                source_path,
                database_url,
                repair=args.repair,
                truncate_target=args.truncate_target,
                allow_remote_target=args.allow_remote_target,
            )
    except Exception as exc:  # noqa: BLE001 - never leak a DSN
        print(
            f'ERROR: migration operation failed ({type(exc).__name__})',
            file=err,
        )
        return EXIT_USAGE

    if args.json:
        try:
            _write_json(Path(args.json), report)
        except OSError as exc:
            print(f'ERROR: cannot write the JSON report: {exc}', file=err)
            return EXIT_USAGE

    _print_operation(report, out)
    return EXIT_READY if report.verdict == 'PASS' else EXIT_NOT_READY


__all__ = [
    'EXIT_NOT_READY',
    'EXIT_READY',
    'EXIT_USAGE',
    'main',
]
