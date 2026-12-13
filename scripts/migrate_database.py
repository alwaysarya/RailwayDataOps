#!/usr/bin/env python3
"""Apply or verify the RailGuard PostgreSQL schema.

This script is the only supported way to create or upgrade PostgreSQL schema
objects. It uses ``DATABASE_MIGRATION_URL`` when available (a dedicated
migration/owner role), otherwise ``--database-url`` or ``DATABASE_URL``. It
never prints the DSN, password or username.

Examples:
    python scripts/migrate_database.py --status
    python scripts/migrate_database.py --verify-only
    python scripts/migrate_database.py --database-url "postgresql://..."
"""
from __future__ import annotations

import argparse
import contextlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.core.db.errors import (  # noqa: E402
    DatabaseConfigurationError,
    DatabaseError,
)
from backend.core.db.migrations import (  # noqa: E402
    apply_migrations,
    migration_status,
    verify_migrations,
)
from backend.core.db.urls import (  # noqa: E402
    is_transaction_pooler,
    parse_database_url,
    redacted_database_url,
)


def _connect(url: str):
    try:
        from psycopg import connect
        from psycopg.rows import dict_row
    except ImportError as exc:  # pragma: no cover - dependency is required
        raise DatabaseConfigurationError(
            'psycopg is required to run PostgreSQL migrations'
        ) from exc
    return connect(
        url,
        connect_timeout=15,
        application_name='railguard-migrate',
        row_factory=dict_row,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Apply or verify RailGuard PostgreSQL migrations.')
    parser.add_argument('--database-url', default=None,
                        help='Migration DSN; defaults to DATABASE_MIGRATION_URL then DATABASE_URL')
    parser.add_argument('--verify-only', action='store_true',
                        help='Only verify that the schema is current')
    parser.add_argument('--status', action='store_true',
                        help='Print migration status without changing anything')
    parser.add_argument('--allow-transaction-pooler', action='store_true',
                        help='Unsafe: allow migrations through a transaction pooler')
    args = parser.parse_args(argv)

    url = (
        args.database_url
        or os.environ.get('DATABASE_MIGRATION_URL')
        or os.environ.get('DATABASE_URL')
        or ''
    ).strip()
    if not url:
        print('ERROR: set DATABASE_MIGRATION_URL or pass --database-url', file=sys.stderr)
        return 2

    try:
        parse_database_url(url)
    except DatabaseConfigurationError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2

    if is_transaction_pooler(url) and not args.allow_transaction_pooler:
        print(
            'ERROR: migrations must not run through a transaction pooler. '
            'Use the direct or session-mode connection.',
            file=sys.stderr,
        )
        return 2

    if not args.database_url and not os.environ.get('DATABASE_MIGRATION_URL'):
        print(
            'WARNING: DATABASE_MIGRATION_URL is not set; using DATABASE_URL. '
            'Production should use a separate migration role.',
            file=sys.stderr,
        )

    print(f'Target: {redacted_database_url(url)}')
    connection = None
    try:
        connection = _connect(url)
        if args.status:
            status = migration_status(connection)
            print(f"Latest:  {status['latest']}")
            print(f"Applied: {', '.join(status['applied']) or '(none)'}")
            print(f"Pending: {', '.join(status['pending']) or '(none)'}")
            print(f"Unknown: {', '.join(status['unknown']) or '(none)'}")
            print('Status:  ' + ('CURRENT' if status['up_to_date'] else 'NOT CURRENT'))
            return 0 if status['up_to_date'] else 1
        if args.verify_only:
            applied = verify_migrations(connection)
            print(f'Verified migration version: {applied[-1]}')
            return 0
        applied = apply_migrations(connection)
        print(f'Applied and verified migration version: {applied[-1]}')
        return 0
    except DatabaseError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - driver errors must not leak the DSN
        print(f'ERROR: PostgreSQL operation failed ({type(exc).__name__})', file=sys.stderr)
        return 1
    finally:
        if connection is not None:
            # A close failure must never mask the operation result.
            with contextlib.suppress(Exception):
                connection.close()


if __name__ == '__main__':
    raise SystemExit(main())
