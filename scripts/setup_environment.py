#!/usr/bin/env python3
"""Prepare local storage, database and optionally a .env file."""
import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Set up the RailGuard runtime environment.')
    parser.add_argument('--create-env', action='store_true',
                        help='Copy .env.example to .env when .env does not exist.')
    args = parser.parse_args(argv)

    from backend.core.config import BaseConfig
    from backend.core.database import init_db

    BaseConfig.ensure_dirs()
    init_db()

    print('Storage directories ensured:')
    for directory in (BaseConfig.UPLOAD_DIR, BaseConfig.PROCESSED_DIR,
                      BaseConfig.QUARANTINE_DIR, BaseConfig.INTERIM_DIR,
                      BaseConfig.OUTPUT_DIR):
        print(f'  {directory}')

    env_path = ROOT / '.env'
    example_path = ROOT / '.env.example'
    if args.create_env:
        if env_path.exists():
            print(f'\n.env already exists at {env_path}; left unchanged.')
        elif example_path.exists():
            shutil.copyfile(example_path, env_path)
            print(f'\nCreated .env from .env.example at {env_path}.')
        else:
            print('\n.env.example not found; skipped .env creation.')

    print('\nDatabase initialised:', BaseConfig.DATABASE_PATH)
    print('\nNext steps:')
    print('  python start_app.py                 # start the app')
    print('  python scripts/validate_environment.py')
    print('  python scripts/generate_sample_data.py')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
