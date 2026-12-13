# Real staging readiness and deployment (Phase 3)

- Date: 2026-12-14 (host timezone Asia/Calcutta)
- Scope: staging-readiness audit of the repository, a corrected edge-security
  defect, external prerequisite inventory, container/CI/backup review, and a
  local smoke of the changed edge behaviour
- Target: this repository on a Windows host; **no staging infrastructure was
  provisioned or contacted**
- Previous gate: [PG2 real staging readiness](PG2-real-staging-readiness.md)
  (published on `origin/main` as `fc4cc1c`)
- Status: **BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**

Nothing in this phase created a cloud resource, changed DNS, deployed, created a
secret, changed a repository setting, or opened a real staging or production
database. Secret **values** were never read into a report, log or commit; only
variable names, presence and non-reversible classifications appear below.

## 1. Baseline verification

| Check | Result |
| --- | --- |
| Branch | `main` |
| `HEAD` | `fc4cc1cbf8301a577b4d6e495b4ee66385b3ed00` |
| Upstream | `origin/main`, same hash |
| Working tree at start | clean (0 changes, 0 staged) |
| Stash / tags | none |
| Base of Phase 2 (`9e67f2c`) | ancestor of `HEAD`; no history rewrite |
| Python | 3.12.10 |
| Backend packages | Flask 3.1.3, PyJWT 2.15.1, psycopg 3.3.10, psycopg_pool 3.3.4, Waitress 3.0.2, pandas 3.1.2, PyYAML 6.0.3 |
| Node / npm | 24.12.0 / 11.6.2 (Vite 8.4.1) |
| PostgreSQL | 19 binaries present, used only for disposable clusters (section 9) |
| Docker CLI / Trivy | **absent** → image build and image scan not executed locally |
| Existing `postgresql-x64-19` service | left `Running` and untouched |

## 2. Workstream 1 — configuration and deployment surface audit

Files read end-to-end and what was confirmed:

| Surface | File(s) | Confirmed behaviour |
| --- | --- | --- |
| Settings and profiles | `backend/core/config.py` | env-derived values, storage paths, pool bounds, auth settings, `TRUSTED_HOSTS`/`TRUST_PROXY_HEADERS` (added) |
| Fail-closed rules | `backend/core/config_validation.py` | strong secret, debug off, positive rate limit, non-wildcard CORS, Supabase auth completeness, `sslmode` `require`/`verify-full`, no auto-migrate, Host allow-list rules (added) |
| Authentication | `backend/app/auth.py` | JWKS signature + issuer/audience/expiry verification, asymmetric-only algorithms, server-side allow-list, role derived from config only |
| Database DSN handling | `backend/core/db/urls.py` | scheme validation, redaction, transaction-pooler detection (port 6543) |
| PostgreSQL adapter | `backend/core/db/postgres_adapter.py` | bounded pool, timeouts, `sslmode` from env or DSN, prepared statements disabled on a transaction pooler, schema verification, no SQLite fallback |
| Migrations | `backend/core/db/migrations.py` | versioned SQL, tracking table, startup verification fails closed, apply is an explicit operator action |
| Operator scripts | `scripts/validate_environment.py`, `scripts/migrate_database.py`, `scripts/start_production.py` | environment validation, migration role separation, Waitress production server with graceful drain |
| HTTP edge | `backend/app/factory.py`, `backend/app/extensions.py` | request IDs, security headers, CORS allow-list, Host validation (added), fixed-window rate limiting (corrected), auth guard order |
| Health / readiness | `backend/api/v1/routes/health.py`, `backend/services/health_service.py` | real DB and storage probes, 503 when unhealthy, `/metrics` separated from public edge |
| Logging | `backend/core/logging_setup.py` | JSON line option, request IDs, no secret interpolation |
| Deployment docs | `DEPLOYMENT.md`, `docs/operations/*`, `docs/security/*` | one supported Compose target, proxy/host prerequisites, TLS terminated in front |

### Defects found and corrected in this phase

