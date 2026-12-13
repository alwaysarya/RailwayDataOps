# RailGuard Phase 4 — Staging Deployment Package

- Date: 2026-12-14 (host timezone Asia/Calcutta)
- Baseline: `fb7cc456f754bad4bc48620e9a486cf3d386b0b2`
- Branch: `main`, tracking `origin/main`
- Status: **BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**
- Real staging deployment: **NOT EXECUTED**
- Staging acceptance: **NOT CLAIMED**

No cloud resource was provisioned, no DNS was changed, no external credential was
created or used, no real staging/production database was contacted, and no external
deployment workflow was triggered. Secret values are never reproduced in this report;
only names and presence classifications are recorded.

## 1. Baseline and repository state

| Check | Result |
| --- | --- |
| Branch | `main` |
| HEAD at Phase 3 | `fb7cc456f754bad4bc48620e9a486cf3d386b0b2` |
| Phase 3 A ancestor | `9d2e2f5b0d590dc7003f857e01c175922f907bec` |
| Phase 3 B ancestor | `2025b70abc69cbd56f6ab047b6ee34a0818dc1ec` |
| Phase 3 C ancestor | `fb7cc456f754bad4bc48620e9a486cf3d386b0b2` |
| Working tree at baseline | clean |
| New implementation | multi-stage backend image, staging startup profile, Compose/PID/log hardening |

## 2. Safe local implementation completed

### 2.1 Backend container

The backend `Dockerfile` now has `builder` and `runtime` stages:

- `builder` installs build dependencies and the Python virtual environment.
- `runtime` copies `/opt/venv` and an explicit application surface:
  `backend`, `configs`, `data_engine`, `scripts`, `static`, `templates`.
- Tests, docs, frontend source, local `.env` files and local databases are not
  copied into the runtime image.
- Runtime packages include only required shared libraries (`libgomp1`,
  `libfreetype6`); there is no compiler, JDK or Hadoop runtime.
- The process runs as uid/gid `10001` (`appuser`) and starts Waitress.
- The image-level health check probes `127.0.0.1:5000/health`.
- `Dockerfile` is not a claim that an image was built: Docker is unavailable here.

### 2.2 Compose deployment

`docker-compose.yml` now includes:

- `init: true` on both services for PID 1 reaping;
- `10m` / 5-file bounded JSON log rotation for both services;
- a configurable `RAILGUARD_PROFILE` defaulting to `production`;
- `AUTH_JWT_ALGORITHMS` forwarding;
- read-only root filesystems, dropped capabilities, `no-new-privileges`, loopback
  backend publication, named volumes and resource/grace limits;
- existing public/edge and auth fail-closed settings preserved.

### 2.3 Staging profile startup

`scripts/start_production.py` supports:

- `--profile production` (default);
- `--profile staging`;
- `RAILGUARD_PROFILE=staging` as an environment fallback;
- `choices=(production, staging)` so an unknown profile exits as argument error.

A selected staging profile loads `configs/staging.yaml`, calls
`create_app('staging')`, and therefore applies the existing staging/production
fail-closed configuration rules before opening the HTTP listener.

### 2.4 Frontend build-time configuration

No frontend visual files changed. The existing nginx Dockerfile accepts only
`VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`; it rejects neither source nor
visual changes. `VITE_AUTH_DISABLED` is not accepted by the image. The public
anon key is build-time public configuration, never a service-role key.

## 3. Exact environment-variable checklist

The staging package must receive a separately managed `.env` or secret mount.
Compose itself must never read the local developer `.env` for auth bypass values.

