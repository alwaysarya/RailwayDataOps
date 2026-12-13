# PostgreSQL disposable acceptance

Goal: prove the PostgreSQL code path (migrations, adapter parity, ownership
predicates and the transactional importer) against a **throw-away** database
before any staging or production cutover. Nothing in this procedure touches a
shared, staging or production database.

Status: **executed and passed on 2026-12-14** against a fresh, isolated
disposable PostgreSQL 19.0 cluster created from the locally installed binaries
(Docker is not available on that host). See
[PG1 staging acceptance](../reports/PG1-staging-acceptance.md) for commands and
evidence: migrations `0001`, 20-row import with 7/7 checksum matches, injected
rollback, custom and plain backup/restore, and `581 passed, 2 skipped` for the
full suite.

The follow-up run **PG2** added the PostgreSQL-backed API, authentication and
two-user tenant-isolation acceptance on the same disposable-cluster approach
(port 55433): **57/57 HTTP checks and 64/64 semantic checks passed**, plus
fail-closed startup and a repeatable `tests/database/test_postgres_api_acceptance.py`
suite. See [PG2 real staging readiness](../reports/PG2-real-staging-readiness.md).
Real staging and real Supabase-token acceptance remain external.

The same suite also runs in CI (`postgres` job in `.github/workflows/ci.yml`,
`postgres:16` service container).

## 1. Safety rules

- Do not run these steps against a database you did not create for this run.
- Every test creates a randomly named schema and drops it afterwards; the
  adapter is never allowed to fall back to SQLite.
- Keep the disposable instance isolated from any pre-existing container. Do not
  stop, delete or reuse containers you did not start.
- Do not point `DATABASE_MIGRATION_URL` at a shared database. The importer
  truncates and rewrites target tables when told to.

## 2. Start an isolated instance

```bash
# Random host port, no persistent volume: deleting the container deletes all data.
docker run -d --rm --name railguard-pg-acceptance \
  -e POSTGRES_USER=railguard \
  -e POSTGRES_PASSWORD=railguard_acceptance_only \
  -e POSTGRES_DB=railguard_acceptance \
  -p 127.0.0.1:55432:5432 \
  postgres:16

# Wait for readiness
until docker exec railguard-pg-acceptance pg_isready -U railguard -d railguard_acceptance; do
  sleep 1
done
```

`railguard_acceptance_only` is a throw-away local credential, not a secret and
never reused outside this container.

If Docker is unavailable, use the installed PostgreSQL binaries instead:
`initdb` a **new** data directory under a throw-away temp path with
`--auth-host=trust`, set `listen_addresses='127.0.0.1'` and a free loopback
port, start it with `pg_ctl`, and create throw-away databases with `createdb`.
The isolation rules are the same: never reuse an existing cluster or database,
keep the server loopback-only, and stop it and delete the data directory
afterwards. PG1 used this route.

## 3. Point the suite at it

```bash
export TEST_POSTGRES_URL='postgresql://railguard:railguard_acceptance_only@127.0.0.1:55432/railguard_acceptance'  # pragma: allowlist secret
export DATABASE_MIGRATION_URL="$TEST_POSTGRES_URL"
```

Never commit these values; never put them in `.env` for a deployed environment.

## 4. Apply and verify migrations

```bash
python scripts/migrate_database.py
python scripts/migrate_database.py --verify-only
```

Expected: `0001` is applied (it already contains `datasets.owner_id` and
`idx_datasets_owner_id`), and the verify command reports the current version
with no pending migrations.

## 5. Run the PostgreSQL acceptance suites

```bash
python -m pytest -q tests/database tests/migration
```

What must pass:

| Area | Evidence |
| --- | --- |
| Migration runner | `0001` applied once, idempotent re-run, fail-closed when the schema is missing |
| Schema parity | Tables, foreign keys (no FK on `reports`), indexes including `idx_datasets_owner_id` |
| Type round-trip | JSON text, integer booleans, timestamps |
| Startup recovery | Interrupted jobs become `failed` with the restart message |
| Tenant isolation | `test_dataset_ownership_is_enforced_through_postgres_queries`: owner sees own rows, foreign and legacy rows raise `404`, system caller sees all |
| API authentication | `test_postgres_api_acceptance.py`: real guard with two users + admin, `401`/`403`/`200` matrix, role derived from server-side allow-lists |
| API tenant isolation | `test_postgres_api_acceptance.py`: cross-tenant read/download/process/report/delete return `404`, listing and pagination stay scoped, admin override is audited |
| Importer | Transactional import, idempotent rerun, drift refusal, checksum verification, rollback on failure |

## 6. Optional end-to-end smoke on the PostgreSQL backend

```bash
export DATABASE_URL="$TEST_POSTGRES_URL"
export DATABASE_MIGRATIONS_REQUIRED=true
export DATABASE_AUTO_MIGRATE=false
python scripts/start_production.py --port 5050
```

Then, with a valid access token from the staging identity provider:

```bash
curl -fsS http://127.0.0.1:5050/health
curl -fsS http://127.0.0.1:5050/ready
curl -fsS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:5050/api/v1/datasets
```

Upload a small CSV through the SPA, run one cleaning job, generate one report,
then confirm a second allow-listed user receives `404` for that dataset ID.

## 7. Tear down

```bash
unset TEST_POSTGRES_URL DATABASE_MIGRATION_URL DATABASE_URL
docker stop railguard-pg-acceptance     # --rm removes the container and its data
```

## 8. Evidence to record

- Date, host and PostgreSQL image tag.
- `pytest` summary (passed/skipped counts) and the migration version.
- Any skipped test with the reason (for example a Windows symlink limitation).
- Whether the end-to-end smoke was executed; if not, why.

## 9. Rollback

The disposable database is the rollback: stop and delete the container. No
schema rollback script is needed or supported for `0001`; production rollback
uses the verified SQLite snapshot and application rollback described in
[PostgreSQL migration](postgresql_migration.md) §7.
