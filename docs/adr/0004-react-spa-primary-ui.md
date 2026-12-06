# ADR-0004: React SPA as the primary UI, Jinja as legacy

- Status: Accepted
- Date: 2026-12-05
- Deciders: Frontend and backend maintainers

## Context

The repository contains two user interfaces: a React 19 + Vite single-page app
in `frontend/` and server-rendered Jinja templates in `templates/` served by
Flask. Both call the same `/api/v1` API. Maintaining two full UIs doubles the
cost of every feature and creates drift, but the Jinja screens are referenced by
existing routes and tests and cannot be deleted without a migration.

## Decision

The **React SPA is the primary product UI**. New features are implemented there.
The Jinja screens remain a **legacy fallback** that continues to work; they are
documented, tested at the route level, and retired only through a planned
migration (milestone M8/M9). There is one API contract for both.

## Consequences

- Feature work has a single target, reducing drift over time.
- Both surfaces must keep working until the legacy screens are formally
  retired; route-level tests protect the Jinja entry points.
- Shared behaviour (validation, errors, formatting) lives in the API and
  services, not in either UI.
- The SPA has no router yet; navigation is hash-based in `AppContext`. Adding a
  URL router and route guards is part of M3/M8.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Delete Jinja immediately | Would break existing routes/tests and remove a working fallback |
| Make Jinja primary | Contradicts the richer SPA already built and its React ecosystem |
| Maintain both equally | Doubles cost with no product benefit |
