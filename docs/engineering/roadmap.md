# Transformation Roadmap

The matrix in [`master-checklist.md`](master-checklist.md) records *what* must be
done. This roadmap records *when* and *how it is proven*.

## Working agreement

- One main category per milestone; one subcategory at a time.
- Every milestone has an explicit verification gate. The next milestone starts
  only when the gate is green.
- Existing functionality is preserved; the dual frontend is documented, not
  deleted.
- No mock controls: a security feature is only "done" when it rejects the
  requests it is supposed to reject.
- Every milestone produces a completion report in
  [`docs/reports/`](../reports/).

## Milestones

### M1 — Architecture & System Design (Category 01)

Deliverables: HLD/LLD, component/sequence/data-flow/ER diagrams, ADRs, capacity
plan, complete OpenAPI contract, human API reference, architecture conformance
tests, real `/health` and `/ready` checks, shared version metadata.

Gate:
- full pytest suite green;
- OpenAPI covers 100% of registered `/api/v1` routes and component schemas
  resolve;
- layering checks pass (services never import Flask/HTTP; routes never import
  SQLite directly);
- `/health`, `/ready`, `/live` verified against a real database and storage.

### M2 — DevSecOps baseline (Category 11)

Status: **complete** (2026-12-06) — see `docs/reports/M2-devsecops.md`.

Deliverables: threat model, secure defaults, startup configuration validation,
SAST/SCA/secret/container scanning, Dependabot, CSP review, upload content
validation, spreadsheet-injection protection, security policy, secrets and
incident-response procedures.

Gate: a malicious request matrix is rejected; production refuses to start with a
default secret or disabled rate limiting; the security scan is clean. Authentication
remains deferred to M3 and is the residual blocker.

### M3 — Authentication & Authorization (Category 05)

Deliverables: users, password hashing, sessions, CSRF, roles (`admin`,
`analyst`, `viewer`), route guards, audit log, login UI.

Gate: authentication, session fixation, CSRF, and role-matrix tests pass.

### M4 — Backend reliability (Category 03)

Deliverables: graceful shutdown, job leases/idempotency keys, bounded request
timeouts, retry policy for Hadoop, structured errors, resource guards.

Gate: failure-injection tests (kill worker, duplicate submit, Hadoop outage).

### M5 — CI/CD (Category 08)

Deliverables: build, lint, type-check, test, security and container jobs;
artefacts; environments; smoke tests.

Gate: a deliberately failing branch is blocked by the pipeline.

### M6 — Observability (Category 13)

Deliverables: structured JSON logs with correlation IDs, Prometheus metrics,
audit log, dashboards/alerts, SLO definitions.

Gate: trace one request end-to-end and receive an alert on a forced failure.

### M7 — Data & recovery (Categories 04/18)

Deliverables: migration tool, backup verification, restore drill, retention
policy, RTO/RPO.

Gate: restore into an empty environment and pass a data-integrity check.

### M8 — Frontend quality (Categories 02/12)

Deliverables: ESLint/Prettier, strict TypeScript, URL router + guards, Vitest +
Testing Library, axe accessibility, bundle budget.

Gate: lint/type/test/a11y/build all green.

### M9 — Production operations (Categories 16/24)

Deliverables: TLS termination, hardened nginx, release tags, deployment and
rollback runbooks, smoke tests, post-release monitoring.

Gate: production-like deployment passes the smoke suite and a rollback drill.

### M10 — Maturity (Category 25)

Deliverables: DORA metrics, architecture/security review cadence, dependency
update policy, technical-debt register.

Gate: four weeks of recorded metrics and completed reviews.
