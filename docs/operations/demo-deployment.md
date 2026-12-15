# RailGuard Restricted Demo — External Prerequisites & Operator Checklist (Canonical)

**Status:** LOCAL READINESS CHECKLIST ONLY. **Not a public deployment. Not production/staging readiness evidence. Not a claim that Render Free can reliably process CSV jobs.**
**Baseline (verified):** `main` = `origin/main` = `ec26e0fa32604c2dcfc0360aafc321a2c62939a0` (Phase 38). Phase 10 frozen release/image/SBOMs unchanged. Phase 10 ancestry preserved.
**Scope:** restricted Render (backend Docker) + Vercel (frontend SPA) demo only. Separate from production/staging.

## Canonical sources (use these; avoid duplicate checklists)
- This file: definitive external-prerequisites/operator checklist.
- Render startup/PORT contract: `docs/operations/render-free-demo.md`
- Vercel project/env wiring reference: `docs/operations/vercel-frontend-deployment.md`, `docs/operations/vercel-preview-wiring-checklist.md`
- Sanitized env templates (placeholders only): `configs/demo.env.example`, `frontend/vercel.env.example`
- Demo runtime config: `configs/demo.yaml`, `docker-compose.demo.yml`, `infrastructure/nginx/nginx.demo.conf`

## Render Free limitations (explicit)
- **512 MB RAM:** small image + Python/Waitress/pandas can exceed memory; 5 MB upload / 1 active job reduces but does **not** guarantee reliability.
- **Ephemeral filesystem:** uploads/cleaned files/reports/logs/SQLite/local state are lost on restart, deploy, or sleep. No S3/R2/object-storage adapter exists.
- **Sleep/restart interrupts in-process jobs:** background jobs run in-process threads; interrupted jobs are recovered as `failed` (never `completed`) and are **not resumed**.
- **No production or durable-storage claims.** No always-on/SLA guarantee on free tiers.

## Mandatory security gate (non-negotiable)
- **Current CVE monitor result (Phase 39 recheck):** `BLOCKED_NO_UPSTREAM_FIX` — `total=11 fix_available_for_rebuild=0 affected_no_fix=11 unknown=0 resolved_in_installed=0` (same 11 Debian Trixie CVEs; no upstream fix available).
- **Required before any deployment candidate claim:** fresh Trivy evidence showing **0 CRITICAL / 0 HIGH** for the exact candidate image, plus required smoke/regression evidence.
- **Prohibited:** suppressing/downgrading findings, weakening Trivy thresholds, blindly upgrading base image, claiming digest change = remediation, altering Phase 10 frozen release/artifacts, deploying before gate clears.

## Prerequisite checklist (consolidated)