| Variable | Required staging value | Purpose |
| --- | --- | --- |
| `RAILGUARD_PROFILE` | `staging` or `production` as selected | Fail-closed profile |
| `SECRET_KEY` | fresh strong secret | Flask signing/session key |
| `RATE_LIMIT_PER_MINUTE` | integer greater than 0 | API limiter |
| `TRUST_PROXY_HEADERS` | `true` only when nginx is sole backend path | right-most proxy hop handling |
| `TRUSTED_HOSTS` | exact staging host(s), no wildcard | raw Host allow-list |
| `CORS_ORIGINS` | blank for same-origin or exact origins | CORS allow-list |
| `FLASK_DEBUG` | `false` | debug refusal |
| `AUTH_REQUIRED` | hard-coded `true` by Compose | API auth boundary |
| `SUPABASE_URL` | staging project URL | issuer/JWKS base |
| `SUPABASE_JWKS_URL` | staging JWKS URL or explicit derived override | JWT signature verification |
| `SUPABASE_JWT_ISSUER` | staging issuer URL | `iss` verification |
| `SUPABASE_JWT_AUDIENCE` | normally `authenticated` | `aud` verification |
| `SUPABASE_ANON_KEY` | staging public anon key | backend/legacy frontend use |
| `AUTH_ALLOWED_USER_IDS` | non-empty staging UUID allow-list | API authorisation |
| `AUTH_ADMIN_USER_IDS` | approved staging UUID list | server-derived admin role |
| `AUTH_JWT_ALGORITHMS` | leave blank for approved defaults or set explicit asymmetric list | algorithm allow-list |
| `VITE_SUPABASE_URL` | staging project URL at image build | SPA auth build argument |
| `VITE_SUPABASE_ANON_KEY` | staging public anon key at image build | SPA auth build argument |
| `HTTP_PORT` | approved external HTTP/edge port | nginx listener |
| `DATABASE_URL` | staging PostgreSQL DSN for PostgreSQL mode | runtime role only |
| `DATABASE_MIGRATION_URL` | separate owner/migration DSN | migration-only role |
| `DATABASE_SSL_MODE` | `require` or `verify-full` | PostgreSQL TLS |
| `DATABASE_MIGRATIONS_REQUIRED` | `true` | startup migration verification |
| `DATABASE_AUTO_MIGRATE` | `false` | no application DDL |
| `DATABASE_MIGRATION_*` / pool vars | approved pool/timeouts | bounded runtime |

Backend-only DSNs must never be named `VITE_*`. `SUPABASE_ANON_KEY` and
`VITE_SUPABASE_ANON_KEY` are public identifiers, not service-role credentials.
Never put a service-role key in Compose, frontend build arguments or the repository.

## 4. Staging architecture and deployment sequence

```text
approved browser -> external TLS termination -> nginx/SPA -> Flask/Waitress
                                             -> PostgreSQL (runtime role)
migration job -----------------------------> PostgreSQL (migration role)
```

1. CI: run test/security/frontend/container contracts and publish images.
2. Inventory and approval: hostname, DNS, TLS, Supabase, PostgreSQL roles, PITR,
   repository secrets and deployment authorization.
3. Provision the PostgreSQL runtime and migration roles externally.
4. Configure a staging `.env` or platform secret store outside git.
5. Build backend and nginx images with staging public build arguments.
6. Scan images with Trivy and upload results/SARIF.
7. Apply migrations using `DATABASE_MIGRATION_URL` before app containers start:

```bash
python scripts/migrate_database.py
python scripts/migrate_database.py --verify-only
```

8. Start nginx and the backend with the staging profile.
9. Validate config and health:

```bash
python scripts/validate_environment.py --profile staging
curl -fsS https://<staging-host>/health
curl -fsS https://<staging-host>/ready
curl -fsS https://<staging-host>/live
curl -i https://<staging-host>/api/v1/system/status
```

10. Sign in as one allow-listed staging user and one expected admin.
11. Run the browser/API smoke and acceptance checklist.
12. Record evidence and promote only after independent verification.

## 5. Migration and rollback procedure

The application never applies DDL at startup in staging/production:

- Runtime uses `DATABASE_URL`.
- Migration job uses `DATABASE_MIGRATION_URL` and a separate owner role.
- `DATABASE_MIGRATION_URL == DATABASE_URL` is rejected.
- `DATABASE_MIGRATIONS_REQUIRED=true` and `DATABASE_AUTO_MIGRATE=false` are required.
- TLS requires `require` or `verify-full` (or sslmode in `DATABASE_URL`).

Forward migration:

1. Snapshot/backup and capture the current migration version.
2. Confirm database and migration role connectivity over TLS.
3. Run `migrate_database.py` from an authorized migration job.
4. Run `--verify-only`.
5. Start the new application version.
6. Run readiness and smoke checks.

