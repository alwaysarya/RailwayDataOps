# RailGuard Phase 8 — Final Staging Acceptance Preparation

- Date: 2026-12-14 (host timezone Asia/Calcutta)
- Baseline: `19f6d83f99b38a1108d51065e3f393e1ce060214`
- Branch: `main`, tracking `origin/main`
- Status: **BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**
- Real staging deployment: **NOT EXECUTED**
- Staging acceptance: **NOT CLAIMED**
- Production readiness: **NOT CLAIMED**

No cloud infrastructure, DNS, credential, real database, repository setting or
public deployment was touched.

## 1. Repository baseline

- `HEAD == origin/main == 19f6d83f99b38a1108d51065e3f393e1ce060214` at start.
- Phase 7 security-gate commit `1abe6df600f7d21f217ccbb4aa95818644e11b28` is an ancestor.
- Phase 7 report commit `19f6d83f99b38a1108d51065e3f393e1ce060214` is an ancestor.
- Working tree was clean at baseline.

## 2. Fresh vulnerability reassessment

Trivy 0.77.0 downloaded a fresh vulnerability database and rescanned
`railguard-phase7-backend:release`.

Fresh exact totals:

| Severity | Phase 7 baseline | Fresh Phase 8 scan | Change |
| --- | ---: | ---: | ---: |
| CRITICAL | 0 | 0 | 0 |
| HIGH | 47 | 47 | 0 |
| MEDIUM | 70 | 70 | 0 |
| LOW | 72 | 72 | 0 |
| UNKNOWN | 16 | 16 | 0 |
| Image secrets | 0 | 0 | 0 |

The fresh scan produced 205 exact findings common with the prior scan, with zero
exact findings added and zero removed. The remaining inventory consists mainly
of Debian packages with no fixed version in the current result set.

### 2.1 Remaining remediation ownership

- Debian/upstream package findings: util-linux, mount, blkid, login, bsdutils,
  libc/glibc, ncurses, systemd/udev, SQLite, Perl, tar, PAM and OpenSSL.
- Python package findings: pip metadata remains visible from package layers; pip
  is removed from the runtime virtualenv and has no active runtime executable.
- Fixed package findings: none beyond already upgraded package versions in the
  final Trixie runtime image. The fresh database reports pip fixes 25.3/26.0/
  26.1/26.1.2/26.2.0 for package metadata, but pip is intentionally absent from
  the runtime venv.
- No justified broad application dependency upgrade was made.
- No base switch was made; Alpine and distroless remain unsupported without a
  separate compatibility build, and Bookworm introduced CRITICAL findings.

No finding was suppressed, ignored or hidden.

## 3. Staging preflight tool

Implemented `scripts/staging_preflight.py`.

Properties:

- staging-only argument profile;
- presence checks for Supabase, JWKS, issuer, audience and allow-lists;
- presence checks for PostgreSQL DSN, migration DSN and TLS mode;
- presence checks for backup/PITR and restore evidence;
- hostname, deployment platform, CI secret and required-check readiness checks;
- never prints configured values or DSNs;
- rejects external/unknown PostgreSQL hosts in default checks;
- optional `--read-only-db` uses only `TEST_STAGING_POSTGRES_URL` and issues `SELECT 1`;
- does not deploy, mutate DNS, create credentials or contact Supabase.

Local execution:

- exit 1;
- every external prerequisite was reported as BLOCKED;
- no secret or DSN value was printed.

Tests:

- missing staging inputs fail;
- unknown PostgreSQL hosts are rejected;
- TLS `disable` is rejected;
- missing read-only DSN is rejected;
- configured values/DSNs do not appear in output.

## 4. CI/CD release gates

Validated:

- `aquasecurity/trivy-action@0.28.0` is pinned;
- JSON scans include CRITICAL/HIGH/MEDIUM/LOW/UNKNOWN;
- CRITICAL and HIGH thresholds default to zero;
- threshold failures block promotion;
- JSON, SARIF, CycloneDX, SPDX, image ID/digest artifacts are uploaded;
- container smoke runs uid 10001, read-only, dropped capabilities, `/health`,
  `/ready`, `/live` and unauthenticated system API 401;
- workflow YAML files parse successfully;
- failing and passing threshold scenarios are unit-tested.

Current gate status:

- CRITICAL: 0, passes;
- HIGH: 47, fails the zero-HIGH threshold;
- release gate remains intentionally red.

## 5. Container acceptance

Patched Phase 7 image:

