#!/usr/bin/env python3
"""Create a timestamped zip backup of the database, storage and reports."""
import argparse
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BACKUP_TARGETS = ['database', 'storage', 'artifacts/reports', 'configs']
EXCLUDE_DIRS = {'__pycache__'}
EXCLUDE_SUFFIXES = {'.pyc', '.pyo', '.db-wal', '.db-shm'}


def _iter_files(base):
    for path in base.rglob('*'):
        if not path.is_file():
            continue
        if any(part in EXCLUDE_DIRS for part in path.parts):
            continue
        if path.suffix in EXCLUDE_SUFFIXES:
            continue
        yield path


def main(argv=None):
    parser = argparse.ArgumentParser(description='Back up RailGuard runtime data.')
    parser.add_argument('--output-dir', default='backups',
                        help='Directory for generated archives (default backups).')
    args = parser.parse_args(argv)

    from backend.core.config import BaseConfig

    BaseConfig.ensure_dirs()
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    archive = output_dir / f'railguard_backup_{stamp}.zip'

    count = 0
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zf:
        for target in BACKUP_TARGETS:
            base = ROOT / target
            if not base.exists():
                continue
            if base.is_file():
                zf.write(base, base.relative_to(ROOT))
                count += 1
                continue
            for path in _iter_files(base):
                zf.write(path, path.relative_to(ROOT))
                count += 1

    size_mb = archive.stat().st_size / (1024 * 1024)
    print(f'Backup complete: {archive}')
    print(f'Files archived: {count}, size: {size_mb:.2f} MB')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