**F1 — rate limiting could be bypassed with a forged `X-Forwarded-For`.**
The limiter keyed on the *left-most* `X-Forwarded-For` entry. That entry is
supplied by the client; the bundled nginx appends the address it actually
accepted to the *right*. Reproduced against the real app factory before the fix:
eight requests with a rotating left-most hop were **8/8 `200`** — the limit never
engaged.

Fix: the limiter now reads the **last** hop, and only when the new
`TRUST_PROXY_HEADERS` setting is true (the Compose/nginx deployment sets it).
A directly reachable backend keeps `TRUST_PROXY_HEADERS=false` and uses the
socket peer, so a forged header cannot invent a client.

**F2 — no Host header validation.**
The app accepted any `Host`. A new exact allow-list (`TRUSTED_HOSTS`) rejects a
foreign host with a JSON `400` before any route runs; matching ignores the port
because a proxy may forward a non-default one. An empty list keeps the previous
behaviour and is reported as a staging/production warning; a wildcard is an
error in every profile. The CORS fallback no longer calls `request.host_url`,
which turned a rejected host into an unexpected `500` during response
processing.

**F3 — the validator could not check a deployment profile.**
`scripts/validate_environment.py` only validated the development profile. It now
takes `--profile development|testing|staging|production` and prints the same
error/warning findings the app enforces at startup, without echoing values.

Supporting changes: `TRUST_PROXY_HEADERS` and `TRUSTED_HOSTS` were added to
`.env.example`, `deploy/env.production.example`, `docker-compose.yml` (proxy
default true, empty host list), `DEPLOYMENT.md`, `docs/api/api_reference.md` and
`docs/architecture/backend_architecture.md`. Regression coverage: 8 HTTP-edge
tests in `tests/security/test_edge_hardening.py` (limiter key, distinct buckets,
429 request ID, health exemption, Host allow-list, empty-list behaviour, and the
bundled nginx append contract) plus 4 configuration-validation cases in
`tests/security/test_config_validation.py` (wildcard rejection, empty-list
warning, proxy warning, quiet when fully configured) — 12 new tests.

## 3. Workstream 2 — external prerequisites inventory (names only)

The local `.env` files exist and are gitignored (`*.env`, `!.env.example`); only
`*.env.example` files are tracked. Presence audit of the current environment:

| Variable (name only) | Local value class |
| --- | --- |
| `AUTH_REQUIRED` | `false` (local development bypass; rejected in staging) |
| `RATE_LIMIT_PER_MINUTE` | `0` / unset (disabled; rejected in staging) |
| `SUPABASE_URL` | **absent** |
| `SUPABASE_ANON_KEY` | **absent** |
| `SUPABASE_JWKS_URL` | **absent** (nothing to derive from) |
| `SUPABASE_JWT_ISSUER` | **absent** |
| `AUTH_ALLOWED_USER_IDS` | **0 entries** |
| `AUTH_ADMIN_USER_IDS` | **0 entries** |
| `frontend/.env` → `VITE_SUPABASE_URL` / `VITE_SUPABASE_ANON_KEY` | empty |
| `frontend/.env` → `VITE_AUTH_DISABLED` | `true` (dev-only; gated on `import.meta.env.DEV`, ignored by production builds) |

So there is **no Supabase project, token, JWKS endpoint or allow-listed identity
available on this host**. Every real-IdP check is therefore blocked, not passed.

Prerequisites that must be supplied by an operator before staging acceptance:

1. A staging Supabase project (or an equivalent OIDC/JWKS identity provider the
   backend can verify) with asymmetric signing keys enabled.
2. `SUPABASE_URL`, `SUPABASE_JWKS_URL` (or derived), `SUPABASE_JWT_ISSUER`,
   `SUPABASE_JWT_AUDIENCE`, and the public `SUPABASE_ANON_KEY`.
3. At least two allow-listed user UUIDs and one admin UUID in
   `AUTH_ALLOWED_USER_IDS` / `AUTH_ADMIN_USER_IDS`.
