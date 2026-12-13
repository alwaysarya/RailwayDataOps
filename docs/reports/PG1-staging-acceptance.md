# PostgreSQL staging acceptance (PG1)

- Date: 2026-12-14 (host timezone Asia/Calcutta)
- Scope: PostgreSQL migrations, SQLite → PostgreSQL import, data integrity,
  rollback safety, logical backup/restore, PostgreSQL adapter/tenant parity
- Target: **newly created, isolated, disposable PostgreSQL 19.0 cluster** on
  `127.0.0.1:55432`; the pre-existing `postgresql-x64-19` service was not used
  or modified
- Status: **PASS for the disposable staging acceptance**
- Production readiness: **not claimed**; see section 8

No commit, tag, deployment, schema rollback or production access was performed.
Everything below was produced from the working tree (`HEAD 9e67f2c`).

## 1. Environment and isolation

| Item | Value |
| --- | --- |
| Server | PostgreSQL 19.0, official Windows binaries in `C:\Program Files\PostgreSQL\19\bin` |
| Cluster | Fresh `initdb` data directory under the approved temp area, deleted after the run |
| Endpoint | `127.0.0.1:55432` only (`listen_addresses='127.0.0.1'`) |
| Auth | `trust` on loopback for this throw-away cluster; no password invented or stored |
| Databases | `railguard_acceptance` (migrations + import) and two restore targets (`railguard_restore`, `railguard_restore_plain`) |
| Driver | psycopg 3.3.10; Python 3.12; SQLite 3.49.1 |
| Docker | Not installed; the documented container procedure was replaced with local binaries under the same isolation rules |
| Existing service | `postgresql-x64-19` remained **Running**, untouched; its data directory was never opened |
| Disposable process | `postgres.exe -D <temp>/rg-pg-acceptance-20261214a/data -p 55432` (PID 3360) |

All target DSNs used `railguard@127.0.0.1:55432`; CLI output redacts user,
password and query parameters. The cluster, its two disposable databases and the
temp data directory were stopped and deleted at the end of the run.

## 2. Migration evidence

Commands (through the supported operator CLI):

```powershell
python scripts/migrate_database.py --status
python scripts/migrate_database.py
python scripts/migrate_database.py --status
python scripts/migrate_database.py --verify-only
python scripts/migrate_database.py              # idempotent re-apply
```

| Step | Result |
| --- | --- |
| Status before | Latest `0001`, applied `(none)`, pending `0001`, **NOT CURRENT** (exit 1) |
| Apply | `Applied and verified migration version: 0001` (exit 0) |
| Status after | Latest `0001`, applied `0001`, pending `(none)`, **CURRENT** (exit 0) |
| Verify-only | `Verified migration version: 0001` (exit 0) |
| Re-apply | Exit 0; no duplicate history; still `0001` |

Schema inspected directly from `information_schema` / `pg_indexes`:

- 8 base tables: `datasets`, `jobs`, `reports`, `dataset_profiles`,
  `quality_rules`, `rule_evaluations`, `anomaly_runs`, `schema_migrations`.
- Primary keys on all 8 tables (`schema_migrations.version` included).
- Foreign keys: `jobs`, `dataset_profiles`, `rule_evaluations` and
  `anomaly_runs` → `datasets(id)`. `reports` intentionally has **no** foreign
  key, matching SQLite and ADR-0010.
- Indexes (17 total) include `idx_datasets_owner_id`, `idx_jobs_dataset`,
  `idx_profiles_dataset`, `idx_rules_dimension`,
  `idx_rule_evaluations_dataset`, `idx_anomaly_runs_dataset`,
  `uq_dataset_profiles_dataset_source` and `quality_rules_rule_key_key`.
- `schema_migrations` row: `0001 | initial_schema | 2026-12-14 01:27:26.920394+05:30`.

## 3. Import evidence

