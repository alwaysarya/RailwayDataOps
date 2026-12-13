# PostgreSQL migration

- Status: Phase 2.2-I PostgreSQL adapter and schema migrations are implemented
  and were verified locally against a disposable PostgreSQL 16.15 server. CI
  uses the `postgres:16` image tag (exact patch version not pinned). Phase 2.3
  M1 (read-only preflight and `--dry-run`) and M2 (transactional import and
  `--verify-only`) are implemented. The importer's PostgreSQL integration tests
  are skipped unless `TEST_POSTGRES_URL` points at a disposable database; the
  remaining gate is a green integration run in CI or the target environment.
- Decision: [ADR-0008](../adr/0008-postgresql-metadata-store.md),
  [ADR-0010](../adr/0010-postgresql-type-mapping.md)
- Baseline: SQLite is the default local-development and test store; PostgreSQL
  is the planned production metadata store.

The migration moves **metadata only**. Uploaded CSVs, cleaned output, quarantine
files and generated reports remain on the local filesystem.

## 1. Scope and principles

1. SQLite stays the default when `DATABASE_URL` is unset.
2. A configured PostgreSQL URL is authoritative. The application must not
   silently fall back to SQLite if the URL is malformed or the database is
   unreachable.
3. The public helper API in `backend/core/database.py` is the compatibility
   seam. Services, routes and API response shapes do not change.
4. Schema changes in PostgreSQL use versioned migrations, not startup DDL.
5. Production cutover requires a verified backup, a verified import and a
   rehearsed rollback.
6. The application remains single-instance until the restrictions in section 8
   are removed.
7. Per-dataset ownership is a separate gate (section 9) before public
   multi-user exposure.

## 2. Configuration contract (implemented)

| Setting | Purpose |
| --- | --- |
| `DATABASE_URL` | Backend-only PostgreSQL DSN. Empty means SQLite via `DATABASE_PATH`. |
| `DATABASE_MIGRATION_URL` | Separate migration/owner DSN used only by `scripts/migrate_database.py`. |
| `DATABASE_POOL_MIN` / `DATABASE_POOL_MAX` | Bounded connection pool (default `1`/`10`). |
| `DATABASE_POOL_TIMEOUT` | Seconds to wait for a pooled connection. |
| `DATABASE_CONNECT_TIMEOUT` | Connection establishment timeout. |
| `DATABASE_STATEMENT_TIMEOUT_MS` | Per-statement timeout. |
| `DATABASE_IDLE_TRANSACTION_TIMEOUT_MS` | Kills idle transactions before they pin the pool. |
| `DATABASE_MAX_LIFETIME` / `DATABASE_MAX_IDLE` | Recycle long-lived and idle pooled connections. |
| `DATABASE_SSL_MODE` | `require` or `verify-full`; production validation rejects anything weaker. |
| `DATABASE_MIGRATIONS_REQUIRED` | Production must keep this `true`; startup verifies the schema version. |
| `DATABASE_AUTO_MIGRATE` | Non-production convenience only; rejected in production/staging. |
| `DATABASE_DISABLE_PREPARED_STATEMENTS` | Also forced on for Supabase's transaction pooler (port 6543). |

`BaseConfig.database_backend()` reports `sqlite` or `postgresql`; there is no
second backend switch. A configured but malformed or unreachable PostgreSQL DSN
fails closed — the application never falls back to SQLite.

### 2.1 Applying schema migrations

Schema changes are versioned SQL files under
`backend/core/db/migrations/postgres/`. The application only verifies them; it
never creates tables implicitly.

```text
# Apply all pending migrations with the migration role
DATABASE_MIGRATION_URL=... python scripts/migrate_database.py

# Check without changing anything
DATABASE_MIGRATION_URL=... python scripts/migrate_database.py --status

# Verify the applied version matches the source tree
DATABASE_MIGRATION_URL=... python scripts/migrate_database.py --verify-only
```

A missing, behind, ahead or unknown migration version makes startup fail closed
with `DatabaseMigrationError`. Never run migrations through a transaction pooler.

Rules:

- `DATABASE_URL` is a backend secret. It must never be exposed as
  `VITE_DATABASE_URL`, `NEXT_PUBLIC_DATABASE_URL` or any browser-visible value.
- The Supabase `service_role` key is not a database credential and is never used
  by RailGuard. Use a dedicated PostgreSQL role with `SELECT`, `INSERT`,
  `UPDATE` and `DELETE` for the application, and a separate migration/owner role
  for DDL.
- Do not log the DSN. Diagnostics may report the backend, host and database name
  with the password removed; `/health`, `/ready` and error bodies must not
  contain credentials.