4. Staging `VITE_SUPABASE_URL` / `VITE_SUPABASE_ANON_KEY` **at build time**
   (they are baked into the SPA; the local values are empty).
5. A staging PostgreSQL instance with TLS, application and migration roles, and
   a backup/PITR policy (section 4).
6. The exact staging host name for `TRUSTED_HOSTS`, and a decision that nginx is
   the only path to the backend (`TRUST_PROXY_HEADERS=true`).

## 4. Workstream 3 — PostgreSQL staging configuration audit

Verified in code and operator scripts; no staging database was contacted.

| Requirement | Status | Evidence |
| --- | --- | --- |
| TLS enforced | Verified in code | production-like validation requires `sslmode` `require` or `verify-full` from `DATABASE_URL` or `DATABASE_SSL_MODE`; the adapter applies the resolved mode to the pool connection |
| Migration/owner role separated from runtime role | Verified in code and docs | runtime uses `DATABASE_URL`; `scripts/migrate_database.py` prefers `DATABASE_MIGRATION_URL` (and `validate_postgres_config` rejects a migration DSN identical to `DATABASE_URL`), warning when it falls back |
| No DDL at application startup | Verified in code | startup calls `verify_migrations` and fails closed; `DATABASE_AUTO_MIGRATE` and `DATABASE_MIGRATIONS_REQUIRED=false` are rejected in production-like profiles |
| PgBouncer/transaction pooler safe | Verified in code | port 6543 (`TRANSACTION_POOLER_PORT`) disables prepared statements automatically; a non-pooler port on the same host stays a normal connection |
| Bounded pool and timeouts | Verified in code | defaults `DATABASE_POOL_MIN=1`, `POOL_MAX=10` (both hard-capped at 50 with `min <= max`), `POOL_TIMEOUT=30`, `CONNECT_TIMEOUT=10`, `STATEMENT_TIMEOUT_MS=30000`, `IDLE_TRANSACTION_TIMEOUT_MS=60000`, `MAX_LIFETIME=1800`, `MAX_IDLE=300` |
| Pooler, TLS and credentials never logged | Verified in code | `redacted_database_url` is used for diagnostics; the live smoke output and migration log show `postgresql://127.0.0.1:55433/railguard_pg3` with no user or password |
| Real staging TLS handshake, role grants, PITR window | **Blocked** | no staging instance or credentials; must be executed against the real staging database |

Gap worth flagging for the operator (not changed in this phase): the validator
does **not** require `DATABASE_URL` in staging/production. With no DSN the app
keeps the SQLite backend, which is fine for this repository's single-host setup
but is not a staging-grade database. The staging environment must set
`DATABASE_URL` explicitly; nothing in the code will force it.

A disposable PostgreSQL cluster was used only to run the regression suite in
PostgreSQL mode (section 9); it was stopped and deleted afterwards.

## 5. Workstream 4 — container and proxy artifacts

Static contracts pass (9 tests in `tests/security/test_container_hardening.py`):

- backend container: read-only root filesystem, `cap_drop: ALL`,
  `no-new-privileges`, tmpfs `/tmp`, non-root `USER appuser`;
- backend published only on `127.0.0.1:5000`; external traffic must use nginx;
- production container forces `AUTH_REQUIRED=true`, migrations required,
  auto-migrate false;
- resource limits and `stop_grace_period` present; Waitress is the container
  entry point;
- nginx serves a health check, hides its version and returns `404` for
  `/metrics` at the public edge;
- CI runs the browser and container gates;
- the CI browser job provisions the local UI test pair
  (`VITE_AUTH_DISABLED` + `AUTH_REQUIRED=false`) for a UI-only run.

**Not executed:** `docker compose config`, image build, and Trivy scans. Docker
CLI and Trivy are not installed on this host, and no `docker` binary exists in
the WSL distribution either. These remain CI-only and are not claimed as passed.

## 6. Workstream 5 — CI and release gates audit

Workflows present and inspected (not executed here):