Application rollback:

1. Stop routing new traffic or reduce capacity.
2. Bring up the previous immutable image revision.
3. Re-run `/health`, `/ready`, authenticated API and browser smoke checks.
4. Do not edit PostgreSQL data volumes to force application compatibility.

Data rollback:

- Restore only from a tested backup/PITR point approved for the incident.
- Use the separate migration role and scratch database/snapshot where possible.
- Reapply a forward data migration if rollback is unsafe; do not hide failed migrations.
- Existing procedures are in `docs/operations/postgresql_migration.md` and
  `docs/operations/backup_recovery.md`.

## 6. Smoke-test and acceptance checklist

| Check | Required result | Actual |
| --- | --- | --- |
| Public `/` SPA loads | 200, no visual/layout change | Not run externally |
| `/health` | 200, expected JSON | Local suite evidence only |
| `/ready` | 200 with staging DB/storage | BLOCKED: no staging DB |
| `/live` | 200 from process | BLOCKED externally |
| `/api/v1/system/status` without token | 401/403 according to auth boundary | Needs staging auth |
| Valid allow-listed user | 200 user identity/role | BLOCKED: no identity/UUID |
| Valid non-allow-listed user | 403 | BLOCKED: no identity/UUID |
| Admin allow-list | 200 server-derived admin | BLOCKED: no admin UUID |
| Malformed/expired/replay token | denied; no secret content in logs | BLOCKED externally |
| Foreign `Host` header | JSON 400 | Verified locally |
| Limiter behind nginx | right-most peer; distinct bucket behavior | Verified locally |
| JWT issuer/audience/signature | accepted only from staging project | BLOCKED: no Supabase |
| PostgreSQL runtime role | only least-privilege CRUD required by app | BLOCKED: no server |
| PostgreSQL TLS | require/verify-full handshake | BLOCKED: no server |
| Migration role | migration-only and no runtime use | BLOCKED: no server |
| Backup/PITR restore | independent restore drill passes | BLOCKED: no provider |
| Container health + rollout | both services healthy | Docker unavailable locally |
| Image Trivy scan | no release-blocking findings or documented exception | Docker/Trivy unavailable |

## 7. Monitoring and incident response

- Use `/ready` as the load-balancer gate and `/live` only for process liveness.
- Scrape `/metrics` only from an internal network; nginx denies it publicly.
- Alert on 5xx rate, auth-denial spikes, failed jobs, readiness failure and
  unexpected admin overrides.
- Log JSON to stdout/container log shipper; do not place tokens or DSNs in tickets.
- Authentication outage: preserve `AUTH_REQUIRED=true`; do not disable auth.
- Suspected cross-tenant access: review `railguard.audit` admin overrides, revoke
  the affected identity/role allow-list and follow incident response.
- Job interruption: restart recovery marks interrupted jobs failed; cancel or
  retry explicitly, do not duplicate a running job.
- Disk pressure: back up first and never delete `database/` or `storage/raw/`.
- Rollback: previous image plus approved backup/PITR procedure, never ad hoc data deletion.

## 8. Docker, CI and security findings

### Executed locally

| Item | Result |
| --- | --- |
| Multi-stage/container contract tests | 20 passed; implementation milestone `cb5b198` |
| Security suite | 193 passed |
| Security scan | Bandit clean, pip-audit clean, detect-secrets clean |
| Staging profile fail-closed smoke | exit 1 with missing auth/rate-limit findings |
| Compose static contract | YAML parsed in tests; docker compose config not executed because Docker absent |
| Docker CLI / Compose / Engine / Podman | absent on Windows and WSL |
| Trivy | absent on Windows and WSL |
| CI workflow syntax | inspected: test, postgres, frontend, browser and container jobs exist |
| CI execution | not triggered; no external workflow run claim |

### CI-only verification required

The workflow already builds both containers and scans both with Trivy at
`.github/workflows/ci.yml`. It must run on the published release commit before
promotion. A container build, compose config, image digest and scan result must
be retained as evidence. The CI scan is report-only by existing design; promotion
policy must decide whether an uploaded SARIF is an approval gate or a documented
exception. Branch protection and required checks were not inspected or changed.