- The frontend continues to receive only `VITE_SUPABASE_URL` and
  `VITE_SUPABASE_ANON_KEY` for Auth.

Connection notes for Supabase:

- Use the direct connection or Supavisor **session mode** for the long-running
  application and for migrations.
- Use transaction pooling only if prepared statements are disabled and no
  session state is required.
- Never run migrations through the transaction pooler.
- Bound the pool to the number of Waitress threads plus background jobs; a pool
  larger than the database connection limit turns load into connection errors.

## 3. Pre-flight, dry-run and verify-only

The migration script has three modes:

```text
# Read-only preflight: validate the source and target, write nothing
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite database/railguard.db \
  --database-url "$DATABASE_URL" \
  --dry-run

# Transactional import (the default when no mode flag is given)
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite database/railguard.db \
  --database-url "$DATABASE_URL"

# Read-only comparison of an existing target with the source
python scripts/migrate_sqlite_to_postgres.py \
  --sqlite database/railguard.db \
  --database-url "$DATABASE_URL" \
  --verify-only
```

`--dry-run` and `--verify-only` must not write to PostgreSQL. The source is
always read through a consistent, read-only snapshot; the original file's
SHA-256 is recorded before and after to prove it was not mutated.

Only an explicitly disposable target is accepted. Supabase hosts and
transaction poolers are always refused, and a non-loopback server needs the
deliberate `--allow-remote-target` acknowledgement. The DSN is never printed;
usernames, passwords and query parameters are redacted from every message.

Exit codes: `0` when the operation passes, `1` when it fails or the preflight
reports an aborting finding, and `2` for a usage or configuration error.

`--repair` opts into only the normalisations the preflight classified as
repairable (`JOB-EXECUTION-MODE-MISSING`, `VALUE-BOOLEAN-TEXT`,
`VALUE-EMPTY-PATH`, `VALUE-FLOAT-INTEGER`, `VALUE-NUMERIC-TEXT`). It is never
implied. `--truncate-target` is destructive and is only valid for an import; it
replaces all seven contract tables in the same transaction.

### 3.1 Source inventory

- SQLite `PRAGMA integrity_check` result.
- Per-table row counts for all seven tables.
- Schema comparison against the expected PostgreSQL schema version.
- Presence of unexpected columns, missing required columns and duplicate
  primary keys.

### 3.2 Referential and uniqueness checks

- `reports.dataset_id` and `reports.job_id` values that do not exist in
  `datasets` / `jobs` (the SQLite schema does not declare these foreign keys).
- `jobs`, `dataset_profiles`, `rule_evaluations` and `anomaly_runs` rows whose
  `dataset_id` is missing.
- More than one `queued` or `running` job for the same `dataset_id`.
- Duplicate `dataset_profiles(dataset_id, source)` and duplicate
  `quality_rules.rule_key` values.

### 3.3 Value checks

- `enabled` and `builtin` values that are not `0` or `1`.
- JSON columns that fail `json.loads` (report the table, row id and column).
- Timestamps that do not parse as ISO-8601 UTC values.
- Numeric columns containing non-numeric text.
- Empty strings in nullable path columns.
- `jobs` rows with no `execution_mode`; the fallback is `mode` when it is
  `hadoop`, otherwise `local`.

Every finding must be printed with a stable identifier and a suggested action.
The dry-run exits non-zero if any finding would abort the import. Findings that
can be repaired with an explicit flag must be listed separately, never fixed
silently.

## 4. Migration execution

The import order respects foreign keys:

1. `datasets`
2. `jobs`
3. `dataset_profiles`
4. `quality_rules`
5. `rule_evaluations`
6. `anomaly_runs`
7. `reports`

Per-row rules:

- Preserve IDs exactly. Existing IDs are 32-character hex strings; do not
  rewrite them as dashed UUIDs in this phase.
- Preserve representations chosen by ADR-0010: timestamps stay ISO text, JSON
  stays text, and `enabled`/`builtin` stay `0`/`1`. JSONB, `timestamptz` and
  `BOOLEAN` conversion requires a separate, explicitly approved phase.
- Reject invalid JSON rather than dropping a row; the dry-run must surface it.
- Do not add report foreign keys during this phase: `reports.dataset_id` and
  `reports.job_id` intentionally have none, and the adapter rejects one.

The importer is transactional:

- The preflight runs first. The import then opens a fresh source snapshot and
  requires its SHA-256 to equal the preflight hash before any target write.
- All inserts run in **one PostgreSQL transaction** under an advisory lock. The
  full row comparison runs inside that transaction; any mismatch or error rolls
  the whole transaction back, so a failed import never leaves partial rows.
