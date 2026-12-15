# Render Free Demo (Restricted) - Phase 33/35 compatibility note

**Status:** configuration/startup compatibility patch for a restricted demo. **Not a public deployment. Not production/staging readiness evidence. Not a claim that Render Free can reliably process CSV jobs.**

## What Phase 33 changes (minimal)
- `scripts/start_production.py` accepts `demo` profile (fail-closed demo validation remains enforced) in addition to `production|staging`.
- `scripts/start_production.py` reads Render `PORT` env var with strict validation (1-65535). Invalid/missing `PORT` falls back safely to configured/default 5000.

## Render Free limitations (must be understood)
- **Ephemeral filesystem:** uploads/cleaned files/reports/logs/SQLite data on local disk are lost on restart, deploy, or sleep.
- **Service sleep/restarts:** in-process background jobs are interrupted. Recovery marks interrupted jobs as `failed` (never `completed`) on next startup; jobs are **not resumed**.
- **512 MB RAM:** small image + pandas processing can exceed memory. Demo limits reduce risk (5MB upload, 1 active job) but do **not** guarantee reliable processing.
- **No Hadoop:** demo runs local pandas mode only (`ENABLE_HADOOP_INTEGRATION=false`).

## Required demo env (names only; set in Render dashboard, no secrets in repo)
Use `configs/demo.env.example` as the source of truth. Minimum critical names:
- `RAILGUARD_PROFILE=demo`
- `SECRET_KEY`
- `MAX_UPLOAD_BYTES=5242880`
- `MAX_CONCURRENT_JOBS=1`
- `ENABLE_HADOOP_INTEGRATION=false`
- `RATE_LIMIT_PER_MINUTE` (>0)
- `AUTH_REQUIRED=true`
- Supabase: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWKS_URL`, `SUPABASE_JWT_ISSUER`, `SUPABASE_JWT_AUDIENCE`, `AUTH_JWT_ALGORITHMS`, `AUTH_ALLOWED_USER_IDS`/`AUTH_ADMIN_USER_IDS`
- DB (Supabase Postgres recommended): `DATABASE_URL`, `DATABASE_MIGRATION_URL`, `DATABASE_SSL_MODE=require` (or verify-full), `DATABASE_MIGRATIONS_REQUIRED=true`, `DATABASE_AUTO_MIGRATE=false`
- Edge: `TRUST_PROXY_HEADERS=true`, `TRUSTED_HOSTS=<render-service-hostname>`, `CORS_ORIGINS=https://<vercel-origin>`
- Render provides `PORT` automatically.

## Render dashboard values (Docker)
- Root Directory: `.`
- Dockerfile Path: `./Dockerfile`
- Docker Build Context: `.`
- Health Check Path: `/health`
- Start Command (**required** for Render Free): `python scripts/start_production.py --profile demo --host 0.0.0.0`

### PORT / start-command contract (important)
- The default Dockerfile CMD is: `python scripts/start_production.py --host 0.0.0.0 --port 5000`.
- Because it passes `--port 5000` explicitly, the explicit CLI `--port` takes precedence and **overrides Render's `PORT` environment variable**. Therefore the default Dockerfile CMD is **not acceptable for Render routing** when Render assigns a dynamic `PORT`.
- The required Render Start Command intentionally **omits `--port`**: `python scripts/start_production.py --profile demo --host 0.0.0.0`. With `--port` omitted, `scripts/start_production.py` uses Render's `PORT` env var (strictly validated) and falls back safely to 5000 only when `PORT` is missing/invalid.
- Do not add `--port` to the Render Start Command unless you intentionally want a fixed port and know the platform routing matches.

## Safety / release gates (unchanged)
- Frozen Phase 10 release artifacts unchanged.
- CVE/Trivy gate remains mandatory (currently blocked by upstream-no-fix state per watch manifest). No weakening.
- Auth/tenant isolation/CORS/trusted hosts/rate limiting/TLS expectations remain enforced.