| Workflow | Jobs |
| --- | --- |
| `.github/workflows/ci.yml` | `test` (Python 3.11 and 3.12, full suite, environment validation), `postgres` (PostgreSQL 16 service, migrations, DB tests), `frontend` (`npm ci`, audit, `tsc`, build), `browser` (real backend + Playwright), `containers` (Compose validation, two image builds, Trivy SARIF) |
| `.github/workflows/security-scan.yml` | `sast-sca-secrets` (Bandit, pip-audit, detect-secrets), `container-scan` (Trivy) |

Not executed: no CI run was triggered from this phase, and branch protection /
required status checks could not be inspected without repository settings access.
No repository setting was changed.

## 7. Workstream 6 — backup and recovery review

`docs/operations/backup_recovery.md` already documents the staging-relevant
procedure: consistent SQLite copy, PostgreSQL `pg_dump --format=custom
--no-owner --no-acl` with the migration role, `pg_restore --list` verification,
restore into a scratch database with row-count and `owner_id IS NULL` checks, a
restore-into-empty-schema procedure, and rollback from a safety dump. It states
that managed PostgreSQL (including Supabase) backups/PITR must be confirmed in
the provider console before cutover.

The procedure was **not executed against staging**: there is no staging database
and no approval to create one. The disposable-cluster backup/restore rehearsal
from PG2 remains the only executed evidence.

## 8. Workstream 7 — frontend/API configuration and local smoke

The frontend reads its identity configuration only at build time:
`VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_API_BASE_URL`, and the
development-only `VITE_AUTH_DISABLED`. The bypass is gated on
`import.meta.env.DEV`, so a production build ignores it. No visual or layout
change was made in this phase.

Local checks (executed on this host):

| Command | Exit | Result |
| --- | --- | --- |
| `npx tsc --noEmit` (`frontend/`) | 0 | clean |
| `npm run build` (`frontend/`) | 0 | 109 modules, `dist/index.html` + hashed assets built |
| `npm audit --omit=dev --audit-level=high` (`frontend/`) | 0 | `found 0 vulnerabilities` |

Live smoke of the corrected edge on a throw-away Waitress instance (port 5001,
temporary SQLite database, `TRUST_PROXY_HEADERS=true`, `TRUSTED_HOSTS=127.0.0.1`,
`RATE_LIMIT_PER_MINUTE=3`, removed afterwards):

| Probe | Observed |
| --- | --- |
| `/health` with `Host: 127.0.0.1` | `200` |
| `/health` with `Host: evil.example` | `400` |
| Foreign-host body | `{"error": "Request host is not allowed.", "status_code": 400, "success": false, "timestamp": null}` |
| `Host: 127.0.0.1:5001` (port ignored) | `200` |
| Six requests, rotating left-most hop, fixed proxy hop | `200,200,429,429,429,429` |
| Throttled response | `HTTP/1.1 429 TOO MANY REQUESTS` with the supplied `X-Request-Id` |

The pre-existing development services on ports 5000 and 3000 were left running
and were not modified.

## 9. Regression results

| Command | Result |
| --- | --- |
| `python -m pytest -q` (SQLite mode) | **579 passed, 22 skipped, 4 warnings** in 239.02s, exit 0 (601 collected) |
| `python -m pytest -q tests/security` | **185 passed** in 17.60s, exit 0 (8 + 40 in the two touched modules) |
| `python -m pytest -q tests/security/test_edge_hardening.py tests/security/test_config_validation.py` | **48 passed** in 3.86s, exit 0 |
| `python -m pytest -q` with `TEST_POSTGRES_URL` on a disposable PostgreSQL 19 cluster | **598 passed, 2 skipped, 4 warnings** in 248.85s, exit 0 (600 collected; the PostgreSQL-only cases replace the skips) |
| `python scripts/security_scan.py` (SAST + SCA + secrets) | `Security scan passed.`, exit 0 — Bandit, pip-audit and detect-secrets all reported no findings |
| `python scripts/validate_environment.py --profile development` | `READY`, exit 0 (one warning: `RATE_LIMIT_PER_MINUTE`) |
| `python scripts/validate_environment.py --profile staging` | `NOT READY`, exit 1: errors `RATE_LIMIT_PER_MINUTE`, `AUTH_REQUIRED`; warning `TRUSTED_HOSTS` |
| `create_app('staging')` with the local `.env` | `ConfigurationError` with the same 2 issues (fail closed) |