- A target that already contains exactly the source snapshot is a successful
  no-op (`status: already-current`). Any other non-empty target is refused with
  `IMP-TARGET-CONFLICT` unless `--truncate-target` is passed, which truncates
  and re-inserts the seven contract tables atomically.
- A post-commit comparison re-reads the target; a concurrent writer makes the
  import exit non-zero so the operator can stop and retry.
- The JSON report records the import order, per-table rows inserted, target
  counts before the import, rollback status and the verification checksums.

Batches are written with `executemany`; the transaction, not the batch size,
provides atomicity. No staging table and no new dependency are required.

## 5. Data verification

Do not cut over until all of the following pass:

### 5.1 Structural

- PostgreSQL migration version matches the expected version.
- All seven tables, primary keys, unique constraints, foreign keys and indexes
  exist.
- `PRAGMA foreign_key_check` equivalent returns no violations.

### 5.2 Row-level

- Per-table row counts match the source.
- Aggregate sums match for the numeric columns declared in
  `backend/core/migration/contract.py` (for example `datasets.file_size`,
  `datasets.row_count`, `anomaly_runs.anomaly_count`,
  `rule_evaluations.rules_total`, and the `0`/`1` flags).
- A deterministic SHA-256 over each table's canonical rows (ordered by `id`,
  checksum version `railguard-migration-checksum-v1`) matches for every table.
  The comparison applies the same ADR-0010 normalisation as the import; a
  mismatch reports the first differing row and column.
- `--verify-only` performs the structural and row-level checks in a verified
  read-only session and reports `verified` or `mismatch`.
- Spot-check the most recent dataset, job, report, profile, evaluation and
  anomaly run by hand.

### 5.3 Application-level

Run the same smoke path against SQLite and PostgreSQL with the same fixture:

1. Sign in / authenticate.
2. Upload a CSV.
3. List and open the dataset.
4. Read the profile.
5. Evaluate quality rules.
6. Run anomaly detection and confirm the cached run is returned.
7. Run a job and inspect its progress/logs.
8. Generate and download a report.
9. Open lineage/history.
10. Delete the dataset and confirm child rows and files are removed.

Compare the JSON responses; timestamps and ordering must be equivalent. Record
the results with the release evidence.

### 5.4 Performance sanity

- List, lineage and report queries use the expected indexes.
- Pool acquisition does not time out under the app's normal thread count.
- Slow queries and pool saturation are visible in logs/metrics before cutover.

## 6. Cutover

1. Announce a maintenance window. The application remains single-instance.
2. Put the application in maintenance mode or stop it. Do not migrate while
   writes are arriving.
3. Take a final SQLite backup with the procedure in
   [Backup and recovery](backup_recovery.md) and verify it with
   `PRAGMA integrity_check`, `PRAGMA foreign_key_check` and row counts.
4. Keep the SQLite database and its backup read-only for the rollback window.
5. Apply PostgreSQL migrations with the migration role.
6. Run the import. It is one transaction: on any error or verification
   mismatch it rolls back and the SQLite source remains authoritative. Stop if
   it exits non-zero; do not retry with `--truncate-target` against production.
7. Run `--verify-only`, then the checks in section 5.
8. Set `DATABASE_URL` (direct or session mode) and start one application
   instance.
9. Confirm `/health` and `/ready` return 200 and the status reports the
   PostgreSQL backend without exposing the DSN.
10. Run the application smoke path in section 5.3.
11. Monitor error rate, job progress, pool usage and slow queries.
12. Record the cutover time, backup path, checksum, migration version and smoke
    results.

If any gate fails, stop and execute the rollback in section 7. Do not "fix
forward" on production data during the first cutover.

## 7. Rollback

### 7.1 Application rollback

1. Stop the application.
2. Unset `DATABASE_URL` (or explicitly select the SQLite backend).
3. Restore the pre-cutover SQLite snapshot and verify it **before** starting.
4. Restore the matching `storage/` and `artifacts/` content if files changed.
5. Start the application and run the smoke checks.

### 7.2 RPO and data loss

Writes made after cutover exist only in PostgreSQL. Rolling back to the SQLite
snapshot **loses every write after the snapshot**. This must be stated and
accepted before cutover.

If that risk is unacceptable, use a longer maintenance window or design a
dual-write/logical-replication phase. Dual-write is deliberately out of scope
for the first migration.

### 7.3 Schema rollback

- Prefer forward-fix migrations over destructive down-migrations.
- The first migration adds tables and constraints; it does not drop SQLite
  data.
- A later, separately approved JSONB/`timestamptz` normalisation would be
  effectively one-way. The verified SQLite snapshot remains the rollback source
  of truth.
- Do not delete the SQLite database, the PostgreSQL database, migration logs or
  backups until the rollback window closes and the owner signs off.

## 8. Single-instance deployment restriction