A representative SQLite snapshot was created with the project's own
`SQLiteAdapter` (20 rows total): 3 datasets (two owned, one legacy `owner_id
IS NULL`), 3 jobs (local, Hadoop, queued/NULL progress), 3 profiles, 3 rules
(0/1 `enabled`/`builtin`), 3 evaluations, 2 anomaly runs and 3 reports. It
included Unicode text, multiline logs, JSON with deliberate key order/whitespace,
floats, integers and both ISO-8601 forms (`...T...+00:00` and `YYYY-MM-DD
HH:MM:SS`).

Source SHA-256: `8fd0d4a92633d17cef9d7929f67257125195bdffb9415c18014c4df6d77b53a8`
(source unchanged before and after every operation).

| Step | Result |
| --- | --- |
| `--dry-run` preflight | `READY FOR M2`; 0 errors, 0 repairable, 0 warnings; integrity `ok`; 0 foreign-key violations; target reachable/read-only verified; **no writes** |
| Import | **COMMITTED**, verdict **PASS**; 7/7 tables matched; 20 source rows; checksum `railguard-migration-checksum-v1`; rows inserted `datasets=3, jobs=3, dataset_profiles=3, quality_rules=3, rule_evaluations=3, anomaly_runs=2, reports=3` |
| `--verify-only` | **VERIFIED**, verdict **PASS**; 7/7 tables matched |
| Repeat import | **ALREADY CURRENT**, verdict **PASS**; only warning `IMP-ALREADY-CURRENT`; no rows written |

