# Staging External Inputs & Operator Instructions (Phase 17)

**Purpose:** exact external inputs/actions required before real staging acceptance. This document contains **no secrets, no credentials, no UUIDs, no DSNs, no hostnames, and no infrastructure values**. All values must be supplied out-of-band by the responsible owner.

**Baseline:** `main` = `origin/main` = `805af18b3421f4d0cb119b184c9f1a22e51be477` (verified at Phase 17 start).  
**Frozen release (unchanged):** `railguard-phase7-backend@sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815` (Trivy gate still red; do not deploy as remediated).

## A. Requirement classification (from Phase 16 matrix)

| # | Requirement | Classification | Notes |
|---|---|---|---|
| 1 | Staging Supabase URL/JWKS/issuer/audience/public anon key | Requires external credentials/access | Values must be presence-checked only; never printed/logged. |
| 2 | Approved staging user/admin UUID allow-lists | Requires external credentials/access | UUIDs supplied by security/product owner; server-side allow-lists only. |
| 3 | PostgreSQL TLS endpoint + separate runtime/migration roles/DSNs | Requires external credentials/access | Non-loopback TLS DSNs; runtime and migration/owner roles must be distinct; never use SQLite fallback. |
| 4 | Migration application and verification evidence (staging DB) | Locally implementable after #3 (external DB/access) | Run only against explicitly provided staging DB; record evidence (no DSN values). |
| 5 | Backup/PITR config + successful restore drill evidence | Requires external credentials/access | Platform/DB owner performs/configures; evidence reference only. |
| 6 | Staging hostname/TLS/trusted reverse-proxy topology | Requires external credentials/access | Infra owner provides topology/hostname/TLS; no DNS/TLS changes by agent. |
| 7 | Exact `TRUSTED_HOSTS` + trusted proxy configuration | Requires external credentials/access (value) / Locally implementable (validation) | Hostname value supplied externally; preflight/validator enforce fail-closed. |
| 8 | Non-wildcard CORS policy | Already verified (local rule) + Requires external credentials/access (staging origin confirmation) | Wildcard rejected by code; explicit staging origin(s) must be confirmed. |
| 9 | Deployment platform + explicit authorization | Requires external credentials/access | Named target + written authorization required before deploy. |
| 10 | CI staging secrets, required checks, branch protection | Requires external credentials/access | Repo admin confirms; presence/names only, no secret values. |
| 11 | Container vulnerability gate 0 CRITICAL / 0 HIGH | Blocked by upstream CVE fixes | 11 CVEs currently `affected_no_fix`; monitor reports `BLOCKED_NO_UPSTREAM_FIX`. No suppression/gate weakening. |
| 12 | Immutable deployment digest + browser/API smoke + independent sign-off | Locally implementable after external prerequisites + #11 cleared + authorization | Only after authorized staging deploy; evidence required. |

## B. Exact external inputs required (presence-only)

Provide each item out-of-band. Do not paste secrets into chat/logs/tickets.

