# ADR-0005: Defer authentication but constrain network exposure

- Status: Superseded by [ADR-0007](0007-supabase-auth.md)
- Date: 2026-12-05
- Deciders: Engineering lead, security owner

> **Historical record.** The context and decision below describe the pre-Phase-1
> posture and are kept unchanged for traceability. The API now requires Supabase
> authentication; see [ADR-0007](0007-supabase-auth.md).

## Context

The API currently has **no authentication or authorization**: every dataset,
job, report and rule endpoint is anonymous, and the SPA fabricates a local
`admin` user purely for presentation. Building a correct identity system
(password hashing, sessions, CSRF, RBAC, audit log, login UI) is a milestone of
its own (M3). Shipping a half-built auth layer would be worse than none: it
would create a false sense of security.

## Decision

1. Authentication is **deferred to milestone M3**, and this is documented
   explicitly in the assessment, architecture docs and UI.
2. Until then, the service is supported **only on a trusted, private host or
   localhost**. It must not be exposed to an untrusted network.
3. Existing compensating controls stay in place: security headers, same-origin
   CORS allow-list, upload extension/size validation, server-generated stored
   filenames, parameterised SQL, path-stripping serializers, optional rate
   limiting.
4. Any future production deployment must complete M3 before exposure. The
   production configuration will refuse to start without authentication enabled
   (enforced in M2/M3).

## Consequences

- No false security claims: the assessment lists "no authentication" as the
  single largest production blocker.
- The interim deployment model is explicit and constrained.
- The SPA user object must be labelled as presentation-only, never as a
  permission boundary.
- M3 will introduce server sessions + CSRF + RBAC together, not incrementally.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Add HTTP Basic auth now | No roles, no session UX, credentials in every request |
| Add JWT without refresh/revocation | Stateless token handling without the surrounding lifecycle is error-prone |
| Leave the gap undocumented | Would imply production readiness that does not exist |
