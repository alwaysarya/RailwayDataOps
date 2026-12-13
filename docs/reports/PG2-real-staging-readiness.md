# Real staging and authentication readiness (PG2)

- Date: 2026-12-14 (host timezone Asia/Calcutta)
- Scope: staging readiness audit, Supabase JWT/tenant acceptance, PostgreSQL-backed
  API acceptance, CI/container readiness audit, backup/recovery readiness
- Target: **newly created, isolated, disposable PostgreSQL 19.0 cluster** on
  `127.0.0.1:55433`; the pre-existing `postgresql-x64-19` service was not used
  or modified
- Status: **disposable/local acceptance PASS; real staging acceptance NOT CLAIMED**
- Previous gate: [PG1 staging acceptance](PG1-staging-acceptance.md)

No tag, deployment, migration of a real database, or production access was
performed. The acceptance run below was produced from the working tree on top of
`HEAD 9e67f2c`; the verified milestone was afterwards published as the
dependency-ordered commits listed in §11.1.

This report deliberately separates what was **executed locally** from what still
**requires real staging infrastructure or a real identity provider**. Nothing in
the "needs real staging" or "blocked" sections is claimed as passed.

## 1. Environment and isolation

| Item | Value |
| --- | --- |
| Server | PostgreSQL 19.0, official Windows binaries in `C:\Program Files\PostgreSQL\19\bin` |
| Cluster | Fresh `initdb` data directory under the approved temp area, deleted after the run |
| Endpoint | `127.0.0.1:55433` only (`listen_addresses='127.0.0.1'`) |
| Auth | `trust` on loopback for this throw-away cluster; no credential invented or stored |
| Databases | `railguard_pg2` (API acceptance), `railguard_pg2_restore` and `railguard_pg2_restore_plain` (restore rehearsal), plus a temporary `railguard_pg2_unmigrated` created and dropped by the fail-closed test |
| Driver | psycopg 3.3.10; Python 3.12 |
| Existing service | `postgresql-x64-19` remained **Running**, untouched; its data directory was never opened |
| Disposable process | `postgres.exe -D <temp>/rg-pg2-acceptance-20261214a/data -p 55433` (PID 21288) |
| Docker | CLI not installed on this host; container work remains CI-only (section 9) |

Isolation rules: only the new cluster on 55433 was touched; only the four
databases created for this run existed in it; no production, shared, Supabase or
unknown database was contacted. Storage and `DATABASE_PATH` were redirected into
the temp base so any accidental SQLite write would appear as a new file (none
did — section 6). DSNs are redacted in all reporting.

## 2. Authentication acceptance (Workstream B)

The real Flask application was started with `create_app('development')`,
`AUTH_REQUIRED=true`, and **no** testing bypass. Access tokens were resolved by
injecting an `AUTH_VERIFIER` callable, so the real guard, allow-list, identity
binding and role-derivation code paths ran; only the external JWKS/IdP call was
replaced. Four throw-away identities were used: `user A`, `user B`, `admin`, and
an `unknown` user that is *not* on the allow-list.

| Check | Expected | Observed | Result |
| --- | --- | --- | --- |
| Missing `Authorization` header | `401` + `WWW-Authenticate: Bearer` | `401`, header `Bearer` | PASS |
| Wrong scheme (`Token abc`) | `401` | `401` | PASS |
| Malformed/invalid token | `401` | `401` | PASS |
| Valid token, user not allow-listed | `403` + `X-RailGuard-Access: denied` | `403`, header `denied` | PASS |
| `/api/v1/auth/me` as user A | `200`, `id`=A, `role=user` | matches | PASS |
| `/api/v1/auth/me` as admin | `200`, `role=admin` | matches | PASS |
| `/api/v1/system/status` as user | `403` | `403` | PASS |
| `/api/v1/system/status` as admin | `200`, `database_backend=postgresql` | matches | PASS |

