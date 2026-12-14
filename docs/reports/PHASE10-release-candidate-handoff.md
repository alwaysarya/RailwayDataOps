# RailGuard Phase 10 — Release Candidate Freeze and Deployment Handoff

- Date: 2026-12-15 (host timezone Asia/Calcutta)
- Baseline: `7cba04b041f465df8f1fe241e464179b7181cd73`
- Branch: `main`, tracking `origin/main`
- Freeze status: **FROZEN** at baseline
- Release gate: **RED — 47 HIGH findings remain**
- Real staging deployment: **NOT EXECUTED**
- Verdict: **BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**
- Production readiness: **NOT CLAIMED**

No cloud resource, DNS change, credential creation, repository setting change,
production database access or public deployment was performed.

## 1. Release-candidate baseline

| Item | Value |
| --- | --- |
| Source commit | `7cba04b041f465df8f1fe241e464179b7181cd73` |
| Branch | `main` |
| Remote | `origin/main` |
| Image tag | `railguard-phase7-backend:release` |
| Image manifest | `sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815` |
| Repository digest | `railguard-phase7-backend@sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815` |
| Image size | 528946461 bytes |
| Runtime user | appuser, uid/gid 10001 |
| Application image | Waitress, read-only root, dropped capabilities |
| Freeze scope | no application feature or frontend visual change |

Release-candidate manifest:
`docs/reports/PHASE10-release-candidate-manifest.json`.

## 2. Phase 1–9 publication lineage

The source ancestry includes the Phase 7 security-gate commit,
`1abe6df600f7d21f217ccbb4aa95818644e11b28`, and the Phase 8 preflight commit,
`3d464a29ecc85d86ff636e4c3b609033d8db998a`. The Phase 9 evidence commit is
`7cba04b041f465df8f1fe241e464179b7181cd73`, the frozen source baseline.

The reports for Phases 3–9 remain present under `docs/reports/` and describe
implemented work, local evidence, external blockers and prior decisions.

## 3. Vulnerability and supply-chain inventory

Trivy 0.77.0 refreshed the DB and scanned the exact release image.

| Severity | Count |
| --- | ---: |
| CRITICAL | 0 |
| HIGH | 47 |
| MEDIUM | 70 |
| LOW | 72 |
| UNKNOWN | 16 |
| Image secrets | 0 |

This matches the Phase 9 inventory exactly. No finding was suppressed, ignored,
reclassified or hidden.

### HIGH finding disposition

Most 47 HIGH findings are unresolved Debian/base-package findings:

- util-linux/mount/blkid/login/bsdutils: 24 rows across `CVE-2026-76642` and
  `CVE-2026-78408`/`78409`/`78410`, no fixed package version in the result set;
- libsqlite3-0: CVE-2026-119373, CVE-2026-119374, CVE-2026-119379 and related
  2026/legacy SQLite CVEs, no fixed package version in the result set;
- ncurses/libtinfo/ncurses-bin: CVE-2025-69720, no fixed package version;
- libsystemd0/libudev1: CVE-2026-16742, no fixed package version;
- libacl1: CVE-2026-54369, no fixed package version;
- perl-base: CVE-2026-9538, no fixed package version;
- OpenSSL/libssl/legacy providers: the latest available package is present, but
  CVE-2026-95690 and CVE-2026-121481 remain in the result set with no fixed version.

No verified fixed package upgrade is available for the remaining HIGH set in the
current Debian result feed. Pip application-package findings are metadata in the
base Python layer; pip is absent from `/opt/venv/bin/pip` and is not used at runtime.

Runtime mitigations do not suppress findings:

- uid/gid 10001;
- read-only root filesystem;
- dropped capabilities and no-new-privileges;
- no JDK/Hadoop/build tool/runtime in final image;
- Waitress, not the Flask development server;
- loopback backend and nginx edge;
- Host allow-list, proxy trust and rate-limit protections;
- Supabase signature/issuer/audience/expiry verification;
- server-side identity allow-lists and tenant ownership controls.