**Do not run more than one RailGuard application process or container against
the same PostgreSQL database.** PostgreSQL removes the SQLite writer
bottleneck, but the application is not multi-instance safe yet:

| Blocker | Effect with multiple instances |
| --- | --- |
| `init_db()` startup recovery marks **all** `queued`/`running` jobs and `processing` datasets as failed | One instance starting fails another instance's live jobs |
| Jobs run in in-process daemon threads | Job progress, cancellation and logs are local to the process that started the job |
| No job lease, heartbeat or worker claim | A second instance cannot safely take over or avoid duplicate work |
| Raw, processed, quarantine and report files are on the local filesystem | Another instance cannot read the files referenced by the shared metadata |
| Process-local `_WRITE_LOCK` | It does not coordinate instances (PostgreSQL transactions must provide the safety instead) |

Allowed today:

- One Waitress **process** with multiple threads.
- One application container plus nginx.
- Restarting that single instance during a maintenance window.

Required before lifting the restriction:

1. M4 durable job queue/leases and recovery scoped to expired leases only.
2. Graceful shutdown that drains or safely abandons running jobs.
3. Shared object storage, or a deployment model that pins each dataset to the
   instance that owns its files.
4. A database-enforced one-active-job-per-dataset invariant (partial unique
   index) and a `409` path for the loser.
5. A tested concurrent-instance runbook and failure-injection tests.

Until then, a PostgreSQL deployment must still document and enforce
`replicas: 1` / a single app instance. Horizontal scaling is **not** a Phase 2
deliverable.

## 9. Ownership isolation (implemented)

`datasets.owner_id TEXT` is nullable, indexed and populated from the verified
JWT `sub` on upload; both SQLite (legacy `ALTER TABLE` upgrade) and PostgreSQL
(`0001_initial_schema.sql`) carry it. Enforcement lives in
`backend/core/tenancy.py` and the service layer:

1. On upload, `owner_id` comes from the **verified JWT subject only**. Never
   accept an owner from a request body, query parameter or client metadata.
   Explicit owners are reserved for trusted import/migration code.
2. Visibility is enforced for every dataset-scoped path: dataset
   read/list/delete/download, jobs, reports, profiles, evaluations, anomaly
   runs, comparisons, distributed runs and lineage.
3. Cross-user access returns `404`, identical to a missing resource.
4. `owner_id IS NULL` rows (legacy/imported) are invisible to ordinary users.
   Only explicit administrator access or a controlled ownership migration may
   reach them, and each access is audited.
5. Admin override is explicit and audited as `admin_override`; legacy access is
   audited as `legacy-unowned`. Roles remain server-derived from
   `AUTH_ADMIN_USER_IDS`.
6. Background job threads run under a trusted system identity because the job
   was authorised at creation; user-facing job/report reads still re-check the
   parent dataset.
7. Keep custom `quality_rules` global in this phase unless owner-scoped rules
   are explicitly required; document the decision if that changes.
8. RLS is optional defense-in-depth, not a substitute for service checks. A
   backend connecting as the table owner bypasses RLS. If RLS is adopted, use a
   non-owner role and set request claims per transaction.
9. The frontend must never query these tables directly. All data access goes
   through the Flask API using the anon key only for Auth.

The ownership gate is Phase 2.4. Regression tests must prove that a user cannot
reach another user's dataset by guessing an ID, and that every nested resource
inherits the parent dataset's visibility. Public exposure stays blocked until
those tests pass.

## 10. Stop conditions

Abort the migration and keep SQLite authoritative if any of these occur:

- Integrity check or foreign-key check fails on the source or backup.
- The dry-run reports unresolved invalid JSON, duplicate active jobs or orphan
  report references that were not explicitly handled.
- The import did not exit `0`, or `--verify-only` reports a mismatch.
- Row counts or checksums do not match.
- The application cannot start with the PostgreSQL backend or `/ready` fails.
- The smoke suite fails.
- Pool exhaustion or statement timeouts appear during the smoke run.
- Credentials appear in logs, error responses or the frontend bundle.
- More than one application instance is running.

## 11. Related documents

- [ADR-0008: PostgreSQL/Supabase as the production metadata store](../adr/0008-postgresql-metadata-store.md)
- [ADR-0010: PostgreSQL type mapping for Phase 2.2-I](../adr/0010-postgresql-type-mapping.md)
- [ADR-0002: SQLite for single-node metadata](../adr/0002-sqlite-metadata-store.md)
- [Backup and recovery](backup_recovery.md)
- [Roadmap — M7](../engineering/roadmap.md)
- [Capacity and scalability](../architecture/capacity_and_scalability.md)
- [Authentication and authorisation](../security/authentication.md)