Role is derived **only** from the server-side `AUTH_ADMIN_USER_IDS` /
`AUTH_ALLOWED_USER_IDS`, never from a client-supplied role claim. The verifier
requires `exp/iat/sub/aud/iss`; the algorithm allow-list is asymmetric-only
(`APPROVED_JWT_ALGORITHMS`) and issuer/audience/expiry are verified by the
production verifier seam. The real JWKS fetch and a real Supabase-issued token
are listed under "needs Supabase identities" in section 10.

## 3. Tenant isolation acceptance (Workstream B/C)

Dataset identity is persisted from the authenticated immutable user ID and is
never serialised to clients (`owner_id` is stripped by the serializer). Foreign,
missing and legacy (`owner_id IS NULL`) resources return `404`, indistinguishable
from a non-existent row.

Cross-tenant attempts by user B against user A's dataset — all returned `404`:

| Operation | Endpoint | Status |
| --- | --- | --- |
| Detail | `GET /api/v1/datasets/<A>` | `404` |
| Quality | `GET /api/v1/datasets/<A>/quality` | `404` |
| Preview | `GET /api/v1/datasets/<A>/preview` | `404` |
| Profile | `GET /api/v1/datasets/<A>/profile` | `404` |
| Original download | `GET /api/v1/datasets/<A>/download/original` | `404` |
| Process (create job) | `POST /api/v1/jobs` (`dataset_id=<A>`) | `404` |
| Read job | `GET /api/v1/jobs/<job>` | `404` |
| Download job output | `GET /api/v1/jobs/<job>/output` | `404` |
| Generate report | `POST /api/v1/reports` (`dataset_id=<A>`) | `404` |
| Read report | `GET /api/v1/reports/<r>` | `404` |
| Download report | `GET /api/v1/reports/<r>/download` | `404` |
| Delete dataset | `DELETE /api/v1/datasets/<A>` | `404` |

Positive controls and scoping:

- A reads/downloads its own detail, quality, profile and original file — `200`,
  non-empty body (363 bytes).
- A's job completes (`status=completed`, `has_output=true`) and its output
  downloads (`200`, 303 bytes).
- A generates a report (`201`), reads it (`200`) and downloads it (`200`,
  1,481 bytes).
- Listing is owner-scoped: A sees only A's dataset/jobs/reports, B sees only B's
  (job and report lists for B are empty). Admin sees both owners.
- Pagination is tenant-scoped and bounded: `limit=2&offset=0/2/4` returns
  2/2/0 disjoint rows for A, covering exactly A's four datasets.
- Admin cross-owner read succeeds (`200`) and emits an audit record:
  `admin_override actor=<admin-uuid> resource=dataset id=<A>`.

PostgreSQL-level verification (independent of API serialisation):

| Check | Result |
| --- | --- |
| `current_database()` | `railguard_pg2` |
| `schema_migrations` contains `0001` | 1 row |
| Dataset owners after the run | A=2, B=1, **0 NULL owners** |
| Deleting A's dataset cascaded jobs / reports / profiles | jobs=0, reports=0, profiles=0 |
| Orphan jobs / reports / profiles | 0 / 0 / 0 |
| B's dataset survived A's deletion | `200` |

## 4. PostgreSQL-backed API acceptance (Workstream C)

57 HTTP checks and 64 semantic checks all passed against `railguard_pg2`.

| Area | Evidence |
| --- | --- |
| Health / readiness | `/health` `200` `database=ok` `database_backend=postgresql`; `/ready` `200` with database ok |
| Auth guard | section 2 (401/403/200 matrix) |
| Uploads | A and B uploads return `201`; `owner_id` never serialised |
| Dataset CRUD | detail/quality/profile/download `200` for owner, `404` for foreign, delete `200` then `404` |
| Jobs | create `201`, poll to `completed`, output download `200`; foreign job/output `404` |
| Reports | create `201`, read/download `200`; foreign report/download `404` |
| Pagination | 2/2/0 disjoint pages, tenant-scoped |
| Admin override | `200` plus `railguard.audit` record with actor and resource |
| Data integrity | direct SQL assertions listed in section 3 |

