# Vercel Frontend Deployment (RailGuard)

This document prepares the **frontend SPA** for Vercel. The Flask backend and Hadoop processing remain separate services (platform-neutral; AWS-portable later).

## Scope / boundary
- **Vercel:** `frontend/` static Vite SPA only.
- **Not on Vercel:** Flask API, Waitress, PostgreSQL, file storage, Hadoop/HDFS/YARN/MapReduce, background jobs. These must run on a separately deployed backend/worker host.
- Frozen Phase 10 backend release/artifacts remain unchanged. The 0 CRITICAL / 0 HIGH Trivy gate remains mandatory.

## Vercel project settings
- **Root Directory:** `frontend`
- **Framework Preset:** Vite
- **Install Command:** `npm ci`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **Node.js:** use a current LTS compatible with repo CI (Node 22).

`frontend/vercel.json` pins these settings and provides SPA fallback routing (`filesystem` first, then `index.html`).

## Required environment variables (Vercel)
Set in Vercel Project Settings (Preview/Production as appropriate). Only public browser-safe values:

| Variable | Required | Purpose |
|---|---|---|
| `VITE_SUPABASE_URL` | yes (when auth enabled) | Supabase project URL (public). |
| `VITE_SUPABASE_ANON_KEY` | yes (when auth enabled) | Supabase anon/public key only. **Never use service_role/JWT secret.** |
| `VITE_API_BASE_URL` | required for deployed backend | Absolute backend API base, e.g. `https://<backend-host>/api/v1`. If omitted, frontend uses `/api/v1` (only works when same-origin proxy exists). |
| `VITE_AUTH_DISABLED` | local dev only | Must not be used for real staging/production. Production builds ignore dev bypass (`import.meta.env.DEV` gated). |

No backend secrets (`SECRET_KEY`, `DATABASE_URL`, `SUPABASE_JWT_*` secrets, service role keys) belong in Vercel.

## Backend CORS / auth requirements (external backend)
Configure the separately deployed Flask backend:
- `CORS_ORIGINS` must include the exact Vercel frontend origin(s) (no wildcard). Include preview origin policy explicitly if previews are used.
- `TRUSTED_HOSTS` must include the backend public hostname (exact).
- `TRUST_PROXY_HEADERS=true` only behind a trusted reverse proxy.
- Supabase JWT verification remains server-side (`SUPABASE_URL/JWKS/ISSUER/AUDIENCE`, allow-lists). Tenant isolation remains enforced server-side.
- Keep `/health`, `/ready`, `/live` public; `/api/v1/*` authenticated.

## Routing / assets
- App uses hash-based navigation (`#/...`), so deep links do not require server-side route knowledge.
- Vite `base: './'` produces relative asset paths compatible with static hosting.
- `vercel.json` includes SPA fallback as a safe default.

## Hadoop / processing
- Hadoop/HDFS/YARN/MapReduce execution stays on the backend/worker infrastructure, never in Vercel serverless functions.
- Frontend only calls backend job/distributed endpoints (`/api/v1/jobs`, `/api/v1/distributed/*`) via `VITE_API_BASE_URL`.
- Job status/progress contracts remain backend-owned.

## AWS portability (future)
- Keep frontend static on Vercel (or any CDN) and point `VITE_API_BASE_URL` to AWS-hosted backend.
- Move backend container to ECS/EKS/EC2; keep PostgreSQL as RDS/managed PG; keep object/file storage external; keep Hadoop/EMR/worker boundary separate.
- No frontend code change required beyond environment values.

## Verification checklist (local)
```powershell
cd frontend
npm ci
npx tsc --noEmit
npm run build
npm audit --omit=dev --audit-level=high
```
For deployed preview/production: confirm browser loads, sign-in works, API calls reach configured backend, CORS allows only intended origins, and authenticated/tenant-isolated endpoints behave as expected.


## Preview/production wiring checklist
- See docs/operations/vercel-preview-wiring-checklist.md for the exact per-environment variable/origin mapping and operator-input checklist.
- Sanitized Vercel env template: `frontend/vercel.env.example` (placeholders only; no secrets).