## 9. External prerequisite register

| # | Prerequisite | Availability | Evidence/status | Next owner/action |
| --- | --- | --- | --- | --- |
| 1 | Staging Supabase project | Missing | no project/endpoint was supplied | external identity owner |
| 2 | JWKS URL / issuer / audience | Missing | process and files contain no staging values | identity owner |
| 3 | Public anon key | Missing | root and frontend staging values empty | identity owner |
| 4 | Staging user/admin UUID allow-list | Missing | no non-empty allow-list in environment | application/security owner |
| 5 | Staging PostgreSQL endpoint/TLS | Missing | no `DATABASE_URL`/SSL setting in process | database/platform owner |
| 6 | Runtime role | Missing | no real role provisioned | database/platform owner |
| 7 | Migration/owner role | Missing | no real role provisioned | database/platform owner |
| 8 | Backup/PITR policy | Missing locally | procedure documented only | database/platform owner |
| 9 | Staging hostname and TLS termination | Missing | no host/edge supplied | platform/DNS owner |
| 10 | Docker/Trivy runner | Missing on host | absent; CI runner can provide | CI/release owner |
| 11 | CI repository permissions/secrets | Unknown/not supplied | no repository-settings access | repository owner |
| 12 | Branch protection/required checks | Unknown/not changed | no settings access | repository owner |
| 13 | Deployment platform and authorization | Missing | no platform target/approval supplied | release owner |

## 10. Verification evidence retained

- Complete SQLite suite: **579 passed, 22 skipped, 4 warnings in 239.02s, exit 0**.
- Complete PostgreSQL suite: **598 passed, 2 skipped, 4 warnings in 248.85s, exit 0**.
- Phase 3/Phase 4 `tests/security`: **193 passed in 16.72s, exit 0** in the latest
  full security run.
- Targeted container/deployment contracts: **20 passed in 2.26s, exit 0**.
- Security scan: Bandit clean, pip-audit clean, detect-secrets clean.
- Frontend: no visual files changed; Phase 3 build/type/audit evidence remains:
  build exit 0, `npx tsc --noEmit` exit 0, 0 production npm vulnerabilities.
- Staging validation: exit 1 in local presence state; 2 unsafe error classes
  (`RATE_LIMIT_PER_MINUTE`, `AUTH_REQUIRED`) plus host warning/other findings where
  relevant. This is expected fail-closed evidence, not a staging success.

## 11. Deployment readiness percentage

**Local implementation readiness: 85%**.

The repository/container/auth/database/operations work is substantially complete,
but real acceptance readiness remains **0% until external prerequisites are supplied
and independently verified**. A numeric staging-acceptance percentage is not claimed
because no staging deployment or real acceptance run occurred.

## 12. Remaining blockers and exact next action

Remaining blockers are exclusively external:

1. supply/authorize a staging Supabase project and allow-lists;
2. supply/authorize a staging PostgreSQL endpoint, roles and TLS/PITR policy;
3. supply the staging hostname and TLS termination/edge owner;
4. use CI or an authorized runner to build and scan containers;
5. supply repository secret/branch-protection configuration by the repository owner;
6. name and authorize a deployment platform/operator;
7. execute migration, restore, browser/API and acceptance smoke checks;
8. publish a verified real-staging report only after those checks run.

Exact next action once prerequisites are available: run the CI container gates,
build and scan images, configure secrets outside git, apply migrations with the
migration role, deploy the two containers, verify `/health` and `/ready`, sign in
with an allow-listed staging account, run the browser/API acceptance suite, execute
the backup/PITR drill, and independently record evidence.

## 13. Phase 4 git publication record

| Milestone | Commit | Status |
| --- | --- | --- |
| A — container/profile implementation | `cb5b198510f4d3bb9d284d395329004dfa930b04` | pushed and verified by `git ls-remote` |
| B — Phase 4 deployment package | this report commit | staged and ready for verified publication |

No incomplete or failed work will be published in place of this report.

## 14. Verdict

**BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**

This is a deployment package and local verification report. It does not claim real
staging deployment or staging acceptance, and it does not claim production readiness.
