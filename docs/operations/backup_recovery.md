# Backup and recovery

This document covers the SQLite metadata store that RailGuard uses today and in
local development. PostgreSQL/Supabase backup and restore is **not
implemented** in the current build (the provider fails closed); logical-export
support is planned in later Phase 2.5/2.6 migration work. See
[PostgreSQL migration](postgresql_migration.md).

The database file is runtime data. It is git-ignored and is **not** replaced by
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
  API. A configured PostgreSQL URL is refused: a PostgreSQL provider needs a
  logical export (`pg_dump` or a managed equivalent) and is **not implemented**.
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