### SBOM and supply chain

- CycloneDX components: 118
- SPDX packages: 119
- SPDX format: 2.3
- image secrets: 0

## 4. Release gate

The release gate is fail-closed:

- CRITICAL threshold: 0
- HIGH threshold: 0
- MEDIUM/LOW/UNKNOWN remain visible
- JSON/SARIF/SBOM/digest artifacts are uploaded by CI
- scanner: Trivy 0.77.0
- action: `aquasecurity/trivy-action@0.28.0`

Passing threshold test: synthetic report with 0 CRITICAL/0 HIGH exits 0.
Failing threshold test: the release image reports 47 HIGH and exits 1.

## 5. Full acceptance results

| Check | Result |
| --- | --- |
| `docker compose config` | exit 0 |
| Release gate targeted tests | 24 passed |
| Security suite | 204 passed |
| Bandit/pip-audit/detect-secrets | clean |
| SQLite full suite | 598 passed, 22 skipped, 4 warnings |
| Disposable PostgreSQL full suite | 618 passed, 2 skipped, 4 warnings |
| Migration | 0001 applied and verified |
| Frontend build | exit 0 |
| Frontend type-check | exit 0 |
| Production npm audit | 0 vulnerabilities |
| Workflow YAML | parsed successfully |
| Container acceptance | uid/gid 10001, read-only, capabilities dropped, Waitress |
| Health/ready/live | 200 in isolated rehearsals |
| Unauthenticated system API | 401 in isolated rehearsal |
| `git diff --check` | exit 0 |
| Frontend visual files | unchanged |

PostgreSQL skips:

- symlink-dependent backup test: symlinks unavailable;
- HDFS/YARN test: daemons unavailable.

## 6. Environment-variable inventory

Secret values are omitted; only names and requirements are listed.

### Required at runtime

| Variable | Requirement |
| --- | --- |
| `SECRET_KEY` | strong unique secret, never placeholder |
| `FLASK_ENV` / `FLASK_DEBUG` | production/staging profile; debug false |
| `RATE_LIMIT_PER_MINUTE` | greater than 0 |
| `TRUST_PROXY_HEADERS` | true only when nginx is the sole backend path |
| `TRUSTED_HOSTS` | exact staging host names, no wildcard |
| `CORS_ORIGINS` | blank for same-origin or exact origins |
| `AUTH_REQUIRED` | true |
| `SUPABASE_URL` | staging Supabase HTTPS project URL |
| `SUPABASE_JWKS_URL` | staging JWKS endpoint or approved derivation |
| `SUPABASE_JWT_ISSUER` | staging issuer URL |
| `SUPABASE_JWT_AUDIENCE` | staging audience, normally authenticated |
| `SUPABASE_ANON_KEY` | public staging anon key only |
| `AUTH_ALLOWED_USER_IDS` | non-empty approved UUID allow-list |
| `AUTH_ADMIN_USER_IDS` | approved admin UUID allow-list |
| `AUTH_JWT_ALGORITHMS` | leave default or set explicit asymmetric list |
| `VITE_SUPABASE_URL` | baked into nginx image build |
| `VITE_SUPABASE_ANON_KEY` | public value baked into nginx image build |
| `DATABASE_URL` | runtime PostgreSQL DSN with TLS |
| `DATABASE_MIGRATION_URL` | separate migration/owner DSN |
| `DATABASE_SSL_MODE` | require or verify-full |
| `DATABASE_MIGRATIONS_REQUIRED` | true |
| `DATABASE_AUTO_MIGRATE` | false |
| `HTTP_PORT` | approved public HTTP/edge port |

Do not set `VITE_DATABASE_URL`. Never put the Supabase service-role key or migration
credentials in frontend build arguments, git, logs or reports.

## 7. Staging deployment procedure

### 7.1 Preflight

```bash
python scripts/staging_preflight.py --env staging
python scripts/validate_environment.py --profile staging
```

Both must complete without unsafe findings. The preflight tool never prints secret values.

### 7.2 Migration

