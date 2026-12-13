# Authentication and authorisation

Phase 1 of the public-deployment plan replaces the deferred-auth posture of
[ADR-0005](../adr/0005-defer-authentication.md) with Supabase Auth for identity and
backend token verification for authorisation. See
[ADR-0007](../adr/0007-supabase-auth.md) for the decision record.

The design has three rules:

1. **Identity comes from Supabase.** Users sign in with Supabase Auth. The
   browser receives a short-lived access token.
2. **The backend verifies every token itself.** It checks the signature against
   the project's JWKS endpoint plus the issuer, audience and expiry. It never
   trusts identity or role headers, query parameters or unverified claims.
3. **Authorisation comes from the server.** Only Supabase user IDs listed in the
   backend environment may use the API. Roles (`user` / `admin`) are derived
   from those lists, never from `user_metadata` or any client-supplied value.

## Request flow

```
Browser
  |  sign in (email + password)            -> Supabase Auth
  |  <-- access token + refresh token
  |
  |  GET /api/v1/datasets
  |  Authorization: Bearer <access token>
  v
Flask API
  |  JWKS fetch/cache (signature, iss, aud, exp)
  |  allow-list lookup by token `sub`
  |  <-- 200  (allowed)
  |  <-- 401  (missing / invalid / expired token)
  |  <-- 403  (valid account, not on the allow-list)
  |  <-- 503  (JWKS temporarily unreachable)
```

The React SPA and the legacy Jinja screens share one Supabase session in
browser storage (`railguard-auth`), so signing in on either surface unlocks both.

## Protected and public routes

| Route | Access |
| --- | --- |
| `/health`, `/ready`, `/live` | Public |
| `/api/v1/auth/me` | Authenticated + allow-listed |
| Every other `/api/v1/*` route | Authenticated + allow-listed |
| Jinja pages (`/dashboard`, `/datasets`, ...) | HTML is served, but all data calls require a session; the page is covered by a sign-in overlay until then |
| `/` landing page | Public |

CORS is exact-origin only. A request `Origin` must appear verbatim in
`CORS_ORIGINS`; otherwise no `Access-Control-Allow-Origin` header is emitted.
Wildcards are rejected at startup. Bearer tokens are used, so CORS credentials
are never enabled.

## Supabase project setup

1. Create a Supabase project.
2. Enable **asymmetric JWT signing keys** (Project Settings -> API -> JWT Keys)
   so the backend can verify tokens against JWKS. Legacy symmetric secrets
   cannot be verified through JWKS.
3. Create the user accounts under Authentication -> Users.
4. Copy:
   - Project URL, e.g. `https://abcdefghijklmnop.supabase.co`
   - `anon` / public API key (safe for browsers)
   - The UUID of each approved user
5. Do **not** copy the `service_role` key into the frontend, templates, Docker
   image or this repository.

The backend derives these defaults from `SUPABASE_URL`:

```
SUPABASE_JWKS_URL     = <SUPABASE_URL>/auth/v1/.well-known/jwks.json
SUPABASE_JWT_ISSUER   = <SUPABASE_URL>/auth/v1
SUPABASE_JWT_AUDIENCE = authenticated
```

## Environment variables

### Backend (`.env`)

| Variable | Required | Purpose |
| --- | --- | --- |
| `AUTH_REQUIRED` | Yes | Must stay `true`; production refuses `false` |
| `SUPABASE_URL` | Yes | Project URL used to derive the issuer and JWKS URL |
| `SUPABASE_JWKS_URL` | Yes (derived) | JWKS endpoint used for signature verification |
| `SUPABASE_JWT_ISSUER` | Yes (derived) | Expected `iss` claim |
| `SUPABASE_JWT_AUDIENCE` | Yes | Expected `aud` claim (`authenticated` for user tokens) |
| `SUPABASE_ANON_KEY` | Yes | Public anon key rendered into the legacy Jinja screens so they can start a login |
| `AUTH_ALLOWED_USER_IDS` | Yes | Comma-separated Supabase user UUIDs allowed to use the API |
| `AUTH_ADMIN_USER_IDS` | No | Comma-separated UUIDs that receive the server-side `admin` role |
| `AUTH_JWT_ALGORITHMS` | No | Allowed signing algorithms; defaults to `RS256,ES256` |
| `CORS_ORIGINS` | No | Comma-separated exact frontend origins; blank means same-origin only |

`SUPABASE_ANON_KEY` is public by design, but it still belongs in the environment
so it can be rotated without editing source. The `service_role` key must never
be configured anywhere in this project.

### Frontend (`frontend/.env`)

| Variable | Required | Purpose |
| --- | --- | --- |
| `VITE_SUPABASE_URL` | Yes | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Yes | Public anon key; must match `SUPABASE_ANON_KEY` on the backend |
| `VITE_API_BASE_URL` | No | API base override; defaults to `/api/v1` |

Both values are compiled into the browser bundle. Never put the `service_role`
key in a `VITE_*` variable.

## Local development

1. Copy the templates:

   ```bat
   copy .env.example .env
   copy frontend\.env.example frontend\.env
   ```

2. Fill in `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `AUTH_ALLOWED_USER_IDS`,
   `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`.
3. Start the backend and frontend as described in `AGENTS.md`.
4. Open `http://127.0.0.1:3000/`, sign in with a Supabase user, and confirm
   `GET /api/v1/auth/me` returns your server-derived role.