This closes the optional §6 API smoke gap left open by PG1 — but with an
**in-process injected verifier**, not a live Supabase token. A real-token smoke
remains external (section 10).

### 4.1 Repeatable test added

`tests/database/test_postgres_api_acceptance.py` (new, 6 tests) makes this
acceptance repeatable in CI. It requires `TEST_POSTGRES_URL`, creates a randomly
named schema on that database, applies the real migrations inside it, and drops
the schema afterwards — a shared developer database is never mutated. It runs in
the CI `postgres` job because that job already runs `tests/database`.

Local result against PG2: **6 passed** (2.62s).

## 5. Fail-closed evidence

No SQLite fallback is possible when PostgreSQL is configured.

| Scenario | Expected | Observed |
| --- | --- | --- |
| App startup against an **unmigrated** database | Refuse to start | `DatabaseMigrationError` |
| App startup with an **unreachable** PostgreSQL | Refuse to start | `DatabaseUnavailableError` |
| Runtime PostgreSQL loss: `/health` | `503`, `database=error`, `database_backend=postgresql` | matches |
| Runtime PostgreSQL loss: `/ready` | `503` | `503` |
| Accidental SQLite file at the redirected `DATABASE_PATH` | Never created | absent after every scenario |

`DATABASE_AUTO_MIGRATE=false` and `DATABASE_MIGRATIONS_REQUIRED=true` were set
for the acceptance run, matching the production Compose contract.

## 6. Backup / restore rehearsal (Workstream E)

Both documented logical formats (`docs/operations/backup_recovery.md` §7.1–7.2)
were exercised against the disposable cluster, each restored into its **own**
empty database. This is a **logical dump/restore rehearsal**, not managed
point-in-time recovery.

| Artifact | Size | SHA-256 |
| --- | --- | --- |
| `pg_dump --format=custom --no-owner --no-acl` | 18,642 bytes | `252f7f4d47ee6d6dda01b75f7f5d60be11c39b12343ca6b04a203ac066db8b76` |
| `pg_dump --format=plain --no-owner --no-acl` | 22,842 bytes | `9fbc732c786613b20658400d3693645b81643dc1059b3ea85e645b4d06de46cf` |

- `pg_restore --list` read the custom archive (52 TOC entries) — exit 0.
- Custom restore: `pg_restore --no-owner --no-acl --single-transaction --dbname=railguard_pg2_restore` — exit 0.
- Plain restore: `psql -v ON_ERROR_STOP=1 -f` into `railguard_pg2_restore_plain` — exit 0.
- `migrate_database.py --verify-only` reported `0001` on **both** restored databases.
- Independent comparison of each restored database with the source: **tables,
  indexes, foreign keys, owner-NULL count and migration history all identical**;
  every row identical across all eight tables.

Documentation audit of `docs/operations/backup_recovery.md`:

| Requirement | State |
| --- | --- |
| Encryption at rest | Documented as **not** application-provided; must rely on archive/host/volume encryption. Acceptable, but a real staging control to confirm |
| Retention | Documented as manual, multiple generations + off-host copy; **no automated schedule yet** |
| Access control | Dump uses migration/owner role; `--no-owner --no-acl` for portability; never commit dumps/DSNs |
| Integrity | `pg_restore --list` + scratch restore + row-count/`owner_id IS NULL` comparison documented and now rehearsed |
| Recovery | Step-by-step restore with safety dump and rollback; matching file trees required |
| PITR | Provider-managed PITR referenced; **retention window must be confirmed in the provider console** — not done |

## 7. Regression results

