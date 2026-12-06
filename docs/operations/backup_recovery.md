# Backup and recovery

This document covers the SQLite metadata store that RailGuard uses today and in
local development. PostgreSQL/Supabase production backups are added in Phase 2.3
and verified before cutover; see
[PostgreSQL migration](postgresql_migration.md).

The database file is runtime data. It is git-ignored and is **not** replaced by
`git pull` or a container rebuild.

## 1. What must be backed up

| Target | Default location | Why |
| --- | --- | --- |
| Metadata database | `DATABASE_PATH` (default `database/railguard.db`) | Datasets, jobs, reports, profiles, rules, evaluations, anomaly runs |
| Uploaded and processed files | `storage/` | Raw CSVs, cleaned output, interim and quarantine files |
| Reports and exports | `artifacts/reports/` | Generated CSV/JSON/PDF files |
| Configuration | `configs/` and the deployment environment | Runtime settings; secrets live in `.env`, not in git |

`scripts/backup_storage.py` zips `database/`, `storage/`,
`artifacts/reports/` and `configs/`. It excludes `*.db-wal` and `*.db-shm`, so it
is **not** a consistent online SQLite backup on its own. Use the procedure below
for the database, then archive the files.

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

For a stronger check, run `PRAGMA quick_check` as well, then compare row counts
with the source when both are available:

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

- There is no automated backup schedule yet. This is tracked in M7/M9.
- Keep multiple generations (for example daily for a week, weekly for a month)
  and at least one off-host copy.
- Backups are not encrypted by the application. Encrypt archives at rest or rely
  on host/volume encryption.
- The current database contains no passwords; Supabase stores credentials.
  It does contain operational data and absolute file paths, so treat it as
  sensitive.
- Never commit a backup, `.db` file or `.env` to git.

## 6. Relationship to the PostgreSQL migration

SQLite remains the source of truth until the Phase 2.5 cutover. Once
`DATABASE_URL` selects PostgreSQL:

- This procedure applies only to the retained SQLite copy and local development.
- Do not restore a SQLite file over a live PostgreSQL database.
- Production backups use `pg_dump` or the managed Supabase backup/PITR feature,
  and must be verified with a restore drill before cutover. Until that runbook
  exists, the migration is not complete.

See [PostgreSQL migration](postgresql_migration.md) for the cutover and rollback
sequence.