| Input (name only) | Owner | Required form/constraint | Acceptance check |
|---|---|---|---|
| `SUPABASE_URL` | Identity/platform | Staging Supabase project URL (HTTPS) | Present; consistent with issuer/JWKS project |
| `SUPABASE_JWKS_URL` | Identity/platform | JWKS URL for staging project | Present; HTTPS |
| `SUPABASE_JWT_ISSUER` | Identity/platform | Issuer for staging project | Present; matches staging project |
| `SUPABASE_JWT_AUDIENCE` | Identity/platform | Expected audience (e.g. `authenticated`) | Present |
| `SUPABASE_ANON_KEY` | Identity/platform | Public anon key only (never service_role/JWT secret) | Present; public key only |
| `VITE_SUPABASE_URL` | Identity/platform | Same staging project URL for frontend build | Present; matches backend project |
| `VITE_SUPABASE_ANON_KEY` | Identity/platform | Same public anon key for frontend build | Present; public key only |
| `AUTH_ALLOWED_USER_IDS` | Product/security | Approved staging user UUID allow-list (comma-separated) | Present; server-side only |
| `AUTH_ADMIN_USER_IDS` | Product/security | Approved staging admin UUID allow-list (comma-separated) | Present as needed; server-side only |
| `DATABASE_URL` | Platform/DB | PostgreSQL DSN, non-loopback, TLS (`sslmode=require` or `verify-full`) | Present; PostgreSQL; TLS; non-loopback |
| `DATABASE_MIGRATION_URL` | Platform/DB | Separate migration/owner PostgreSQL DSN, distinct from runtime | Present; distinct from `DATABASE_URL`; TLS/non-loopback |
| `DATABASE_SSL_MODE` | Platform/DB | `require` or `verify-full` when not encoded in DSN | Meets TLS requirement |
| `TRUSTED_HOSTS` | Infra/platform | Exact staging hostname(s), comma-separated, no wildcard | Present; exact host(s) only |
| `TRUST_PROXY_HEADERS` | Infra/platform | `true` when behind trusted nginx/reverse proxy | `true` for staging proxy topology |
| `CORS_ORIGINS` | Deploy owner | Explicit allowed origin(s) or empty for same-origin; no `*` | No wildcard |
| `RATE_LIMIT_PER_MINUTE` | Deploy owner | Positive integer (e.g. 60) | > 0 |
| `AUTH_REQUIRED` | Deploy owner | `true` | true |
| `DEPLOYMENT_PLATFORM` | Release/platform | Named platform/target identifier (non-secret) | Present |
| Backup/PITR evidence reference | Platform/DB | Evidence that PITR/backup configured | Reference recorded (no secrets) |
| Restore drill evidence reference | Platform/DB | Evidence of successful restore/PITR drill | Reference recorded (no secrets) |
| CI staging secrets readiness confirmation | Repo admin | Confirmation secrets exist (names only) | Confirmed (no values) |
| Required checks / branch protection confirmation | Repo admin | Confirmation required checks + protection active | Confirmed |
| Deployment authorization | Release owner | Explicit written authorization for staging deploy | Recorded |

## C. Operator instructions (when inputs are provided)

### C1. Pre-deploy local validation (no secrets in output)
```powershell
# Set env vars in the operator's secure shell/session (do NOT echo values).
python scripts/staging_preflight.py --env staging
python scripts/validate_environment.py --profile staging
```
Expected: both exit 0 only when required staging inputs are present/safe. If non-zero, stop (fail closed).

### C2. Migration (staging DB only, explicit authorization)
```powershell
# Use the migration/owner DSN only for migrations; do not print it.
python scripts/migrate_database.py --status
python scripts/migrate_database.py
python scripts/migrate_database.py --verify-only
```
Record: migration version/status output (no DSN). Do not connect to unknown/production DBs.

### C3. CVE gate (must pass before deployment)
```powershell
python scripts/check_container_cve_watch.py --manifest configs/container_vulnerability_watch.json --format text
```
- `BLOCKED_NO_UPSTREAM_FIX` or unknown => **no rebuild/deploy claim**.
- `ELIGIBLE_FOR_CANDIDATE_REBUILD` => only then: isolated candidate rebuild, fresh SBOMs, fresh Trivy (must be 0 CRITICAL/0 HIGH), container smoke, full regressions. Do not replace frozen release artifacts.

### C4. Staging deploy (only after C1 passes, C3 gate satisfied, authorization granted)
- Deploy immutable image digest only.
- Verify `/health`, `/ready`, `/live` and authenticated API behavior.
- Run browser/API smoke tests; confirm tenant isolation (cross-user access returns 404).
- Capture evidence (no secrets/tokens/DSNs).

### C5. Acceptance sign-off
- Independent reviewer confirms smoke results, security gates, and prerequisite evidence.
- Do not claim acceptance before sign-off is recorded.

## D. Safety rules (non-negotiable)
- Never bypass 0 CRITICAL / 0 HIGH Trivy gate. No suppressions.
- Never print/log/commit secrets, DSNs, tokens, UUIDs, or private keys.
- Never deploy to production. Never modify DNS/TLS/repo settings/CI secrets.
- Never use SQLite as staging fallback. Staging DB must be PostgreSQL+TLS with distinct runtime/migration roles.
- Preserve frozen Phase 10 release/image/SBOM evidence.