Before starting the application:

```bash
python scripts/migrate_database.py
python scripts/migrate_database.py --verify-only
```

Migration requirements:

- dedicated migration/owner role;
- runtime role separate from migration role;
- PostgreSQL TLS require/verify-full;
- no application startup DDL;
- migration 0001 current before traffic cutover.

### 7.3 Build and start

```bash
docker compose config
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail=200 railguard nginx
```

The backend stays on loopback; external traffic uses nginx. Staging TLS must be
terminated by an approved edge/host in front of nginx.

### 7.4 Health and smoke checks

```bash
curl -fsS https://<staging-host>/health
curl -fsS https://<staging-host>/ready
curl -fsS https://<staging-host>/live
curl -i https://<staging-host>/api/v1/system/status
curl -i https://<staging-host>/
```

Expected local/release-candidate behavior:

- health/ready/live 200 where dependencies are ready;
- unauthenticated API 401;
- foreign Host header 400;
- allow-listed staging user 200 for allowed API routes;
- non-allow-listed user 403;
- expected admin 200 on admin-only route;
- browser sign-in and system-status panel work.

## 8. Rollback and recovery

Application rollback:

1. Remove staging traffic or reduce capacity.
2. Start the previous immutable image revision.
3. Re-run health, ready, live, browser and API smoke checks.
4. Do not edit database data as an application rollback shortcut.

Data rollback:

1. Stop application writes or route traffic away.
2. Use a verified backup/PITR point approved for the release window.
3. Restore into a scratch database or snapshot first.
4. Verify migration version, role grants and sample data.
5. Execute a controlled cutover or forward repair.

PostgreSQL backup, restore and PITR procedures are in:

- `docs/operations/backup_recovery.md`
- `docs/operations/postgresql_migration.md`
- `docs/operations/postgresql_acceptance.md`

## 9. Incident response

- `/ready` failure: inspect database/storage, but do not restart in a loop.
- Authentication outage: keep AUTH_REQUIRED=true and do not bypass auth.
- Suspected cross-tenant access: inspect `railguard.audit`, admin overrides and
  allow-list configuration.
- Disk pressure: back up first; never delete database/raw storage to free space.
- Stuck jobs: identify active job, cancel queued work, then retry explicitly.
- Rollback: preserve logs, audit evidence and immutable image version.

## 10. External prerequisite register

| Prerequisite | Status | Required evidence |
| --- | --- | --- |
| Staging Supabase project | Missing | project URL, JWKS/issuer/audience approval |
| Public anon key | Missing | public value supplied outside git |
| Allow-listed staging identities | Missing | approved user/admin UUID list |
| Staging PostgreSQL/TLS | Missing | endpoint, TLS handshake and role grants |
| Migration role | Missing | owner role and migration test evidence |
| Runtime role | Missing | least-privilege CRUD role |
| Backup/PITR | Missing | provider policy plus restore evidence |
| Restore drill | Missing | scratch restore/PITR acceptance |
| Staging hostname/TLS | Missing | hostname, certificate and trust chain |
| Trusted proxy decision | Missing | exact nginx/TLS topology and Host allow-list |
| Deployment platform | Missing | platform target and authorization |
| CI secrets | Missing | secret inventory presence only |
| Required checks/branch policy | Missing | repository-owner confirmation |
| HIGH finding disposition | Not resolved locally | approved upstream fix or signed risk acceptance |

## 11. Release candidate freeze

The source release candidate is frozen at
`7cba04b041f465df8f1fe241e464179b7181cd73`. Only verified release-blocking defects
or approved handoff-document fixes may follow this freeze.

The 47-HIGH release gate remains red. This is a handoff artifact, not an authorization
to deploy or claim staging acceptance.

## 12. Final staging-readiness decision

**BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**

Local implementation is complete and repeatable, but no real staging environment,
identity provider, database, hostname, TLS, backup/PITR or deployment authorization
has been supplied. The previous 99% local implementation score remains the same;
real staging acceptance is not measurable until external evidence exists.