| Gate | Command | Result |
| --- | --- | --- |
| Security + database + migration | `pytest -q tests/security tests/database tests/migration` (with `TEST_POSTGRES_URL`) | **341 passed** (46.22s) |
| PostgreSQL API acceptance | `pytest -q tests/database/test_postgres_api_acceptance.py` | **6 passed** (2.62s) |
| Container/deployment contracts | `pytest -q tests/security/test_container_hardening.py` | **9 passed** (2.54s) |
| Backup/restore regression | `pytest -q tests/backup` | **62 passed, 1 skipped** (14.26s; Windows symlink) |
| CI YAML parse | `yaml.safe_load` on `ci.yml` + `docker-compose.yml` | Parsed; CI jobs `browser, containers, frontend, postgres, test` |
| SAST / SCA / secrets | `python scripts/security_scan.py` | Bandit, pip-audit, detect-secrets: **no findings** |
| Frontend type-check | `npx tsc --noEmit` | Exit 0 |
| Frontend build | `npm run build` | Succeeded (chunk-size advisory only) |
| Browser/visual/accessibility | `npx playwright test` | **81 passed** (desktop/tablet/mobile) |
| Full backend suite | `pytest -q -ra` (with `TEST_POSTGRES_URL`) | **587 passed, 2 skipped** (272.52s); log in `artifacts/full_suite_pg2.log` |

The existing skipped tests remain environment limits, not failures: one Windows
symlink backup test (`tests/backup/test_backup_restore.py:242`) and one HDFS/YARN
distributed test (`tests/test_distributed.py:206`). Four pre-existing
`datetime.utcnow()` deprecation warnings appeared; none failed.

## 8. Staging readiness audit (Workstream A)

Configuration surface verified by reading the code and env templates
(`backend/core/config.py`, `config_validation.py`, `.env.example`,
`DEPLOYMENT.md`, `docker-compose.yml`):

| Requirement | State | Notes |
| --- | --- | --- |
| Separate runtime vs migration role | **Documented, not provisioned** | `DATABASE_URL` (runtime) vs `DATABASE_MIGRATION_URL` (owner/migration); real roles need a real server |
| TLS to PostgreSQL | **Config-supported, not verified** | `DATABASE_SSL_MODE` (Compose default `require`); no real certificate chain exercised |
| Connection pooling | **Verified logically** | Bounded `POOL_MIN/MAX`, timeouts, max lifetime/idle validated by config rules; no load test against real staging |
| Migration safety | **Verified on disposable PG** | `AUTO_MIGRATE=false`, `MIGRATIONS_REQUIRED=true`, startup refuses unmigrated schema |
| Required env names | **Verified** | `DATABASE_URL`, `DATABASE_MIGRATION_URL`, pool/timeout vars, `SUPABASE_*`, `AUTH_*`, storage/output folders all present in `.env.example` and Compose |
| Rollback plan | **Documented** | `docs/operations/postgresql_migration.md` §7: keep verified SQLite snapshot, application rollback, no supported schema down-migration for `0001` |
| Backup/PITR | **Partially verified** | Logical backup/restore rehearsed (section 6); managed PITR not provisioned |
| Secret handling | **Verified** | No secrets in repo; Compose reads from environment; production validation rejects `AUTH_REQUIRED=false` |

## 9. CI / container readiness audit (Workstream D)

CI (`.github/workflows/ci.yml`) — reviewed, **not executed in this session**:

- `postgres` job uses `postgres:16` with a `pg_isready` health check, applies
  migrations, runs `--verify-only`, then `pytest tests/database tests/migration`
  (which now includes the new PostgreSQL API acceptance test).
- `containers` job validates Compose, builds both images, and runs Trivy SARIF
  scans (`exit-code: 0`, report-only) uploaded as `container-scan-results`.
- `browser` job provisions the local UI test pair and runs Playwright.
- `test` job runs the full suite on Python 3.11/3.12.

Container/deployment contracts verified **statically** (9 tests, section 7):

- Backend image: non-root `USER appuser`, production `start_production.py`,
  healthcheck, no `flask run`.
