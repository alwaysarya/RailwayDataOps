# Vercel Preview/Production Wiring Checklist (Phase 20)

**Baseline:** `main` = `origin/main` = `b2e7313a9795517e1b2b2db27dde306ddff72599` (Phase 19 verified).  
**Scope:** local configuration preparation only. No deploy, no Vercel project creation, no DNS/TLS, no CI secrets, no external infra, no invented hostnames/secrets.

## 1) Vercel project settings (verified)

| Setting | Value | Source |
|---|---|---|
| Root Directory | `frontend` | `frontend/vercel.json`, repo layout |
| Framework | Vite | `frontend/vercel.json` |
| Install Command | `npm ci` | `frontend/vercel.json` |
| Build Command | `npm run build` | `frontend/vercel.json` / `frontend/package.json` |
| Output Directory | `dist` | `frontend/vercel.json` / `frontend/vite.config.ts` |
| SPA routing | rewrite `/(.*)` -> `/index.html` | `frontend/vercel.json` |
| Asset/base path | relative (`base: './'`) | `frontend/vite.config.ts` |
| Node | use CI-compatible LTS (Node 22) | ops doc / CI convention |

## 2) Environment variables (Vercel) — sanitized

Set in Vercel Project Settings per environment. Values are operator inputs; do not invent.

| Variable | Preview | Production | Notes |
|---|---|---|---|
| `VITE_API_BASE_URL` | `<BACKEND_API_BASE_URL_PREVIEW>` (**operator input**) | `<BACKEND_API_BASE_URL_PRODUCTION>` (**operator input**) | Must be absolute backend API base ending with `/api/v1` (e.g. `https://<backend-host>/api/v1`). If omitted, frontend falls back to `/api/v1` which only works with same-origin proxy (not Vercel+separate backend). |
| `VITE_SUPABASE_URL` | `<SUPABASE_URL_PREVIEW_OR_STAGING>` (**operator input**) | `<SUPABASE_URL_PRODUCTION>` (**operator input**) | Public Supabase project URL. Must match the backend's configured Supabase project for that environment. |
| `VITE_SUPABASE_ANON_KEY` | `<SUPABASE_ANON_PUBLIC_KEY_PREVIEW_OR_STAGING>` (**operator input**) | `<SUPABASE_ANON_PUBLIC_KEY_PRODUCTION>` (**operator input**) | Public anon key only. **Never** service_role/JWT secret. |
| `VITE_AUTH_DISABLED` | **must NOT be set** | **must NOT be set** | Local-dev escape hatch only; gated by `import.meta.env.DEV` so production builds ignore it. Do not use for real preview/production. |

Template: `frontend/vercel.env.example` (placeholders only).

## 3) Exact origin/host relationship (no wildcards)

| Item | Preview | Production | Rule |
|---|---|---|---|
| Vercel frontend origin | `<VERCEL_PREVIEW_ORIGIN>` (**operator input**) | `<VERCEL_PRODUCTION_ORIGIN>` (**operator input**) | Exact `https://...` origin. Do not invent. |
| Backend `CORS_ORIGINS` | must include exact preview origin(s) intended to call that backend | must include exact production origin only | Comma-separated exact origins; **wildcard `*` is rejected** by config validation and ignored at runtime. No preview origin in production backend unless explicitly approved. |
| Backend `TRUSTED_HOSTS` | exact preview backend host name(s) | exact production backend host name(s) | Exact host names (no wildcard). Required in production-like profiles. Must match the host serving the backend API. |
| Frontend `VITE_API_BASE_URL` | points to preview backend `/api/v1` | points to production backend `/api/v1` | Frontend calls backend directly; backend must allow that frontend origin via CORS and accept its Host via TRUSTED_HOSTS. |
| Supabase project | preview/staging project | production project (or approved staging) | Frontend anon key/URL and backend JWT issuer/JWKS/audience must belong to the same intended Supabase project per environment. |

**Safety constraints (verified):**
- Wildcard CORS is impossible in production/staging: `backend/core/config_validation.py` rejects `*`; `backend/app/extensions.py` ignores wildcard entries.
- Auth bypass is impossible in production/staging: `AUTH_REQUIRED` must be true and `AUTH_TESTING_BYPASS` false (config validation); `VITE_AUTH_DISABLED` is dev-build gated in frontend.
- Backend secrets are not exposed to Vercel/frontend: only `VITE_*` public values belong in Vercel; backend DSNs/JWT secrets/service-role keys remain backend-only.
- Unsafe preview->production coupling is prevented by configuration: use separate `VITE_API_BASE_URL`/Supabase values per Vercel environment and separate backend `CORS_ORIGINS`/`TRUSTED_HOSTS` per backend environment; never point preview frontend at production backend unless explicitly authorized and CORS/hosts are intentionally set.

## 4) Operator inputs required (blocking for actual wiring)

- Exact Vercel Preview origin(s) (from Vercel project after creation/preview deploy).
- Exact Vercel Production origin (custom domain or vercel.app production domain).
- Exact backend preview API base URL and production API base URL.
- Supabase URL + anon public key for preview/staging and production (values not stored here).
- Confirmation that backend `CORS_ORIGINS`/`TRUSTED_HOSTS` are set to the exact values above per environment.

## 5) Do not do

- Do not deploy or create Vercel project.
- Do not modify DNS/TLS, CI secrets, or repo settings.
- Do not invent hostnames/origins/secrets.
- Do not weaken Trivy 0 CRITICAL / 0 HIGH gate.
