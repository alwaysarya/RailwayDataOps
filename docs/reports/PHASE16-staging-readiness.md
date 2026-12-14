# PHASE16 Staging Prerequisites & Acceptance Readiness

## 1. Baseline and frozen-release evidence

- Baseline (verified): `main` = `origin/main` = `08c016c8fca6fd325b248144b0e7511b59f6fe39`.
- Worktree: clean at verification start (`git status --short` empty). No reset/clean/force-push/amend/rebase/history rewrite.
- Frozen Phase 10 release preserved unchanged: image `railguard-phase7-backend@sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815`, base `python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` (from `configs/container_vulnerability_watch.json` / Phase 10 evidence). No Dockerfile/SBOM/release artifact/frontend/runtime behavior changes.
- Phase 11?15 artifacts intact: `backend/core/config_validation.py`, `scripts/staging_preflight.py`, `.env.example`, `configs/container_vulnerability_watch.json`, `scripts/check_container_cve_watch.py`, `docs/operations/container_vulnerability_watch.md`, `.github/workflows/container-cve-watch.yml`, and security tests present.

## 2. Full prerequisite matrix (statuses)

See `docs/operations/STAGING_ACCEPTANCE_MATRIX.md` for the complete per-prerequisite matrix (evidence required, location, method, status, external owner, exact acceptance condition).

| # | Prerequisite | Status |
|---|---|---|
| 1 | Staging Supabase URL/JWKS/issuer/audience/public anon key | MISSING / BLOCKED |
| 2 | Approved staging user/admin UUID allow-lists | MISSING / BLOCKED |
| 3 | PostgreSQL TLS endpoint + separate runtime/migration roles/DSNs | MISSING / BLOCKED |
| 4 | Migration application and verification evidence (staging DB) | BLOCKED |
| 5 | Backup/PITR config + successful restore drill evidence | MISSING / BLOCKED |
| 6 | Staging hostname/TLS/trusted reverse-proxy topology | MISSING / BLOCKED |
| 7 | Exact TRUSTED_HOSTS + trusted proxy configuration | MISSING / BLOCKED |
| 8 | Non-wildcard CORS policy | VERIFIED (local rule) / MISSING (staging value confirmation) |
| 9 | Deployment platform + explicit authorization | MISSING / BLOCKED |
| 10 | CI staging secrets, required checks, branch protection | UNKNOWN / BLOCKED |
| 11 | Container vulnerability gate 0 CRITICAL / 0 HIGH | BLOCKED |
| 12 | Immutable deployment digest + browser/API smoke + independent sign-off | MISSING / BLOCKED |

## 3. Local validation results

All checks were read-only/presence-only; no secrets printed.

- `python scripts/staging_preflight.py --env staging` -> **exit 1** (fail-closed). Missing: AUTH_REQUIRED true, positive rate limit, TRUST_PROXY_HEADERS true, Supabase URL/JWKS/issuer/audience, identity/admin allow-lists, PostgreSQL DSN/TLS, distinct migration role, TRUSTED_HOSTS, frontend Supabase URL/anon key, backup/PITR evidence, restore drill evidence, deployment platform, CI secrets readiness, required checks. Pass: CORS wildcard absent.
- `python scripts/validate_environment.py --profile staging` -> **NOT READY / exit 1** (fail-closed). Findings: RATE_LIMIT_PER_MINUTE must be >0; TRUSTED_HOSTS required; AUTH_REQUIRED must be true; DATABASE_URL required (PostgreSQL, no SQLite fallback); DATABASE_MIGRATION_URL required/distinct.
- `python scripts/check_container_cve_watch.py --manifest configs/container_vulnerability_watch.json --format text` -> **exit 0**. Summary: `total=11 fix_available_for_rebuild=0 affected_no_fix=11 unknown=0 resolved_in_installed=0`. Eligibility: `BLOCKED_NO_UPSTREAM_FIX` (rebuild_eligible=false).
- Tests: `python -m pytest -q tests/security/test_container_cve_watch.py tests/security/test_config_validation.py tests/security/test_staging_preflight.py` -> **87 passed**.

