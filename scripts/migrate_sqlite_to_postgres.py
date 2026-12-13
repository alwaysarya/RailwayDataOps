#!/usr/bin/env python3
"""Import, verify or preflight a SQLite -> PostgreSQL migration.

Phase 2.3 M1 implements the read-only preflight (``--dry-run``). M2 adds the
transactional import (no mode flag) and the read-only comparison
(``--verify-only``). The source is always read through a read-only snapshot.
The import runs in one PostgreSQL transaction and rolls back completely if the
post-insert comparison does not match. The DSN is never printed.

Examples:
    python scripts/migrate_sqlite_to_postgres.py --dry-run
    python scripts/migrate_sqlite_to_postgres.py \
        --sqlite database/railguard.db \
        --database-url "$DATABASE_URL"
    python scripts/migrate_sqlite_to_postgres.py \
        --sqlite database/railguard.db \
        --database-url "$DATABASE_URL" --verify-only --json artifacts/migration-verify.json
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.core.migration.cli import main  # noqa: E402


if __name__ == '__main__':
    raise SystemExit(main())
