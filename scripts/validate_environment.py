#!/usr/bin/env python3
"""Validate that the RailGuard environment is ready to run.

Checks Python version, required packages, storage directories, the database and
(optionally) Hadoop connectivity. Exit code 0 means the core app can run.
"""
import argparse
import importlib
import importlib.metadata
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REQUIRED_PACKAGES = ['flask', 'pandas', 'reportlab', 'yaml']
OPTIONAL_PACKAGES = ['pytest', 'psycopg', 'psycopg_pool']
DIST_NAMES = {'yaml': 'PyYAML', 'flask': 'Flask'}


def _check_package(name):
    try:
        importlib.import_module(name)
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    try:
        version = importlib.metadata.version(DIST_NAMES.get(name, name))
    except importlib.metadata.PackageNotFoundError:
        version = 'unknown'
    return True, version


def config_findings(profile):
    """Return ``(level, key, message)`` security findings for a profile.

    The messages identify a setting and the rule it breaks; they never contain a
    configured value, so the output is safe to paste into an issue.
    """
    from backend.core.config import config as config_map
    from backend.core.config_validation import validate_security_config

    selected = config_map.get(profile, config_map['default'])
    return [
        (issue.level, issue.key, issue.message)
        for issue in validate_security_config(selected, profile)
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description='Validate the RailGuard environment.')
    parser.add_argument('--require-hadoop', action='store_true',
                        help='Fail if Hadoop/HDFS/YARN are not available.')
    parser.add_argument(
        '--profile', default='development',
        choices=['development', 'testing', 'staging', 'production'],
        help='Configuration profile to validate (staging/production fail closed).',
    )
    args = parser.parse_args(argv)

    ok = True
    print('RailGuard environment validation')
    print('=' * 40)
    print(f'Python: {sys.version.split()[0]}')
    if sys.version_info < (3, 9):
        print('  [FAIL] Python 3.9+ is required.')
        ok = False
    else:
        print('  [OK] Python version supported.')

    print('\nPackages:')
    for name in REQUIRED_PACKAGES:
        good, info = _check_package(name)
        print(f"  [{'OK' if good else 'FAIL'}] {name}: {info}")
        ok = ok and good
    for name in OPTIONAL_PACKAGES:
        good, info = _check_package(name)
        print(f"  [{'OK' if good else 'WARN'}] {name}: {info}")

    print(f'\nConfiguration (profile={args.profile}):')
    findings = config_findings(args.profile)
    for level, key, message in findings:
        label = 'FAIL' if level == 'error' else 'WARN'
        print(f'  [{label}] {key}: {message}')
        ok = ok and level != 'error'
    if not findings:
        print('  [OK] no security findings')

    from backend.core.config import BaseConfig
    from backend.core.database import init_db

    print('\nStorage directories:')
    BaseConfig.ensure_dirs()
    for label, directory in (
        ('uploads', BaseConfig.UPLOAD_DIR), ('processed', BaseConfig.PROCESSED_DIR),
        ('quarantine', BaseConfig.QUARANTINE_DIR), ('reports', BaseConfig.OUTPUT_DIR),
    ):
        exists = Path(directory).exists()
        print(f"  [{'OK' if exists else 'FAIL'}] {label}: {directory}")
        ok = ok and exists

    print('\nDatabase:')
    try:
        init_db()
        backend = BaseConfig.database_backend()
        if backend == 'sqlite':
            print(f'  [OK] {backend}: {BaseConfig.DATABASE_PATH}')
        else:
            from backend.core.db.urls import redacted_database_url
            print(f'  [OK] {backend}: {redacted_database_url(BaseConfig.DATABASE_URL)}')
    except Exception as exc:  # noqa: BLE001
        print(f'  [FAIL] {exc}')
        ok = False

    try:
        from backend.integrations.hadoop import hadoop_health
        status = hadoop_health.full_status()
        print('\nHadoop:')
        print(f"  java:     {'available' if status['java']['available'] else 'unavailable'}")
        print(f"  hadoop:   {'available' if status['hadoop']['available'] else 'unavailable'}")
        print(f"  hdfs:     {'available' if status['hdfs']['available'] else 'unavailable'}")
        print(f"  yarn:     {'available' if status['yarn']['available'] else 'unavailable'}")
        print(f"  streaming jar: {'found' if status['streaming_jar']['available'] else 'missing'}")
        if args.require_hadoop and not status['available']:
            print('  [FAIL] --require-hadoop set but Hadoop is unavailable.')
            ok = False
        elif not status['available']:
            print('  [INFO] Hadoop mode will report unavailable; local mode is fully functional.')
    except Exception as exc:  # noqa: BLE001
        print(f'  [FAIL] could not probe Hadoop: {exc}')
        if args.require_hadoop:
            ok = False

    print('\n' + ('READY' if ok else 'NOT READY'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
