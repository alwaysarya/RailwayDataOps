# ADR-0006: OpenAPI document is the API contract

- Status: Accepted
- Date: 2026-12-05
- Deciders: Engineering lead, API maintainers

## Context

The REST surface has grown to more than forty operations across datasets,
uploads, rules, anomalies, lineage, cleaning, jobs, analytics, reports and system
status. Before this decision the only contract was the route code plus a
partially empty `docs/api/api_reference.md`. Clients (the React SPA and the
legacy Jinja pages) and tests had no machine-readable description to check
against, so a route could be added or renamed without any documentation change.

## Decision

`docs/api/openapi.yaml` (OpenAPI 3.1) is the **single machine-readable API
contract**. It must cover every registered `/api/v1` operation and every health
endpoint. A test (`tests/architecture/test_api_contract.py`) fails when:

- a registered API route is missing from the document;
- a documented path has no matching route;
- a `$ref` cannot be resolved.

`docs/api/api_reference.md` is generated from the same model and provides the
human narrative (envelope, errors, examples, lifecycle notes).

## Consequences

- Adding a route without documenting it breaks CI, by design.
- The SPA can later generate typed clients from the document.
- The document must be updated in the same change as the route, not afterwards.
- It now declares a global `bearerAuth` scheme, public health endpoints and
  `401`/`403` responses; new protected operations inherit the requirement.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Code-generated spec from decorators | Adds a dependency and still needs hand-written schemas |
| Markdown-only reference | Not machine-checkable; drifts silently |
| GraphQL schema | The system is REST; a schema rewrite is out of scope |