No services/containers started/stopped/modified. No unknown/production DB connections. No cloud/DNS/repo/CI secret changes.

## 4. Missing external inputs and responsible owners

| Missing input/evidence | Responsible owner |
|---|---|
| Staging Supabase URL/JWKS/issuer/audience/public anon key (staging project) | Identity/platform owner |
| Approved staging user/admin UUID allow-lists | Product/security owner |
| Staging PostgreSQL TLS endpoint (non-loopback) + separate runtime/migration DSNs/roles | Platform/DB owner |
| Migration apply + verify evidence on staging DB | Platform/DB owner |
| Backup/PITR configuration + successful restore drill evidence | Platform/DB owner |
| Staging hostname/DNS/TLS + trusted reverse-proxy topology | Infra/platform owner |
| Exact TRUSTED_HOSTS value(s) + confirmed TRUST_PROXY_HEADERS deployment setting | Infra/platform owner |
| Explicit staging CORS origin confirmation (no wildcard) | Deploy owner |
| Deployment platform/target + explicit deployment authorization | Release/platform owner |
| CI staging secrets (presence), required checks, branch protection confirmation | Repo/admin owner |
| Upstream fixed Debian/Python base image for 11 CVEs + candidate rebuild evidence (SBOM/Trivy 0/0/smoke/regressions) | Release/security owner (after upstream fix) |
| Immutable staging deploy + browser/API smoke + independent acceptance sign-off | Release/QA/stakeholder owners |

## 5. Security/CVE status

- Frozen image remains unchanged and **not remediated**: `sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815`.
- Phase 15 monitor (live, read-only) confirms all 11 tracked CVEs remain `affected_no_fix` on Debian trixie: CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410, CVE-2026-54369, CVE-2025-69720, CVE-2026-119373, CVE-2026-119374, CVE-2026-119379, CVE-2026-16742, CVE-2026-9538.
- Eligibility: **BLOCKED_NO_UPSTREAM_FIX**. A changed base-image digest alone is not proof of fix. No candidate built/scanned; no vulnerability suppression or gate weakening.

## 6. Test results

- Relevant security/config/preflight tests: **87 passed** (`tests/security/test_container_cve_watch.py`, `tests/security/test_config_validation.py`, `tests/security/test_staging_preflight.py`).
- Staging preflight/validator: both fail closed as expected for missing external staging inputs.
- No full-suite rerun required for this docs/evidence-only phase; prior Phase 13/15 code tests passed and no runtime code changed.

## 7. Exact changed files and commit verification

- Changed files (this phase only): `docs/operations/STAGING_ACCEPTANCE_MATRIX.md`, `docs/reports/PHASE16-staging-readiness.md`.
- Commit: recorded in final handoff after staged secret scan and normal push.
- Remote verification: recorded via `git ls-remote --heads origin main` after push.

## 8. Local readiness percentage

**~99.5%** (local code/config/monitoring/docs guardrails in place; no safe CVE remediation available; staging config inputs intentionally absent).

## 9. External staging readiness percentage

**0% verified** (all external staging prerequisites and acceptance evidence remain missing/unverified; container vulnerability gate remains red).

## 10. One consolidated next action

Obtain the external staging prerequisites (Supabase staging project + allow-lists, TLS PostgreSQL + distinct runtime/migration roles, backup/PITR + restore drill evidence, hostname/TLS/trusted-proxy/CORS deployment values, deployment authorization, CI secrets/checks/branch-protection confirmation) and in parallel watch for upstream Debian/Python-base fixes for the 11 CVEs; when fixes exist, run an isolated candidate rebuild with fresh SBOM/Trivy (0/0) and full smoke/regressions before any staging deploy.

**Final verdict:** BLOCKED ? EXTERNAL STAGING PREREQUISITES MISSING
