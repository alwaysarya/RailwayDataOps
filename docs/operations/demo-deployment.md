# Restricted Public Demo Deployment (Phase 31)

**Status:** local demo-runtime milestone only. **Not a public deployment. Not production/staging readiness evidence.**
**Frozen Phase 10 release artifacts remain unchanged.** Production/staging configs and security gates remain unchanged.

## What this adds (separate from production)
- `configs/demo.yaml` — demo profile (debug off, 5MB upload, Hadoop disabled).
- `docker-compose.demo.yml` — demo compose overlay (separate container names/volumes; hardening preserved).
- `infrastructure/nginx/nginx.demo.conf` — demo nginx `client_max_body_size 5m`.
- `configs/demo.env.example` — sanitized template (placeholders only; no secrets).
- Runtime guards: `MAX_CONCURRENT_JOBS` (demo requires 1), demo upload cap validation (5MB), Hadoop disabled in demo, startup/interrupted-job recovery remains fail-safe (interrupted jobs marked failed, never successful).

## Demo architecture (limited)
- Frontend: Vercel Hobby (static SPA) — external, not deployed by this milestone.
- Backend: single Flask+Waitress container/VM, pandas/local mode only (`ENABLE_HADOOP_INTEGRATION=false`).
- DB/Auth: Supabase Free PostgreSQL + Supabase Auth JWT/JWKS (server-side). No service-role/JWT secret in frontend.
- Storage: local persistent disk/volume (existing contract). **No R2/S3/object storage adapter**.
- Limits: `MAX_UPLOAD_BYTES=5242880` (5 MB), `MAX_CONCURRENT_JOBS=1`, rate limiting enabled.

## What works (limited demo)
- Authenticated SPA -> API flow (when correctly configured).
- Small CSV upload (<= 5 MB), profiling/quality, local pandas cleaning job, job status, reports/downloads for completed jobs.
- Interrupted queued/running jobs are recovered as `failed` with explicit error (never `completed`).

## What does NOT work / not supported
- No 50 MB uploads (demo cap is 5 MB).
- No concurrent jobs (instance-wide cap 1).
- No Hadoop/HDFS/YARN/MapReduce.
- No durable object storage (local disk only); host loss can lose files.
- No same-VM PostgreSQL recommendation on 1GB hosts.
- No always-on/SLA guarantee on free tiers (sleep/restart/reclaim/capacity risks).
- No production/staging sign-off, no fresh Trivy 0/0 gate clearance, no backup/PITR/restore-drill evidence.

## Security preserved (must not weaken)
- `AUTH_REQUIRED=true`, Supabase JWT/JWKS server-side verification, server-side allow-lists/tenant isolation.
- Exact `CORS_ORIGINS`, exact `TRUSTED_HOSTS`, `TRUST_PROXY_HEADERS` only behind trusted proxy.
- Rate limiting enabled (`RATE_LIMIT_PER_MINUTE>0`).
- TLS required at edge (operator responsibility). No secrets in frontend/Vercel env beyond public anon key + public Supabase URL.
- `/metrics` not exposed publicly by nginx config.

## Local demo run (operator, no secrets committed)
1. Copy `configs/demo.env.example` to `.env.demo` locally and fill placeholders (do not commit).
2. Validate config: `docker compose --env-file .env.demo -f docker-compose.demo.yml config --quiet`
3. Start: `docker compose --env-file .env.demo -f docker-compose.demo.yml up -d --build`
4. Verify: `GET /health` 200, `GET /ready` 200, auth works, upload <=5MB works, >5MB rejected, second concurrent job rejected, restart marks interrupted job failed.

## Rollback (reversible)
- Stop demo stack: `docker compose --env-file .env.demo -f docker-compose.demo.yml down`
- Remove demo-only files if abandoning milestone (via normal reviewed git revert/commit; never force-push/reset history).
- Do not touch production/staging compose or Phase 10 artifacts.

## External requirements still needed (not performed)
- Real Supabase project/keys/allow-lists (values not in repo), backend host/VM, TLS/DNS/domain, Vercel env vars, CORS/TRUSTED_HOSTS exact values, PostgreSQL migration/backup/PITR evidence as applicable, and fresh CVE/release gate before any readiness claim.