- Compose backend: `read_only: true`, `cap_drop: ALL`, `no-new-privileges`,
  tmpfs `/tmp`, resource limits, `stop_grace_period: 45s`, loopback-only port,
  hard-coded `AUTH_REQUIRED=true` / `DATABASE_MIGRATIONS_REQUIRED=true` /
  `DATABASE_AUTO_MIGRATE=false`.
- nginx: `server_tokens off`, `/health` and `/ready` proxied, `/metrics` denied,
  security headers present, HSTS documented for HTTPS.

**Docker CLI is not installed on this host**, so no image was built and no Trivy
scan was executed here. Image build, Compose startup and scanning remain CI-only
and are **not claimed as passed**.

## 10. Classification

### 10.1 Verified locally (no external dependency)

- Authentication guard matrix: missing / malformed / invalid / unknown tokens,
  role derivation, admin-only endpoint.
- Tenant isolation across read, download, process, report, delete; listing and
  pagination scoping; admin override audited.
- PostgreSQL-backed API acceptance: health/readiness, dataset CRUD, jobs,
  reports, pagination.
- Fail-closed startup (unmigrated, unreachable) and runtime `503`; no SQLite
  fallback.
- Logical backup/restore rehearsal (custom + plain) with full data comparison.
- Security/database/migration/container-contract regressions, security scan,
  frontend type-check/build/Playwright.

### 10.2 Verified against disposable PostgreSQL

- Migrations `0001` apply, verify and re-apply idempotently on PG2.
- Ownership predicates and cascade behaviour executed against real PostgreSQL,
  plus direct SQL integrity checks.
- Repeatable PostgreSQL API acceptance test passing against PG2.

### 10.3 Needs real staging infrastructure

- Real staging PostgreSQL with TLS, dedicated runtime/migration roles and
  provider-managed PITR — not provisioned.
- Restore drill against the real staging database, including retention window
  and encryption-at-rest confirmation.
- Real load/pooling behaviour under staging traffic.
- CI `postgres` job execution in the actual pipeline run.
- Container image build + Trivy scan in CI.

### 10.4 Needs real Supabase identities / IdP

- JWKS fetch and signature verification against the real Supabase project.
- A real Supabase-issued access token for user A, user B and an admin.
- Real-token end-to-end SPA/API smoke through the Vite/nginx proxy.
- Confirmation that the real allow-list UUIDs match the project's identities.

### 10.5 Blocked / not performed

- Docker build, Compose startup and image scanning — Docker CLI absent on this
  host; CI-only.
- Independent security review of the ownership policy — not performed.
- New frontend dev dependencies (ESLint, Prettier, Vitest/RTL, axe-core, license
  scanner) — require explicit approval; not installed.
- Any production or shared database access — out of scope and not attempted.

## 11. Safety and Git preservation

- The existing `postgresql-x64-19` service stayed **Running**; nothing was
  stopped, reconfigured or deleted. Its data directory was not used.
- Only the disposable cluster on 55433 and the four databases created for this
  run were touched; the cluster was stopped and its data directory deleted at
  teardown.
- No production, shared, Supabase or unknown database was contacted.
- No credentials were invented or printed; loopback trust auth was used for the
  throw-away cluster and output DSNs were redacted.
- Git: acceptance ran on top of `HEAD 9e67f2c` with the working tree otherwise
  preserved. The verified milestone was then published without resetting,
  cleaning, checking out, rebasing, amending or force-pushing; see §11.1.

### 11.1 Git publication

The milestone could not be isolated into a single commit, because the PG2 test
imports untracked `backend.core.tenancy`, `backend.core.metrics` and
`backend.core.migration` plus modified factory/db/service modules, and the
PG1/RC1 documents are mutually cross-linked. It was published instead as five
dependency-ordered commits, each verified before the push that followed it:

