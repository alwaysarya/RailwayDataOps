# Staging Operator Handoff (Phase 21)

**Purpose:** consolidated local staging-input validation result and operator handoff. This file contains **no secrets, no credentials, no UUIDs, no DSNs, no hostnames, no tokens, and no private keys**. All external values must be supplied out-of-band by the responsible owner.

## Baseline (verified)
- main = origin/main = 4ff58c6845041a8150af55a90e1eada7610133d8 (Phase 20).
- Phase 20 ancestry present (4ff58c... is ancestor of HEAD).
- Worktree clean at Phase 21 start.
- Frozen Phase 10 release unchanged:
ailguard-phase7-backend@sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815 (base python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016). No release artifact/image/SBOM changes.

## Local validation executed (sanitized / local-only)
| Check | Command / scope | Result |
|---|---|---|
| Staging preflight (sanitized, no external values) | python scripts/staging_preflight.py --env staging | **FAIL (fail-closed, expected)**. 20 checks: **1 PASS / 19 BLOCKED / 0 FAIL(errors)**. PASS: CORS wildcard absent. BLOCKED: all required external/evidence inputs missing (see inventory). No values printed. |
| Environment validation (staging profile, sanitized disposable config) | python scripts/validate_environment.py --profile staging with empty auth/rate/proxy/host/CORS/DB URL/secret env and a disposable local temp DATABASE_PATH (removed after run) | **NOT READY (fail-closed, expected)**. Config findings: **5 FAIL / 0 WARN** (RATE_LIMIT_PER_MINUTE, TRUSTED_HOSTS, AUTH_REQUIRED, DATABASE_URL, DATABASE_MIGRATION_URL). Storage dirs: 4 OK. Database probe used disposable local SQLite path only (no external DB) and was cleaned. Hadoop probe reported unavailable daemons/local-mode info only. |
| Config/preflight/auth security tests | python -m pytest -q tests/security/test_config_validation.py tests/security/test_staging_preflight.py tests/security/test_auth.py | **82 passed**. |
| CVE monitor (read-only) | python scripts/check_container_cve_watch.py --manifest configs/container_vulnerability_watch.json --format text | **exit 0, BLOCKED_NO_UPSTREAM_FIX**. 	otal=11 fix_available_for_rebuild=0 affected_no_fix=11 unknown=0 resolved_in_installed=0. |
| Diff hygiene | git diff --check | **PASS**. |

## Missing external prerequisites (inventory, name-only)

Status key: **MISSING (external)** = operator-provided value/evidence required; **BLOCKED (upstream)** = cannot clear locally; **VERIFIED (local)** = code/rule/check verified locally.

| Area | Required input / evidence (name only) | Status | Notes |
|---|---|---|---|
| Vercel Preview | VITE_API_BASE_URL (preview backend /api/v1), VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY; exact Vercel Preview origin | MISSING (external) | See docs/operations/vercel-preview-wiring-checklist.md and
rontend/vercel.env.example. No values invented. |
| Vercel Production | VITE_API_BASE_URL (production backend /api/v1), VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY; exact Vercel Production origin | MISSING (external) | Same template; separate environment values. |
| Backend routing/CORS/hosts (preview) | Exact preview backend API base URL, exact backend trusted hostname(s), exact CORS_ORIGINS containing preview origin(s), TRUSTED_HOSTS containing backend host | MISSING (external) | Wildcard CORS rejected by local validation; exact values required. |
| Backend routing/CORS/hosts (production/staging) | Exact production/staging backend API base URL, trusted hostname(s), CORS_ORIGINS, TRUSTED_HOSTS, TRUST_PROXY_HEADERS=true (behind trusted proxy) | MISSING (external) | Fail-closed in staging preflight/validator. |
| Supabase/Auth (backend) | AUTH_REQUIRED=true, SUPABASE_URL, SUPABASE_JWKS_URL, SUPABASE_JWT_ISSUER, SUPABASE_JWT_AUDIENCE, SUPABASE_ANON_KEY (public) | MISSING (external) | Presence/shape checked only; no values printed. |
| Allow-lists | AUTH_ALLOWED_USER_IDS, AUTH_ADMIN_USER_IDS | MISSING (external) | Server-side only; UUIDs supplied out-of-band. |
| PostgreSQL staging runtime | DATABASE_URL (PostgreSQL, non-loopback, TLS
equire/
erify-full) | MISSING (external) | No unknown/real DB connections made. |
| PostgreSQL migration role | DATABASE_MIGRATION_URL (separate from runtime, non-loopback, TLS) | MISSING (external) | Distinct role required by preflight/validator. |
| Migration evidence | Staging migration apply/status/verify evidence (scripts/migrate_database.py --status/--verify-only after authorized staging DB access) | MISSING (external) | Local tooling exists; execution requires authorized staging DB. |
| Backup/restore | Backup/PITR configuration evidence; successful restore-drill evidence | MISSING (external) | Evidence references only. |
| Runtime safety | RATE_LIMIT_PER_MINUTE > 0, TRUST_PROXY_HEADERS=true (when proxied), TLS/reverse-proxy confirmation | MISSING (external) | Validator/preflight enforce fail-closed. |
| Deployment/CI governance | DEPLOYMENT_PLATFORM, CI staging secrets readiness confirmation, required checks/branch-protection confirmation, explicit deployment authorization | MISSING (external) | Presence/confirmation only; no repo/CI secret changes made. |
| CVE release gate | Fresh exact-digest Trivy scan proving 0 CRITICAL / 0 HIGH for a candidate image | BLOCKED (upstream) | 11 tracked CVEs remain ffected_no_fix; no candidate rebuild authorized by eligibility. |

## Fail-closed confirmations (local)
- Missing staging inputs cause staging_preflight.py to exit non-zero with BLOCKED statuses (no secret values).
- Staging profile validation fails closed when auth/rate limit/trusted hosts/DB URLs are missing or unsafe.
- Wildcard CORS is rejected/ignored by code and passes the wildcard-absence check only when not wildcard.
- Auth bypass is not permitted for staging/production profiles; frontend dev bypass is build-gated (import.meta.env.DEV).
- No real external DB connections were attempted; disposable local SQLite path used for validator DB probe was removed.

## Operator next steps (when external inputs are authorized)
1. Provide required values out-of-band (never in chat/logs/git). Use
rontend/vercel.env.example, .env.example, and docs/operations/vercel-preview-wiring-checklist.md.
2. Run local preflight/validation with the real staging env loaded in a secure shell (no echo):
   - python scripts/staging_preflight.py --env staging
   - python scripts/validate_environment.py --profile staging
3. Only after authorized staging DB access: run migration status/apply/verify using migration role; capture evidence (no DSNs).
4. Do not deploy or claim release-security clearance until CVE monitor reports ELIGIBLE_FOR_CANDIDATE_REBUILD and a fresh candidate passes Trivy 0 CRITICAL/0 HIGH + smoke + full regressions.
5. After explicit authorization and all prerequisites: perform staging deploy/smoke/acceptance with immutable digest evidence.

## References (existing, authoritative)
- docs/operations/vercel-preview-wiring-checklist.md
- docs/operations/STAGING_EXTERNAL_INPUTS.md
- docs/operations/STAGING_ACCEPTANCE_MATRIX.md
- docs/operations/container_vulnerability_watch.md
-
rontend/vercel.env.example
- .env.example
