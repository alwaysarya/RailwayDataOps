"""Versioned PostgreSQL migration discovery, application and verification.

The application never creates PostgreSQL tables at startup. Migration SQL lives
in ``migrations/postgres/NNNN_name.sql`` and a small ``schema_migrations`` table
tracks what has been applied. Application startup calls :func:`verify_migrations`
and fails closed when the schema is missing, behind or contains an unknown
version. Applying migrations is an explicit operator action performed with the
migration role (``scripts/migrate_database.py``).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, List, Optional, Sequence, Tuple

from backend.core.db.errors import DatabaseMigrationError

MIGRATIONS_DIR = Path(__file__).resolve().parent / 'migrations' / 'postgres'
MIGRATION_FILENAME_RE = re.compile(r'^(?P<version>\d{4})_(?P<name>[a-z0-9_]+)\.sql$')
TRACKING_TABLE = 'schema_migrations'

# Arbitrary but stable application-wide advisory lock key. The migration role
# holds it for the whole run so two deploys cannot interleave DDL.
MIGRATION_LOCK_ID = 0x5241494C  # "RAIL"

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    path: Path

    def sql(self) -> str:
        return self.path.read_text(encoding='utf-8')


def discover_migrations(directory: Optional[Path] = None) -> Tuple[Migration, ...]:
    """Return migrations in version order, validating names and continuity."""
    root = Path(directory or MIGRATIONS_DIR)
    if not root.is_dir():
        raise DatabaseMigrationError(
            f'PostgreSQL migrations directory is missing: {root.name}'
        )

    migrations: List[Migration] = []
    seen = set()
    for path in sorted(root.glob('*.sql')):
        match = MIGRATION_FILENAME_RE.match(path.name)
        if not match:
            raise DatabaseMigrationError(
                f'Invalid PostgreSQL migration filename: {path.name}'
            )
        version = match.group('version')
        if version in seen:
            raise DatabaseMigrationError(
                f'Duplicate PostgreSQL migration version: {version}'
            )
        seen.add(version)
        migrations.append(Migration(version=version, name=match.group('name'), path=path))

    if not migrations:
        raise DatabaseMigrationError('No PostgreSQL migrations were found')

    expected = [f'{index:04d}' for index in range(1, len(migrations) + 1)]
    actual = [migration.version for migration in migrations]
    if actual != expected:
        raise DatabaseMigrationError(
            'PostgreSQL migration versions must be contiguous from 0001; '
            f'found {", ".join(actual)}'
        )
    return tuple(migrations)


def latest_version(directory: Optional[Path] = None) -> str:
    return discover_migrations(directory)[-1].version


def _row_value(row: Any, key: str) -> Any:
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (IndexError, KeyError, TypeError):
        return row[0]


def _applied_versions(conn: Any) -> List[str]:
    result = conn.execute(
        f'SELECT version FROM {TRACKING_TABLE} ORDER BY version'  # nosec B608 - constant tracking table
    )
    rows = result.fetchall()
    return [str(_row_value(row, 'version')) for row in rows]


def _ensure_tracking_table(conn: Any) -> None:
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {TRACKING_TABLE} (
            version TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def _known_versions(migrations: Sequence[Migration]) -> List[str]:
    return [migration.version for migration in migrations]


def _unknown_applied(
    applied: Iterable[str], migrations: Sequence[Migration]
) -> List[str]:
    known = set(_known_versions(migrations))
    return sorted(version for version in applied if version not in known)


def migration_status(conn: Any, directory: Optional[Path] = None) -> dict:
    """Return a small, DSN-free status payload for operators and tests."""
    migrations = discover_migrations(directory)
    try:
        applied = _applied_versions(conn)
    except Exception:  # noqa: BLE001 - a missing table is the common case
        applied = []
    known = _known_versions(migrations)
    pending = [version for version in known if version not in set(applied)]
    return {
        'latest': known[-1],
        'applied': applied,
        'pending': pending,
        'unknown': _unknown_applied(applied, migrations),
        'up_to_date': applied == known,
    }


def verify_migrations(conn: Any, directory: Optional[Path] = None) -> List[str]:
    """Fail unless the database has exactly the migration versions on disk.

    Returns the applied versions so callers can log the verified version without
    querying again. A missing tracking table, a pending migration, an unknown
    version or out-of-order history is a hard failure.
    """
    migrations = discover_migrations(directory)
    known = _known_versions(migrations)
    try:
        applied = _applied_versions(conn)
    except Exception as exc:  # noqa: BLE001 - normalize driver errors
        raise DatabaseMigrationError(
            'PostgreSQL schema is missing; apply migrations with '
            'scripts/migrate_database.py before starting the application'
        ) from exc

    unknown = _unknown_applied(applied, migrations)
    if unknown:
        raise DatabaseMigrationError(
            'PostgreSQL schema has unknown migration version(s): '
            + ', '.join(unknown)
        )
    if applied != known:
        pending = [version for version in known if version not in set(applied)]
        if pending:
            raise DatabaseMigrationError(
                'PostgreSQL schema is behind; pending migration(s): '
                + ', '.join(pending)
                + '. Apply them with scripts/migrate_database.py'
            )
        raise DatabaseMigrationError(
            'PostgreSQL migration history is inconsistent with the source tree'
        )
    return applied


def _commit_if_needed(conn: Any) -> None:
    """Commit an implicit/read transaction unless the caller is in autocommit.

    ``psycopg`` starts a transaction on the first ``execute`` when autocommit is
    off. Whole schema creation must not be silently rolled back when the
    migration connection closes, so each phase is committed explicitly.
    """
    if not bool(getattr(conn, 'autocommit', True)):
        conn.commit()


def apply_migrations(
    conn: Any,
    directory: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
) -> List[str]:
    """Apply every pending migration in order, then verify the result.

    The caller owns the connection and must use the migration/owner role. The
    advisory lock is session-scoped so concurrent deployers serialize, and the
    lock is released in ``finally`` even when a migration fails. All pending
    migrations are applied atomically: a failure rolls the whole batch back.
    """
    log = logger or _LOGGER
    migrations = discover_migrations(directory)

    # Acquiring a session advisory lock opens an implicit transaction when
    # autocommit is off; end it so the migration batch below is a real
    # transaction rather than a savepoint that could be rolled back later.
    conn.execute('SELECT pg_advisory_lock(%s)', (MIGRATION_LOCK_ID,))
    _commit_if_needed(conn)
    try:
        with conn.transaction():
            _ensure_tracking_table(conn)
            applied = _applied_versions(conn)
            unknown = _unknown_applied(applied, migrations)
            if unknown:
                raise DatabaseMigrationError(
                    'PostgreSQL schema has unknown migration version(s): '
                    + ', '.join(unknown)
                )

            applied_set = set(applied)
            pending = [
                migration
                for migration in migrations
                if migration.version not in applied_set
            ]
            for migration in pending:
                conn.execute(migration.sql())
                conn.execute(
                    f'INSERT INTO {TRACKING_TABLE} (version, name) VALUES (%s, %s)',  # nosec B608 - constant tracking table
                    (migration.version, migration.name),
                )
                log.info(
                    'Applied PostgreSQL migration %s_%s',
                    migration.version,
                    migration.name,
                )

        verified = verify_migrations(conn, directory)
        _commit_if_needed(conn)
        log.info(
            'PostgreSQL schema is at migration %s',
            verified[-1] if verified else 'unknown',
        )
        return verified
    finally:
        try:
            conn.execute('SELECT pg_advisory_unlock(%s)', (MIGRATION_LOCK_ID,))
            _commit_if_needed(conn)
        except Exception:  # noqa: BLE001 - never mask the original failure  # nosec B110 - preserve the original migration failure
            pass


__all__ = [
    'MIGRATION_LOCK_ID',
    'MIGRATIONS_DIR',
    'Migration',
    'TRACKING_TABLE',
    'apply_migrations',
    'discover_migrations',
    'latest_version',
    'migration_status',
    'verify_migrations',
]
