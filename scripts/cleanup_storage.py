#!/usr/bin/env python3
"""Delete aged quarantine, report and export files based on retention policy."""
import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _resolve(directory):
    path = Path(directory)
    return path if path.is_absolute() else ROOT / path


def main(argv=None):
    parser = argparse.ArgumentParser(description='Clean aged RailGuard files.')
    parser.add_argument('--quarantine-days', type=int, default=None)
    parser.add_argument('--reports-days', type=int, default=None)
    parser.add_argument('--exports-days', type=int, default=None)
    parser.add_argument('--dry-run', action='store_true',
                        help='Report what would be deleted without deleting.')
    args = parser.parse_args(argv)

    from backend.core.settings import load_config_file

    storage = load_config_file('storage.yaml')
    retention = storage.get('retention', {})
    directories = storage.get('directories', {})

    plan = [
        ('quarantine', _resolve(directories.get('quarantine', 'storage/quarantine')),
         args.quarantine_days if args.quarantine_days is not None else retention.get('quarantine_days', 30)),
        ('reports', _resolve(directories.get('reports', 'artifacts/reports')),
         args.reports_days if args.reports_days is not None else retention.get('reports_days', 90)),
        ('exports', _resolve(directories.get('exports', 'artifacts/exports')),
         args.exports_days if args.exports_days is not None else retention.get('exports_days', 30)),
    ]

    total_deleted = 0
    total_bytes = 0
    for label, directory, days in plan:
        if not directory.exists():
            print(f'{label}: {directory} does not exist, skipped.')
            continue
        cutoff = datetime.now() - timedelta(days=max(0, int(days)))
        deleted = 0
        freed = 0
        for path in directory.rglob('*'):
            if not path.is_file():
                continue
            modified = datetime.fromtimestamp(path.stat().st_mtime)
            if modified >= cutoff:
                continue
            size = path.stat().st_size
            if args.dry_run:
                print(f'  would delete {path} ({size} bytes)')
            else:
                path.unlink()
            deleted += 1
            freed += size
        action = 'would delete' if args.dry_run else 'deleted'
        print(f'{label}: {action} {deleted} file(s) older than {days} day(s) in {directory} '
              f'({freed / 1024:.1f} KiB)')
        total_deleted += deleted
        total_bytes += freed

    prefix = 'Dry run: ' if args.dry_run else ''
    print(f'{prefix}total {total_deleted} file(s), {total_bytes / 1024:.1f} KiB')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