- image: `railguard-phase7-backend:release`;
- image manifest: `sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815`;
- repository digest: `railguard-phase7-backend@sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815`;
- size: 528946461 bytes;
- runtime user: appuser uid/gid 10001;
- Waitress command: verified;
- GCC/G++/Java/Hadoop: absent.

SBOM:

- CycloneDX: 118 components;
- SPDX: 119 packages;
- both generated successfully;
- 0 image secret findings in the Trivy release scan.

Isolated rehearsal: health/ready/live/root/auth endpoints passed on loopback in
Phase 7 and the container was cleaned. Phase 8 did not retain or start another
container because the Phase 7 acceptance artifact and Dockerfile remained unchanged.

## 6. Docker Compose and deployment package

- `docker compose config` exit 0;
- no existing port conflict used for rehearsal;
- backend loopback bind retained;
- read-only filesystem, dropped capabilities and no-new-privileges retained;
- migration instructions use `DATABASE_MIGRATION_URL` before startup;
- rollback instructions remain in the deployment and operations runbooks;
- no real deployment or DNS change was executed.

## 7. Full verification

| Check | Result |
| --- | --- |
| Fresh Trivy DB/scan | 0 CRITICAL, 47 HIGH, 70 MEDIUM, 72 LOW, 16 UNKNOWN |
| Preflight tests | 24 passed |
| Trivy gate/container tests | 24 passed |
| Security suite | 204 passed in 34.20s |
| Bandit/pip-audit/detect-secrets | clean |
| Full SQLite suite | 598 passed, 22 skipped, 4 warnings in 246.75s |
| Disposable PostgreSQL suite | 618 passed, 2 skipped, 4 warnings in 239.53s |
| Migration apply/verify | migration 0001 applied and verified |
| Frontend build | exit 0 |
| Frontend type-check | exit 0 |
| Production npm audit | 0 vulnerabilities |
| Docker Compose config | exit 0 |
| Workflow YAML | both workflow files parsed |
| `git diff --check` | exit 0 |
| Frontend visuals/layout | unchanged |

Disposable PostgreSQL resource cleanup:

- container `railguard-phase8-pg16` removed;
- volume `railguard-phase8-pg16-data` removed;
- port 55440 listener gone;
- existing port 5432/PostgreSQL 19 service unchanged;
- existing port 3000/5000 services remained healthy.

## 8. External staging prerequisites

Missing/not supplied:

- staging Supabase project URL/JWKS/issuer/audience;
- public anon key and allow-listed staging user/admin UUIDs;
- staging PostgreSQL endpoint with TLS;
- separate runtime and migration roles;
- backup/PITR policy and verified restore evidence;
- staging hostname and external TLS termination;
- deployment platform target and authorization;
- CI staging secrets and required-check readiness;
- real staging browser/API acceptance results.

## 9. Reproducible staging deployment runbook

1. Supply staging values only through an external secret store or staging `.env`;
2. Run `python scripts/staging_preflight.py --env staging`;
3. Add `TEST_STAGING_POSTGRES_URL` only for an explicitly authorized read-only check;
4. Confirm `/ready` includes database and storage;
5. Build the backend and nginx images;
6. Generate CycloneDX/SPDX SBOMs;
7. Run the Trivy JSON gate with CRITICAL/HIGH zero thresholds;
8. Apply migrations through `DATABASE_MIGRATION_URL` and verify 0001;
9. Start nginx/backend containers;
10. Verify `/health`, `/ready`, `/live` and unauthenticated `/api/v1/system/status`;
11. Sign in with an allow-listed staging user and verify user/admin roles;
12. Run browser/API/restore acceptance and record evidence;
13. Promote only after independent owner approval and external gate completion.

Never put the service-role key or a production DSN in Compose, the frontend or git.

## 10. Local release readiness and remaining blockers

Local implementation/readiness: **99%**.

Current release gate: **BLOCKED** because 47 HIGH findings remain and the policy
requires zero HIGH findings.

Real staging acceptance: blocked by external identity, database, host, backup,
deployment and CI prerequisites.

## 11. Git publication record

| Milestone | Commit | Status |
| --- | --- | --- |
| Staging preflight implementation | `3d464a29ecc85d86ff636e4c3b609033d8db998a` | pushed and remote-verified |
| Phase 8 evidence report | staged for verified publication | evidence complete |

No incomplete or failed work is published.

## 12. Verdict

**BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**

Phase 8 completes every safe local preflight, test and evidence task. It does not
claim staging acceptance or production readiness.
