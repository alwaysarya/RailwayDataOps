#!/usr/bin/env python3
"""Create a verified, timestamped backup of RailGuard runtime data.

The command archives the live SQLite database through SQLite's online backup
API plus ``storage/``, ``artifacts/reports/``, ``artifacts/exports/`` and
``configs/``. Secrets (``.env``, keys, credentials) are never archived. The
finished archive is re-verified before success is reported.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description='Back up RailGuard runtime data.')
    parser.add_argument(
        '--output-dir', default='backups',
        help='Directory for generated archives, outside the archived roots '
             '(default: backups).',
    )
    parser.add_argument(
        '--database', default=None,
        help='Path to the SQLite database (default: configured DATABASE_PATH).',
    )
    parser.add_argument(
        '--database-url', default=None,
        help='Database URL. Only SQLite is supported; a PostgreSQL URL is '
             'refused because its backup provider is not implemented.',
    )
    return parser.parse_args(argv)


def _human_size(size):
    for unit in ('B', 'KiB', 'MiB', 'GiB'):
        if size < 1024 or unit == 'GiB':
            return f'{size:.2f} {unit}' if unit != 'B' else f'{size} B'
        size /= 1024
    return f'{size} B'


def main(argv=None):
    args = _parse_args(argv)

    from backend.core.backup import BackupError, create_backup
    from backend.core.config import BaseConfig

    BaseConfig.ensure_dirs()

    database_path = Path(args.database) if args.database else BaseConfig.DATABASE_PATH
    database_url = (
        args.database_url if args.database_url is not None else BaseConfig.DATABASE_URL
    )

    try:
        result = create_backup(
            ROOT,
            Path(args.output_dir),
            database_path=database_path,
            database_url=database_url or '',
        )
    except BackupError as exc:
        print(f'Backup failed: {exc}', file=sys.stderr)
        return 1
    except OSError as exc:
        print(f'Backup failed: {exc}', file=sys.stderr)
        return 1

    manifest = result.manifest
    verification = manifest['database']['verification']
    row_counts = verification.get('row_counts', {})

    print(f'Backup complete: {result.archive}')
    print(f'Files archived: {result.file_count}, size: {_human_size(result.total_bytes)}')
    print(f'Database provider: {manifest["provider"]["backend"]} '
          f'({manifest["provider"]["mechanism"]})')
    print(f'Database integrity: {verification.get("integrity_check", "unknown")}')
    print(f'Database SHA-256: {manifest["database"]["sha256"]}')
    print('Row counts: ' + ', '.join(
        f'{name}={row_counts[name]}' for name in sorted(row_counts)
    ))
    excluded = manifest.get('excluded') or []
    if excluded:
        print(f'Excluded entries: {len(excluded)} (secrets and caches are never archived)')
        for item in excluded[:25]:
            print(f'  - {item["path"]} [{item["reason"]}]')
        if len(excluded) > 25:
            print(f'  ... and {len(excluded) - 25} more (see manifest.json)')
    print('Archive verified: checksums, member list and database integrity match '
          'the manifest.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