The Bandit gate scans `backend/` and `scripts/` (the new test module is outside
its scope and uses plain `assert`); detect-secrets was additionally re-run over
every changed file, including the new tests and this report, with **0
findings**. Container image scanning still requires Docker/Trivy and was not run.

The 22 skips in the SQLite run are the PostgreSQL-backed suites (no
`TEST_POSTGRES_URL` in that pass) plus one HDFS/YARN test; they are covered by
the PostgreSQL-mode run above and by CI's `postgres` job. The PostgreSQL-mode
run skipped only two tests: a backup test that needs symlinks (not permitted on
this host) and the HDFS/YARN test (daemons not running).

## 10. Classification

Status summary for the whole phase:

| Workstream | Status |
| --- | --- |
| 1. Configuration / deployment surface audit | **PASS** (executed) |
| 2. Edge hardening (limiter key, Host allow-list) | **PASS** (executed, 12 new tests) |
| 3. External identity / staging inventory | **BLOCKED** — inventory complete, no identity provider exists here |
| 4. PostgreSQL staging configuration | **PASS** in code; real TLS handshake, role grants and PITR **BLOCKED** |
| 5. Container / proxy security contracts | **PASS** (static, 9 tests); image build and Trivy **SKIPPED** — no Docker on this host |
| 6. CI / release gates | **PASS** (workflow inspection); a CI run **SKIPPED** (not triggered); branch protection **BLOCKED** — no settings access |
| 7. Backup / recovery review | **PASS** (procedure review); staging restore drill **BLOCKED** |
| 8. Frontend config, build and live edge smoke | **PASS** (executed) |
| 9. Full regression suites | **PASS** in SQLite and PostgreSQL modes |

### 10.1 Verified locally (executed)

1. Baseline integrity: branch, `HEAD`, upstream and clean tree.
2. Configuration/deployment surface audit across config, auth, DB, HTTP edge,
   health, logging and operator scripts.
3. Edge hardening: Host allow-list, proxy-aware rate-limit key, fail-closed
   validation rules, and 12 new regression tests (`tests/security`:
   **185 passed**, 48 of them in the two touched modules).
4. Staging profile fails closed with the current local `.env`
   (`RATE_LIMIT_PER_MINUTE`, `AUTH_REQUIRED`).
5. Full backend suite, security suite, frontend type-check, build and production
   dependency audit.
6. Live smoke of the corrected Host and rate-limit behaviour on a throw-away
   instance.
7. Static container/deployment contracts (9 tests) and CI workflow inspection.

### 10.2 Verified against disposable PostgreSQL (executed)

- A fresh PostgreSQL 19 cluster was initialised under
  `%TEMP%\opencode\rg-pg3-<random>` on `127.0.0.1:55433` (trust auth, loopback
  only, `max_connections=50`), independent of the pre-existing
  `postgresql-x64-19` service on port 5432.
- Migrations applied and verified on the fresh database:
  `Applied and verified migration version: 0001`, exit 0.
- The PostgreSQL-backed adapter, migration and acceptance suites ran in
  PostgreSQL mode: **598 passed, 2 skipped**, exit 0 (section 9).
- Cleanup, verified rather than assumed: `pg_ctl -D <data> -m fast -w stop` →
  exit 0; the listener on 55433 was gone
  (`port_listeners_after_stop=0`); the cluster directory was deleted
  (`cluster_removed=True`); the pre-existing service and the development
  `serve.py` process (PID 27092) were left running and untouched.

### 10.3 Blocked — external staging prerequisites missing

