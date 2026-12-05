#!/usr/bin/env python3
"""Restore runtime data from a backup archive created by backup_storage.py."""
import argparse
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ALLOWED_PREFIXES = ('database/', 'storage/', 'artifacts/', 'configs/')


def _safe_member(name):
    member = PurePosixPath(name.replace('\\', '/'))
    if member.is_absolute() or '..' in member.parts:
        return None
    if not any(name.replace('\\', '/').startswith(prefix) for prefix in ALLOWED_PREFIXES):
        return None
    return member


def main(argv=None):
    parser = argparse.ArgumentParser(description='Restore RailGuard runtime data.')
    parser.add_argument('archive', help='Path to a backup zip archive.')
    parser.add_argument('--force', action='store_true',
                        help='Overwrite existing files (default: abort if any exist).')
    args = parser.parse_args(argv)

    archive = Path(args.archive)
    if not archive.is_absolute():
        archive = ROOT / archive
    if not archive.exists():
        print(f'Archive not found: {archive}')
        return 1

    with zipfile.ZipFile(archive) as zf:
        members = []
        for info in zf.infolist():
            if info.is_dir():
                continue
            safe = _safe_member(info.filename)
            if safe is None:
                print(f'Skipping unsafe member: {info.filename}')
                continue
            members.append((info, safe))

        if not members:
            print('Archive contains no restorable files.')
            return 1

        conflicts = [str(safe) for _, safe in members if (ROOT / safe).exists()]
        if conflicts and not args.force:
            print(f'{len(conflicts)} file(s) already exist. Re-run with --force to overwrite.')
            for name in conflicts[:10]:
                print(f'  {name}')
            return 1

        restored = 0
        for info, safe in members:
            target = ROOT / safe
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as source, open(target, 'wb') as destination:
                destination.write(source.read())
            restored += 1

    print(f'Restored {restored} file(s) from {archive}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