| # | Prerequisite | Exact operator action | Where to perform | Required non-secret output/evidence | Can do before CVE gate clears? | Must NEVER share in chat / commit to Git |
|---|---|---|---|---|---|---|
| 1 | Supabase project & auth configuration | Create/select Supabase project for demo; enable email/password (or approved auth method); configure redirect/site URL policy as needed; create allowed demo user(s); record user UUIDs for allow-list. | Supabase Dashboard (Auth/Users/Project settings) | Screenshot/note: project exists, auth enabled, allow-listed user UUIDs recorded internally (IDs may be treated as sensitive identifiers; prefer redacted evidence), JWKS/issuer/audience endpoints known. | Yes (prep only) | Service-role key, JWT secrets, passwords, recovery secrets, API secret keys, raw access tokens. |
| 2 | PostgreSQL runtime role/DSN (Supabase Postgres) | Provision Supabase PostgreSQL; create/use least-privilege runtime role/DSN for app runtime (`DATABASE_URL`); enforce SSL. | Supabase Dashboard (Database/Connection settings) | Confirmation note: runtime DSN created (redacted), SSL mode required (`require`/`verify-full`), role is non-migration/runtime-scoped. | Yes (prep only) | `DATABASE_URL` value, passwords, full DSN/connection string, host credentials. |
| 3 | Separate PostgreSQL migration role/DSN | Create separate migration/owner role/DSN (`DATABASE_MIGRATION_URL`) different from runtime DSN; least privilege appropriate for migrations. | Supabase Dashboard / DB admin SQL | Confirmation note: migration DSN exists, is different from runtime DSN, TLS required. | Yes (prep only) | `DATABASE_MIGRATION_URL` value, passwords, full DSN. |
| 4 | PostgreSQL TLS verification | Set `DATABASE_SSL_MODE=require` (or `verify-full` where supported/validated). Confirm connection requires TLS. | Render env vars + Supabase DB config | Env checklist shows `DATABASE_SSL_MODE` set; connection test evidence recorded without DSN/secrets (pass/fail + timestamp). | Yes | DSNs, cert private material, passwords. |
| 5 | Database migration & schema verification | Run migrations against target demo DB using migration DSN (`python scripts/migrate_database.py` or approved project command) in controlled operator environment; verify schema version/state. | Operator shell with approved access (not CI secrets exposed), target Supabase Postgres | Non-secret evidence: migration command used, success/fail output summary, schema/version check result, timestamp. | Yes (prep only; no production claim) | Migration DSN, runtime DSN, passwords, dump contents with sensitive data. |
| 6 | Backup & restore evidence | Confirm Supabase backup/PITR capability for the selected plan; perform/obtain restore drill evidence appropriate to demo scope (or document limitation). For demo-only, record explicit RPO/RTO/restore limitation. | Supabase Dashboard/backups docs; operator runbook | Non-secret evidence: backup enabled/status, restore drill date/result or explicit limitation statement. | Yes | Backup files containing data, credentials, DSNs. |
| 7 | Render Docker service configuration | Create Render Web Service (Docker). Set: Root Directory `.`, Dockerfile Path `./Dockerfile`, Docker Build Context `.`, Health Check Path `/health`, Start Command `python scripts/start_production.py --profile demo --host 0.0.0.0` (omit `--port` so Render `PORT` is honored), Plan Free. | Render Dashboard | Screenshot/checklist: service settings match exactly; no secret values shown. | Yes (config prep only; deploy blocked by CVE gate) | Render API keys, deploy hooks, env var values, private logs with tokens. |
| 8 | Render demo environment variables (names only) | Set required env vars from `configs/demo.env.example`: `RAILGUARD_PROFILE=demo`, `SECRET_KEY`, `MAX_UPLOAD_BYTES=5242880`, `MAX_CONCURRENT_JOBS=1`, `ENABLE_HADOOP_INTEGRATION=false`, `RATE_LIMIT_PER_MINUTE` (>0), `AUTH_REQUIRED=true`, Supabase/JWT allow-list vars, DB vars (`DATABASE_URL`,`DATABASE_MIGRATION_URL`,`DATABASE_SSL_MODE=require|verify-full`,`DATABASE_MIGRATIONS_REQUIRED=true`,`DATABASE_AUTO_MIGRATE=false`), `TRUST_PROXY_HEADERS=true`, `TRUSTED_HOSTS=<render-service-hostname>`, `CORS_ORIGINS=https://<vercel-origin>`. Leave `VITE_*` off backend. | Render Dashboard (Environment) | Non-secret checklist: variable names present, demo-safe values confirmed (5MB/1 job/Hadoop off/auth on/rate limit on). | Yes (prep only) | All secret values (SECRET_KEY, DSNs, anon key if treated as project config in screenshots, tokens), full env dumps. |
| 9 | Vercel frontend project configuration | Create/configure Vercel project for `frontend/`. Settings: Root Directory `frontend`, Framework Vite, Install `npm ci`, Build `npm run build`, Output `dist`, Node 22. | Vercel Dashboard | Screenshot/checklist of project settings (no secret values). | Yes | Vercel tokens, team secrets, `.env` contents. |
| 10 | Vercel Preview environment variables | Set Preview env vars (names only): `VITE_API_BASE_URL=https://<backend-host>/api/v1`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`. Do **not** set `VITE_AUTH_DISABLED`. No backend secrets. | Vercel Dashboard (Project Settings > Environment Variables > Preview) | Checklist: required names present for Preview; `VITE_AUTH_DISABLED` absent; no service-role/JWT/DSN vars present. | Yes (prep only) | `SUPABASE_SERVICE-ROLE_KEY`, JWT secrets, DB DSNs, any backend secret, private tokens. |
| 11 | Exact CORS origins & trusted backend hostnames | Set backend `CORS_ORIGINS` to exact Vercel origin(s) (comma-separated, no wildcard). Set `TRUSTED_HOSTS` to exact Render backend hostname(s) (no wildcard). Ensure `VITE_API_BASE_URL` points to matching backend `/api/v1`. | Render backend env vars; Vercel env vars; verify domains in dashboards | Non-secret record: exact origin/host values reviewed (can be redacted in public artifacts) and match configured env names. | Yes | Do not publish unnecessary internal host inventories; never share secrets alongside hosts. |
| 12 | HTTPS/TLS & trusted proxy configuration | Ensure Render/Vercel HTTPS endpoints used; set `TRUST_PROXY_HEADERS=true` only behind trusted Render proxy; keep HTTP disabled/redirected by platform; confirm backend TLS DB settings. | Render/Vercel platform settings + backend env | Evidence: HTTPS URL used, health endpoint reachable over HTTPS, proxy-header setting documented. | Yes | TLS private keys/certs, proxy secrets. |
| 13 | Smoke tests & restricted-demo acceptance | After deploy is authorized and gate is cleared: verify `GET /health`, `/ready`, `/live`; login/auth; upload <=5MB accepted; >5MB rejected; second concurrent job rejected; job completes/fails safely; interrupted job recovered as failed after restart; CORS allows only intended origin; no secrets in browser bundle/network config beyond public anon key/URL. | Browser + operator shell (curl) + Render/Vercel logs (redacted) | Redacted test log with timestamps, endpoints checked, pass/fail, and explicit note "restricted demo only / no production claim". | **No — requires authorized deploy; deployment blocked until CVE gate clears + fresh Trivy 0/0** | Auth tokens, passwords, DSNs, service-role key, raw logs containing secrets. |
| 14 | CVE/release gate clearance (security-blocked) | Monitor upstream fixes; when fixed, perform isolated candidate rebuild + fresh SBOMs + fresh Trivy scan (0 CRITICAL/0 HIGH) + smoke + full regression. | Local controlled build environment / CI with approved secrets handling | Fresh Trivy report evidence (0/0), SBOMs, test results, candidate digest. | **Blocked now (no upstream fix)** | Scanner tokens/credentials if any, private registry credentials. |

## Ready / Pending / Security-blocked (operator view)

### Ready now (local/repo prep)
- Canonical checklist consolidated (this file).
- Render PORT/start-command contract documented (`scripts/start_production.py` supports `PORT`; default Dockerfile CMD hardcodes `--port 5000` so Render Start Command must omit `--port`).
- Demo profile/config/tests present (`demo` profile, 5MB cap, 1 job, Hadoop off, fail-closed validation).
- Sanitized env templates present (`configs/demo.env.example`, `frontend/vercel.env.example`).
- CVE monitor workflow operational (read-only, daily/manual, fail-closed).

### Pending operator/external actions (can be prepared before gate clears; do NOT deploy)
- Supabase project/auth/users/allow-list setup.
- Supabase Postgres runtime DSN + separate migration DSN + TLS mode selection.
- Migration run + schema verification evidence.
- Backup/restore evidence (or explicit demo limitation record).
- Render service config/env var entry (names/values set in dashboard; no deploy until gate clears).
- Vercel project config + Preview env var entry.
- Exact CORS origin / trusted host alignment.
- HTTPS/TLS/proxy confirmation.

### Security-blocked (cannot clear locally now)
- CVE gate: 11 affected_no_fix, no fresh Trivy 0 CRITICAL/0 HIGH evidence. **No deployment candidate until cleared.**
- Any actual Render/Vercel demo deployment, smoke-test acceptance on deployed environment, or public demo claim.
- Production/staging readiness claims.

## Next exact operator action
1. **Prepare external config inputs (no secrets in chat):** create/confirm Supabase project + Postgres, create separate runtime and migration DSNs with TLS, create allow-listed demo user UUID(s), and decide exact Render/Vercel hostnames/origins.
2. **Record non-secret evidence** using the table above (names/presence/yes-no/timestamps only).
3. **Do not deploy** until CVE monitor reports a fixed-version candidate and a rebuilt candidate passes fresh Trivy 0 CRITICAL/0 HIGH + smoke/regression.

## Conservative completion estimates (no dates)
- Local restricted-demo code/config/docs readiness: **~85%**
- External operator prerequisite preparation (accounts/env/DB/TLS/CORS/hosts): **~0% verified**
- Security gate clearance (CVE/Trivy 0/0): **0% (blocked by upstream)**
- Authorized restricted demo deployment + smoke acceptance: **0%**
- Production/staging readiness: **0% / not applicable to this demo path**