| # | Prerequisite | Why it blocks |
| --- | --- | --- |
| 1 | Staging Supabase project and asymmetric keys | Required for real JWKS/token verification; none exists here |
| 2 | Allow-listed staging user and admin UUIDs | Without them every real token is `403` |
| 3 | Staging `VITE_SUPABASE_*` build values | The SPA cannot sign in until they are baked into a build |
| 4 | Staging PostgreSQL (TLS, roles, PITR) | Real TLS/role/PITR behaviour and restore drills need the real instance |
| 5 | Staging host name and TLS termination | `TRUSTED_HOSTS` needs the exact name; HTTPS must be proven at the edge |
| 6 | Docker Engine (or CI) for image build + scan | Not installed on this host |
| 7 | Repository settings access | Branch protection / required checks were not inspected or changed |

### 10.4 Not performed (no claim made)

- No image build, Compose run or Trivy scan.
- No CI run was triggered; no required-check or branch-protection change.
- No real Supabase token, JWKS fetch or SPA sign-in.
- No staging database was created, migrated or restored; no cost-incurring or
  DNS action.
- No independent security review.

## 11. Go/no-go checklist for staging

| # | Gate | Status |
| --- | --- | --- |
| 1 | `HEAD` equals a published, verified commit | Go (`fc4cc1c`, plus the Phase 3 commits in section 13) |
| 2 | Full suite green | Go (section 9) |
| 3 | Staging profile fails closed on unsafe configuration | Go |
| 4 | Edge hardening (Host + proxy-aware limiter) shipped with tests | Go |
| 5 | Supabase project, JWKS and allow-list configured | **No-go — not supplied** |
| 6 | SPA built with staging `VITE_SUPABASE_*` values | **No-go — not supplied** |
| 7 | Staging PostgreSQL with TLS, roles and PITR | **No-go — not provisioned** |
| 8 | `TRUSTED_HOSTS` set to the staging host; TLS terminated in front | **No-go — no staging host** |
| 9 | Image build + scan executed | **No-go — Docker absent** |
| 10 | Staging restore drill | **No-go — no staging database** |
| 11 | Branch protection / required checks confirmed | **No-go — no settings access** |

## 12. Verdict

**BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING.**

All work that can be completed safely inside this repository and host is
complete, verified and repeatable. The application fails closed on the current
development configuration, the edge defects found during this audit are fixed
with regression coverage, and the backend/frontend regressions are green.

Staging acceptance is **not claimed**, and nothing here is a production
readiness statement. The open items are external: an identity provider,
identities, a staging database and host, TLS, image tooling, and repository
settings.

## 13. Git publication

| # | Commit | Contents |
| --- | --- | --- |
| 1 | `9d2e2f5` | edge hardening: `TRUST_PROXY_HEADERS`/`TRUSTED_HOSTS`, Host validation, proxy-aware limiter, validation rules, `--profile`, 12 regression tests |
| 2 | `2025b70` | deployment surface: `.env.example`, `deploy/env.production.example`, `docker-compose.yml`, `DEPLOYMENT.md`, architecture/API docs |
| 3 | this commit | this report |

Commit 1 was pushed after the staged content was confirmed identical to the
verified working tree (`git diff` empty for every staged path) and
`tests/security` passed (185 tests). Commit 2 was pushed after
`tests/security/test_container_hardening.py` passed against the staged
`docker-compose.yml` (9 tests) and detect-secrets reported 0 findings for every
staged file. Both were pushed non-force to `origin/main` and the published hash
was confirmed with `git ls-remote`. No `git add .`, reset, clean, checkout,
rebase, amend or force-push was used, and the pre-Phase-3 `HEAD` (`fc4cc1c`)
remains an ancestor.

## 14. Next milestone

Supply the section 10.3 prerequisites, then execute, in order: real JWKS/token
acceptance with two users plus an admin, a staging SPA/API smoke against the
built images, a staging restore drill, and the container build/scan. Only then
can staging acceptance be claimed.
