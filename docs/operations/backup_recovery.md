# Backup and recovery

RailGuard supports two metadata stores. `scripts/backup_storage.py` covers the
**SQLite** store used by the local single-node default and by local
development; this document describes that path in detail. A staging or
production deployment that runs PostgreSQL must use the PostgreSQL procedure in
[section 7](#7-postgresql-backup-and-restore) instead — the SQLite archive
tooling refuses a PostgreSQL URL rather than producing a misleading backup.

The database is runtime data. It is git-ignored and is **not** replaced by
`git pull` or a container rebuild.

## 1. What must be backed up

| Target | Default location | Why |
| --- | --- | --- |
| Metadata database | `DATABASE_PATH` (default `database/railguard.db`) | Datasets, jobs, reports, profiles, rules, evaluations, anomaly runs |
| Uploaded and processed files | `storage/` | Raw CSVs, cleaned output, interim and quarantine files |
| Reports and exports | `artifacts/reports/`, `artifacts/exports/` | Generated CSV/JSON/PDF files |
| Manifests | `artifacts/manifests/` | Run and export manifests |
| Configuration | `configs/` and the deployment environment | Runtime settings; secrets live in `.env`, not in git |

Root-level `uploads/`, `output/` and `state_backup/` are intentionally **not**
included in the automated archive. The application writes active uploads to
`storage/raw` (the configured upload directory) and generated outputs under
`artifacts/`; the root-level folders are legacy/manual locations and
`state_backup/` may contain local secrets. Back them up manually only after
reviewing their contents.

`scripts/backup_storage.py` creates a timestamped, verified archive in
`backups/` by default. It snapshots the live database through SQLite's online
backup API - so no `-wal`/`-shm` sidecar has to be archived - and adds
`storage/`, `artifacts/reports/`, `artifacts/exports/`,
`artifacts/manifests/` and `configs/`. Secrets (`.env`, private keys,
credentials) are excluded, and the finished archive is re-opened and fully
verified before success is reported.

```powershell
python scripts/backup_storage.py
python scripts/backup_storage.py --output-dir D:\railguard-backups
```

## 2. Consistent SQLite backup

### 2.1 Preferred: stop writes and use the SQLite backup API

Stop the application first. This is the simplest, safest option for a
maintenance window or before a migration.

```powershell
$db = "database\railguard.db"
$backup = "backups\railguard_$(Get-Date -Format yyyyMMdd_HHmmss).db"

python -c "import sqlite3, pathlib; src=sqlite3.connect(r'$db'); pathlib.Path(r'backups').mkdir(exist_ok=True); dst=sqlite3.connect(r'$backup'); src.backup(dst); dst.close(); src.close()"
```

The backup API copies a consistent snapshot even when the source is in WAL mode.
Use a destination that is new or intentionally overwritten; never point the
destination at the live database.

### 2.2 Online: backup API while the application is running

The SQLite backup API is safe against a live writer. It restarts automatically
if the source changes during the copy, so the result is a consistent snapshot.
Run the same backup command without stopping the application; the API handles
concurrent changes.

Do **not** copy only `railguard.db` while the app is running. Committed pages
may still be in `railguard.db-wal`, so a raw file copy can lose recent writes or
capture a torn database.

### 2.3 SQLite CLI alternative

If the `sqlite3` CLI is available:

```text
sqlite3 database/railguard.db ".backup 'backups/railguard.db'"
```

For a read-only, defragmented snapshot (SQLite 3.27+), `VACUUM INTO` also works:

```text
sqlite3 database/railguard.db "VACUUM INTO 'backups/railguard.db'"
```

`VACUUM INTO` fails if the destination exists. Neither command needs the
application stopped, but the CLI must be able to read the database and its WAL
files.

### 2.4 Docker deployment

The Compose deployment keeps the database in the `database` volume. The
procedure in [`DEPLOYMENT.md`](../../DEPLOYMENT.md) uses the same backup API
inside the container:

```bash
docker compose exec -T railguard python -c "import sqlite3; s=sqlite3.connect('/app/database/railguard.db'); d=sqlite3.connect('/app/database/railguard.backup.db'); s.backup(d); d.close(); s.close()"
docker cp railguard:/app/database/railguard.backup.db ./railguard-backup.db
docker compose exec -T railguard rm -f /app/database/railguard.backup.db
```

Then back up the `storage` and `artifacts` volumes with host tooling.

### 2.5 Automated backup and restore

`backend/core/backup/` implements the tooling behind the two scripts.

- `providers.py` selects the database provider. SQLite uses the online backup
  API. A configured PostgreSQL URL is refused by this script because a correct
  PostgreSQL backup is a logical export (`pg_dump`/managed PITR), documented in
  section 7 — not a file copy.
- `manifest.py` builds the archive manifest: relative path, size and SHA-256 for
  every member, the backup timestamp, database verification results, and the
  files that were deliberately excluded. Secret-content scanning applies to
  configuration-like files; runtime data is never content-scanned.
- `archive.py` writes `railguard_backup_<UTC timestamp>.zip` through a
  `.partial` file (reserved with an exclusive-create name so concurrent runs do
  not collide), then re-opens and verifies CRCs, member set, sizes, digests,
  resource limits and database integrity before renaming it. A failure leaves no
  archive.
- `restore.py` validates the whole archive first (including size/ratio limits),
  rejects path traversal, unsafe members and any file/directory type conflict,
  refuses to overwrite regular files without `--force`, and stages writes so a
  failure rolls back.

Flags:

| Command | Flag | Effect |
| --- | --- | --- |
| `scripts/backup_storage.py` | `--output-dir` | Destination directory; must be outside the archived roots |
| | `--database` | SQLite file to snapshot (default `DATABASE_PATH`) |
| | `--database-url` | Only SQLite is supported; PostgreSQL is refused |
| `scripts/restore_storage.py` | `--force` | Explicit confirmation to overwrite existing regular files |
| | `--dry-run` | Validate and report the plan without writing |
| | `--allow-unverified-legacy` | Accept an archive that genuinely has no `manifest.json` (CRC/path/limit/SQLite checks only) |

Limits (env, conservative defaults): `RAILGUARD_BACKUP_MAX_MEMBERS` (100000),
`RAILGUARD_BACKUP_MAX_MEMBER_BYTES` (4 GiB),
`RAILGUARD_BACKUP_MAX_TOTAL_BYTES` (20 GiB),
`RAILGUARD_BACKUP_MAX_COMPRESSION_RATIO` (200). Limits are checked before
extraction and enforced again while bytes are streamed.

Both scripts exit `0` on success and `1` on any failure; a failure never prints
a success message. Backups are written to `backups/` (git-ignored) by default,
outside the archived directories, with `.env` and key material excluded. No new
dependency is required: the implementation uses the standard library only.

Recovery limitation: the staged restore rolls back in-process write failures and
surfaces rollback errors; it is **not** a crash/power-loss atomic transaction.
If a restore is interrupted mid-commit, stop the application and restore the
last verified archive into a clean tree.

## 3. Integrity verification

Verify every backup before trusting it. Open the **backup file**, not the live
database, and use a read-only connection.

```powershell
@'
import sqlite3

c = sqlite3.connect("file:backups/railguard.db?mode=ro", uri=True)
print("integrity:", c.execute("PRAGMA integrity_check").fetchone()[0])
print("foreign keys:", c.execute("PRAGMA foreign_key_check").fetchall())
print("tables:", c.execute(
    "SELECT name FROM sqlite_master "
    "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
).fetchall())
c.close()
'@ | python -
```

Expected results:

- `PRAGMA integrity_check` returns exactly `ok`.
- `PRAGMA foreign_key_check` returns no rows.
- The seven application tables are present: `anomaly_runs`, `dataset_profiles`,
  `datasets`, `jobs`, `quality_rules`, `reports`, `rule_evaluations`.

For a stronger check, compare row counts with the source when both are available:

```sql
SELECT 'datasets', COUNT(*) FROM datasets
UNION ALL SELECT 'jobs', COUNT(*) FROM jobs
UNION ALL SELECT 'reports', COUNT(*) FROM reports
UNION ALL SELECT 'dataset_profiles', COUNT(*) FROM dataset_profiles
UNION ALL SELECT 'quality_rules', COUNT(*) FROM quality_rules
UNION ALL SELECT 'rule_evaluations', COUNT(*) FROM rule_evaluations
UNION ALL SELECT 'anomaly_runs', COUNT(*) FROM anomaly_runs;
```

Record the backup path, size, checksum and verification result in the operations
log. Store at least one copy off the host and outside the repository.

## 4. Restore procedure

The supported path is the verified restore command. It validates the archive
before writing, refuses to overwrite without explicit confirmation and rolls
back a failed restore:

```powershell
python scripts/restore_storage.py backups\railguard_backup_20260101_120000.zip --dry-run
python scripts/restore_storage.py backups\railguard_backup_20260101_120000.zip --force
```

Stop the application first. The manual procedure below is the equivalent
fallback if the script cannot be used.

1. Stop the application (or put it in maintenance mode). Do not restore under a
   live writer.
2. Keep the current database file; rename it instead of deleting it.
3. Verify the backup with the checks in section 3 **before** restoring.
4. Copy the verified backup to `DATABASE_PATH` and restore the matching
   `storage/` and `artifacts/` content from the same archive.
5. Check ownership and file permissions on the restored files.
6. Start the application and run the smoke checks: `/health`, `/ready`, dataset
   list, one dataset detail, one report download, and a lineage view.
7. Record the restore in the incident/operations log.

Docker restore:

```bash
docker compose stop railguard
docker cp ./railguard-backup.db railguard:/app/database/railguard.db
docker compose start railguard
```

The restore must use files from the same backup set. Restoring a database from
one timestamp with report files from another produces rows that point at missing
files.

## 5. Retention and limits

- There is no automated backup schedule yet. This is tracked in M7/M9; run the
  backup before every migration, deployment and destructive operation.
- Keep multiple generations (for example daily for a week, weekly for a month)
  and at least one off-host copy.
- Backups are not encrypted by the application. Encrypt archives at rest or rely
  on host/volume encryption.
- The current database contains no passwords; Supabase stores credentials.
  It does contain operational data and absolute file paths, so treat it as
  sensitive.
- Never commit a backup, `.db` file or `.env` to git.

## 7. PostgreSQL backup and restore

Use this procedure when `DATABASE_URL` points at PostgreSQL (staging or
production). It replaces the SQLite archive for the metadata store; the
`storage/`, `artifacts/reports/`, `artifacts/exports/` and `artifacts/manifests/`
file trees are still backed up as files.

Do not restore over a live database. Do not restore a SQLite file into
PostgreSQL, or a PostgreSQL dump into SQLite.

### 7.1 Logical backup

`pg_dump` must be the same major version as the server (or newer). Use the
migration/owner role from `DATABASE_MIGRATION_URL`, not an application role.

```bash
# Custom format: compressed, supports selective restore and parallel jobs.
pg_dump --format=custom --no-owner --no-acl \
  --file="railguard_$(date -u +%Y%m%dT%H%M%SZ).dump" \
  "$DATABASE_MIGRATION_URL"

# Plain SQL fallback (human-readable, larger).
pg_dump --format=plain --no-owner --no-acl \
  --file="railguard_$(date -u +%Y%m%dT%H%M%SZ).sql" \
  "$DATABASE_MIGRATION_URL"
```

`--no-owner --no-acl` keeps the dump portable: restore grants are applied by the
deployment, not baked into the archive. Never commit a dump or paste its DSN.

Managed PostgreSQL (including Supabase) additionally offers continuous backups
and point-in-time recovery. Confirm the retention window in the provider console
before cutover; a logical dump on disk is still required as the portable copy.

### 7.2 Verify the dump before trusting it

```bash
pg_restore --list railguard_YYYYmmddTHHMMSSZ.dump > /dev/null && echo "archive readable"
```

Then restore into a scratch database (never the target) and compare:

```bash
createdb railguard_verify
pg_restore --no-owner --no-acl --dbname=railguard_verify railguard_YYYYmmddTHHMMSSZ.dump
psql -d railguard_verify -c "SELECT version FROM schema_migrations ORDER BY version;"
psql -d railguard_verify -c "SELECT 'datasets', count(*) FROM datasets
  UNION ALL SELECT 'jobs', count(*) FROM jobs
  UNION ALL SELECT 'reports', count(*) FROM reports
  UNION ALL SELECT 'dataset_profiles', count(*) FROM dataset_profiles
  UNION ALL SELECT 'quality_rules', count(*) FROM quality_rules
  UNION ALL SELECT 'rule_evaluations', count(*) FROM rule_evaluations
  UNION ALL SELECT 'anomaly_runs', count(*) FROM anomaly_runs;"
psql -d railguard_verify -c "SELECT count(*) FROM datasets WHERE owner_id IS NULL;"
dropdb railguard_verify
```

Record the schema version, row counts and the count of `owner_id IS NULL` rows
(legacy rows are invisible to ordinary users, so this number is a release
signal). A dump that restores without `idx_datasets_owner_id` is not a valid
RailGuard backup.

### 7.3 Restore

1. Stop the application (`docker compose stop railguard`, or stop the service).
2. Take a safety dump of the current database even though it is being replaced.
3. Restore into an empty schema; never layer a dump over existing tables.

```bash
psql "$DATABASE_MIGRATION_URL" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
pg_restore --no-owner --no-acl --single-transaction \
  --dbname="$DATABASE_MIGRATION_URL" railguard_YYYYmmddTHHMMSSZ.dump
```

4. Apply or verify migrations: `python scripts/migrate_database.py --verify-only`.
5. Restore the matching `storage/` and `artifacts/` file trees from the same
   backup set. A database from one timestamp with files from another leaves rows
   pointing at missing objects.
6. Start the application and run the smoke checks: `/health`, `/ready`, the
   dataset list, one dataset detail, one report download, one lineage view, and
   a second-user `404` check for the same dataset ID.

### 7.4 Rollback

If the restored database is wrong, restore the safety dump from step 2 the same
way and restart. The file trees from the previous backup set must be restored
with it. Record the drill result in the operations log; an unrehearsed backup is
not a backup.

## 8. Relationship to the PostgreSQL migration

SQLite remains the source of truth for the local single-node default until a
deployment explicitly sets `DATABASE_URL` to PostgreSQL. Once it does:

- The SQLite procedure applies only to the retained SQLite copy and local
  development.
- Do not restore a SQLite file over a live PostgreSQL database.
- Production backups use the `pg_dump` procedure in section 7 (or the managed
  Supabase backup/PITR feature), verified with a restore drill before cutover.

See [PostgreSQL migration](postgresql_migration.md) for the cutover and rollback
sequence.
