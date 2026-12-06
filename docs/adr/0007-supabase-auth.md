# ADR-0007: Supabase Auth with backend JWKS verification

- Status: Accepted
- Date: 2026-12-06
- Deciders: Engineering lead, security owner
- Supersedes: [ADR-0005](0005-defer-authentication.md)

## Context

ADR-0005 deferred authentication and constrained RailGuard to a trusted private
host. That posture blocks public deployment. Building a bespoke identity system
(password storage, reset flows, MFA, session lifecycle) is a large, high-risk
surface that is not the project's differentiator. A managed identity provider
removes most of that risk while keeping the backend as the only authority for
authorisation.

## Decision

1. **Supabase Auth is the identity provider.** Users sign in with email and
   password from the React SPA or the legacy Jinja screens. The browser stores
   the Supabase session (`railguard-auth`) and sends the access token as
   `Authorization: Bearer <token>`.
2. **The backend verifies tokens itself.** It fetches and caches the project
   JWKS and checks the signature, issuer, audience and expiry. It does not
   accept identity or role claims from anywhere else.
3. **Authorisation is a server-side allow-list.** `AUTH_ALLOWED_USER_IDS` and
   `AUTH_ADMIN_USER_IDS` map Supabase user IDs to `user` / `admin`. The token's
   `user_metadata`, `app_metadata` or custom `role` claim is ignored.
4. **Every `/api/v1/*` route is protected** by a single global guard. `/health`,
   `/ready` and `/live` remain public for probes. CORS preflight is exempt from
   auth because browsers do not attach credentials to it.
5. **Missing, invalid or expired tokens return 401; authenticated but
   unlisted accounts return 403.** A JWKS outage returns 503 rather than
   silently allowing access.
6. **Fail closed.** Production and staging refuse to start with
   `AUTH_REQUIRED=false`, the testing bypass enabled, incomplete Supabase
   settings, or an empty allow-list.
7. **No secrets in the repository.** Only the public anon key reaches the
   browser; the `service_role` key is never used by this application.
8. **SQLite, local storage and the private-LAN Docker deployment are unchanged.**
   Auth is configured there rather than bypassed.

## Consequences

- Public deployment now has a real authentication boundary with no bespoke
  credential storage.
- Every deployment must provision a Supabase project and maintain the user
  allow-list. Adding a user is an environment change, not a UI action.
- All allow-listed users still share one dataset namespace. Dataset ownership
  and tenant isolation remain future work; the allow-list must stay small and
  trusted.
- The backend depends on the JWKS endpoint at runtime. Keys are cached, but a
  cold start with Supabase down returns 503 until the endpoint is reachable.
- Legacy Jinja screens need the public anon key to start a login; without it
  they show an "authentication not configured" state instead of leaking data.
- The testing profile keeps a bypass so the functional suite does not need a
  Supabase project. Production validation rejects that bypass.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Build first-party password auth | Large credential-handling surface, slower, no MFA or reset flows out of the box |
| Trust Supabase `user_metadata.role` | Users can edit their own metadata; it is not an authorisation boundary |
| Verify tokens only in the frontend | Any caller can bypass the SPA and call the API directly |
| Use the shared JWT secret instead of JWKS | Secrets cannot be rotated safely and symmetric verification hides key provenance |
| Keep anonymous access on the private LAN | Would require a second, weaker code path and risk accidental exposure |
| Add per-dataset ownership now | Valuable but larger; Phase 1 deliberately stops at an explicit allow-list |
