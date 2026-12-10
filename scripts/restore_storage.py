#!/usr/bin/env python3
"""Restore RailGuard runtime data from a verified backup archive.

Validation happens before anything is written: the ZIP CRCs, manifest, member
set, per-file SHA-256 digests and SQLite integrity are all checked, then files
are staged and committed with rollback on failure. Existing data is only
overwritten with the explicit ``--force`` confirmation.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description='Restore RailGuard runtime data.')
    parser.add_argument('archive', help='Path to a backup zip archive.')
    parser.add_argument(
        '--force', action='store_true',
        help='Explicitly confirm overwriting existing files (default: abort).',
    )
    parser.add_argument(
        '--dry-run', action='store_true',
        help='Validate the archive and report the plan without writing anything.',
    )
    parser.add_argument(
        '--allow-unverified-legacy', action='store_true',
        help='Allow archives created before manifests existed. Checksums cannot '
             'be verified; CRC, path safety and SQLite integrity still are.',
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = _parse_args(argv)

    from backend.core.backup import BackupError, restore_backup

    try:
        result = restore_backup(
            ROOT,
            Path(args.archive),
            force=args.force,
            dry_run=args.dry_run,
            allow_unverified_legacy=args.allow_unverified_legacy,
        )
    except BackupError as exc:
        print(f'Restore failed: {exc}', file=sys.stderr)
        return 1
    except OSError as exc:
        print(f'Restore failed: {exc}', file=sys.stderr)
        return 1

    if result.dry_run:
        print(f'Dry run: {result.archive} is valid.')
        print(f'Members: {result.file_count}')
        print(f'Database: {result.database_restored}')
        if result.conflicts:
            print(f'Would overwrite {len(result.conflicts)} existing file(s):')
            for name in result.conflicts[:20]:
                print(f'  {name}')
            print('Re-run with --force to overwrite.')
        else:
            print('No existing files would be overwritten.')
        return 0

    if result.legacy:
        print('Warning: this archive has no manifest; per-file checksums could not '
              'be verified.')
    print(f'Restored {result.file_count} file(s) from {result.archive}')
    print(f'Database restored: {result.database_restored} (integrity verified)')
    if result.removed_sidecars:
        print('Removed stale SQLite sidecar(s): ' + ', '.join(result.removed_sidecars))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