| # | Commit | Contents |
| --- | --- | --- |
| 1 | `755ffda` | prerequisite backend: ownership policy, PostgreSQL adapter/migrations/importer, metrics, JSON logging, pagination, graceful shutdown, and their tests |
| 2 | `c3502d1` | acceptance evidence: `postgresql_acceptance.md`, PG1/PG2/RC1 reports and `tests/database/test_postgres_api_acceptance.py` (cross-linked set) |
| 3 | `b6e7f63` | documentation updates for the API, architecture, data contracts, runbook, backup/recovery, security, roadmap and checklist |
| 4 | `8099d5e` | frontend console redesign with the Playwright browser/accessibility suites |
| 5 | `9013d28` | CI release gates, Compose/nginx hardening and container contract tests |

Every commit was pushed non-force to `origin/main` and verified against
`git ls-remote`. Shared files were never duplicated or split: the acceptance
documents landed together because they link to each other, and the CI commit
landed after the frontend commit because the `browser` job runs
`frontend/tests/browser`. The final tree reproduced **587 passed, 2 skipped**
against a disposable PostgreSQL instance, with `tsc`, `npm run build`,
`npm audit --omit=dev` and 81 Playwright tests all clean.

## 12. Completion percentage and basis

**65% of the Phase 2 real-staging acceptance criteria are verified**
(13 of 20). This is an acceptance-coverage figure, **not** a production-readiness
percentage.

| # | Criterion | Verified | Basis |
| --- | --- | --- | --- |
| 1 | Disposable PostgreSQL cluster provisioned | Yes | section 1 |
| 2 | Migrations apply/verify on it | Yes | sections 4, 7 |
| 3 | Two-user auth matrix (401/403/200) | Yes | section 2 |
| 4 | Cross-tenant read/download/process/delete | Yes | section 3 |
| 5 | Admin override audited | Yes | section 3 |
| 6 | Tenant-scoped pagination | Yes | section 3 |
| 7 | Job/report isolation | Yes | section 3 |
| 8 | Fail-closed startup + runtime 503 | Yes | section 5 |
| 9 | Logical backup/restore rehearsal | Yes | section 6 |
| 10 | Repeatable PostgreSQL API test | Yes | section 4.1 |
| 11 | Backend regressions + security scan | Yes | section 7 |
| 12 | Frontend typecheck/build/Playwright | Yes | section 7 |
| 13 | Staging config surface audited | Yes | section 8 |
| 14 | CI PostgreSQL job executed | No | requires CI run |
| 15 | Container build + Trivy scan executed | No | Docker CLI absent |
| 16 | Real Supabase JWKS + token acceptance | No | no IdP credentials |
| 17 | Real staging PostgreSQL (TLS, roles, PITR) | No | not provisioned |
| 18 | Real staging restore drill | No | no staging database |
| 19 | Real-token SPA/API smoke | No | no IdP credentials |
| 20 | Independent security review | No | not performed |

The 7 open criteria are all external. The internally executable acceptance scope
(1–13) is **100% complete and passing**.

## 13. Verdict and next milestone

**PASS for disposable PostgreSQL staging and authentication acceptance.**
**Real staging acceptance is NOT claimed.**

This run proves that, with a real PostgreSQL server and the real authentication
guard, tenant isolation, fail-closed startup, and logical backup/restore behave
correctly, and it makes that proof repeatable in CI. It does **not** prove real
Supabase token verification, real staging TLS/roles/PITR, container builds, or a
staging restore drill.

**Next milestone:** provision a real staging environment — PostgreSQL with TLS,
dedicated runtime/migration roles and managed PITR, plus a real Supabase project
with three allow-listed identities — then run the CI `postgres` and `containers`
jobs, the documented §6 API smoke with real tokens, and one staging restore drill
before the production cutover rehearsal.

**Commit/push:** performed as the five dependency-ordered commits in §11.1,
each verified before it was pushed non-force to `origin/main`.