An independent checker (not the importer's verification) compared every column
of every row in both databases: **20/20 rows identical**, all source/target
columns match, and **zero** orphan rows for `jobs`, `dataset_profiles`,
`rule_evaluations`, `anomaly_runs`; `reports` references (which have no FK) were
also checked and had zero orphans. Primary-key uniqueness held.

Representation checks all passed:

- IDs remain 32-character TEXT (not rewritten to UUID).
- Timestamps remain TEXT and byte-identical to the source.
- JSON remains TEXT with key order and whitespace preserved (including
  `params_json`, `summary_json`, `config_json`, `columns_json`, `schema_json`).
- `enabled`/`builtin` are SMALLINT `0`/`1`, not Python booleans.
- Numerics round-trip (`0.875`, `1.25`, `100.0`, `2.5`, `1000`).
- Unicode names, multiline logs and `owner_id` values (`user-a`, `NULL`,
  `user-b`) are preserved.

## 4. Rollback evidence

A `BEFORE INSERT` trigger on `reports` was installed to fail the final table of a
deliberate `--truncate-target` re-import (the harshest case: the truncate and the
first six table inserts already executed inside the transaction).

| Check | Result |
| --- | --- |
| Injected import verdict | `FAIL` |
| Operation status | `failed`, `committed=false`, `rolled_back=true` |
| Finding | `IMP-FAILED` |
| Row counts after failure | Identical to pre-failure counts (`3/3/3/3/3/2/3`) |
| `--verify-only` after failure | `PASS`, `matched=true` |
| Trigger removed, clean import | `PASS`, `already-current`; counts unchanged |

The transaction rollback therefore restored both the truncate and every earlier
insert; no partial snapshot leaked.

## 5. Backup and restore evidence

Both documented formats were exercised (`docs/operations/backup_recovery.md`
§7.1–7.2), each restored into its **own** empty disposable database:

| Artifact | Size | SHA-256 |
| --- | --- | --- |
| `pg_dump --format=custom --no-owner --no-acl` | 18,301 bytes | `0ea87406bcb55adf261eec9b36fb85c0f50dc5f4c756b12a88883a7b7fad4acc` |
| `pg_dump --format=plain --no-owner --no-acl` | 15,635 bytes | `7e9c1c414fbdcc3867b414f22b7cdc691ce03aa20314f7dd341e0b303bb7fb30` |

- `pg_restore --list` read the custom archive successfully (37 TOC entries).
- Custom restore: `pg_restore --no-owner --no-acl --single-transaction --dbname=railguard_restore` exit 0.
- Plain restore: `psql -v ON_ERROR_STOP=1 -f` into `railguard_restore_plain` exit 0.
- `migrate_database.py --verify-only` reported `0001` on **both** restored databases.
- Direct comparison of each restored database with the source: tables, indexes
  and foreign keys identical; row counts identical; **every row identical** for
  all eight tables including `schema_migrations`.

No schema rollback script is required or supported for `0001`; the disposable
database is the rollback. Production rollback remains the verified cutover plan
in `docs/operations/postgresql_migration.md` §7.

## 6. Test evidence

| Gate | Result |
| --- | --- |
| `pytest -q -ra tests/database tests/migration` with `TEST_POSTGRES_URL` | **162 passed, 0 skipped** (22.18s) |
| PostgreSQL-only acceptance pair (`test_postgres_integration.py`, `test_migration_postgres_integration.py`) | **14 passed** (9.57s) — migrations, schema parity, placeholders, tenancy SQL, JSON/booleans, upsert, rowcount/DDL, pool recovery, startup recovery, fail-closed startup, auto-migrate, import/verify/idempotency/drift/rollback |
| Full suite `pytest -q -ra` with `TEST_POSTGRES_URL` | **581 passed, 2 skipped** (245.50s) |
| `python scripts/security_scan.py` | Bandit, pip-audit and detect-secrets: **no findings** (exit 0) |

Skips are unchanged pre-existing environment limits:

- `tests/backup/test_backup_restore.py`: symlinks are not permitted on Windows.
- `tests/test_distributed.py`: HDFS/YARN daemons are not running on this host.

Four pre-existing `datetime.utcnow()` deprecation warnings appeared; none are
PostgreSQL-related and none failed.

No product failure occurred. One defect in the **independent checker script**
initially failed a numeric assertion because it queried the wrong
`quality_rules` row; the query was corrected to the intended rule and the
checker then passed. It was a test-script bug, not a data defect — the row-by-row
comparison already covered that value.

## 7. Safety and Git confirmation

- The existing `postgresql-x64-19` service stayed **Running**; no service was
  stopped, reconfigured or deleted. Its data directory was not used.
- Only the new cluster on port 55432 was touched, and only the three databases
  created for this run existed in it. Nothing else ran on that port.
- No production, shared, Supabase or unknown database was contacted.
- No credentials were invented or printed; loopback trust auth was used for the
  throw-away cluster and output DSNs were redacted.
- Git: `HEAD 9e67f2c`; **0 staged files**; the 71 modified and 13 untracked
  pre-existing paths were preserved. This report (and the documentation status
  updates in §9) are the only additions; nothing was staged, committed, pushed,
  reset, cleaned or rebased.
- All temp artifacts and the cluster data directory were disposable and were
  removed at teardown.

## 8. Not executed here (external or unavailable)

| Item | Reason |
| --- | --- |
| Optional §6 end-to-end API smoke on PostgreSQL with a real access token | No staging identity provider credentials or allow-listed identities. Adapter-level startup recovery, ownership predicates, JSON/boolean round-trip and upsert are covered by the 14 live PostgreSQL tests |
| Docker/Compose PostgreSQL run | Docker CLI not installed; an equivalent isolated local cluster was used instead |
| CI `postgres` job against `postgres:16` | CI was not run in this session |
| Supabase session, TLS, DNS, registry, monitoring, managed PITR | Not provisioned; no credentials supplied |
| Restore drill on a real staging database and independent security review | Outside this disposable local scope |

This run proves the PostgreSQL code path, not public production readiness.

## 9. Verdict and next milestone

**PASS** for disposable PostgreSQL staging acceptance:

- migrations apply, verify and re-apply idempotently at `0001` with the expected
  tables, primary keys, foreign keys and indexes;
- SQLite → PostgreSQL import is transactional, checksum-verified, representation-
  preserving and idempotent (20/20 rows, 7/7 tables);
- an injected mid-import failure rolls back the truncate and every insert;
- custom and plain logical backups restore into fresh databases with identical
  schema and data and verify at `0001`;
- live PostgreSQL adapter/tenant tests and the full suite pass.

**Next recommended milestone:** provision a real staging PostgreSQL instance
(owner/migration role, TLS, backups/PITR), run the CI `postgres` job and the
documented §6 API smoke with a staging identity provider, then perform one
staging restore drill before the production cutover rehearsal.