Without Supabase settings the SPA stays locked on an "Authentication not
configured" screen and the Jinja screens show the same message. That is the
intended fail-closed behaviour.

## Private-LAN Docker deployment

`deploy/env.production.example` documents the full production profile. In short:

- Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`; they are passed as build
  arguments so Vite bakes them into the SPA.
- Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWKS_URL`,
  `SUPABASE_JWT_ISSUER`, `SUPABASE_JWT_AUDIENCE`, `AUTH_ALLOWED_USER_IDS` and
  optionally `AUTH_ADMIN_USER_IDS` for the backend container.
- Keep `RATE_LIMIT_PER_MINUTE` greater than zero and `SECRET_KEY` strong.
- Same-origin deployments can leave `CORS_ORIGINS` blank. If the SPA is served
  from another origin, list that exact origin.

The production profile refuses to start if authentication is disabled, the
testing bypass is on, the Supabase settings are incomplete, or no user is
allow-listed.

## Roles and authorisation

- `admin` is granted only when the user ID appears in `AUTH_ADMIN_USER_IDS`.
- Everything else on the allow-list is `user`.
- Claims such as `role`, `user_metadata.role` or `app_metadata` are ignored.
- `/api/v1/system/status` (storage paths, runtime, Hadoop/WSL diagnostics) is
  restricted to `admin`. Other allow-listed users receive `403`; the React and
  legacy Settings screens show an "administrator access required" state instead
  of the diagnostics.
- Dataset ownership is enforced. An allow-listed user only reaches datasets
  whose `owner_id` equals their immutable JWT subject. The allow-list remains
  the account-level authorisation boundary.

### Ownership isolation (implemented)

Per-dataset ownership is implemented in `backend/core/tenancy.py` and enforced
in the service layer, so nested resources cannot bypass their parent dataset:

1. `datasets.owner_id` (nullable `TEXT`) is populated from the verified JWT
   `sub` on every upload. Client-supplied owner values are ignored; explicit
   owners are only accepted by trusted in-process import/migration code.
2. Every dataset-scoped read and write checks visibility in the service layer
   (`dataset_service`, `job_service`, `report_service`, `lineage_service`):
   dataset read/list/delete/download, jobs, reports, profiles, rule
   evaluations, anomaly runs, comparisons, distributed runs and lineage.
3. Cross-user access returns `404` with the same body as a missing resource, so
   existence is never disclosed.
4. Legacy or imported rows with `owner_id IS NULL` are **not** visible to
   ordinary users. Only an explicitly authorised administrator (or a controlled
   ownership-migration process) can access them, and each such access is
   written to the `railguard.audit` log as `legacy-unowned`.
5. Admin override is explicit: every cross-owner or legacy access is audited as
   `admin_override`. Admins are configured through `AUTH_ADMIN_USER_IDS` only.
6. Background job threads execute under a trusted system identity because the
   job was authorised when it was created; job and report reads still re-check
   the parent dataset for the requesting user.
7. The browser never queries the tables directly; it uses the Flask API with
   the anon key only for Auth.

Regression tests in `tests/security/test_tenant_isolation.py` prove the
ownership contract for every resource category; the PostgreSQL variant runs in
`tests/database/test_postgres_integration.py`. See
[PostgreSQL migration §9](../operations/postgresql_migration.md) for the
implementation detail and the accompanying single-instance restriction.

## Testing

The `testing` profile sets `AUTH_TESTING_BYPASS = true` so the existing
functional suite can exercise business behaviour without a Supabase project.
Production and staging reject the bypass. Auth-specific tests switch it off and
inject `AUTH_VERIFIER`, a callable `token -> claims`; the JWT verifier contract
is covered separately with a locally generated RSA key.

`AUTH_VERIFIER` is for tests and local diagnostics only. It is not read from the
environment and must never be wired to a deployment.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| `401` immediately after sign-in | Clock skew, wrong project, or symmetric keys; enable asymmetric JWT signing so JWKS exposes public keys |
| `401` only for legacy pages | Backend `SUPABASE_ANON_KEY` missing or different from the frontend key |
| `403` for a valid account | User UUID is not in `AUTH_ALLOWED_USER_IDS` / `AUTH_ADMIN_USER_IDS`, or the endpoint is admin-only (`/api/v1/system/status`) |
| `503` on every API call | JWKS endpoint unreachable from the backend (network, proxy, DNS) |
| CORS error with a correct token | Request origin is not listed verbatim in `CORS_ORIGINS` |
| App shows "Authentication not configured" | `VITE_SUPABASE_URL` / `VITE_SUPABASE_ANON_KEY` were missing at build time |

401 responses carry `WWW-Authenticate: Bearer`. Error bodies use the standard
JSON envelope and never include token contents, filesystem paths or secrets.

## Related documents

- [ADR-0007: Supabase Auth with backend JWKS verification](../adr/0007-supabase-auth.md)
- [ADR-0005: Defer authentication (superseded)](../adr/0005-defer-authentication.md)
- [Secrets management](secrets_management.md)
- [Threat model](threat_model.md)
- [API contract](../api/openapi.yaml)
