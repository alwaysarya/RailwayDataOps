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
default secret or disabled rate limiting; the security scan is clean. M3 Phase 1
now adds Supabase Auth, backend JWKS verification and a server-side allow-list;
per-dataset ownership is implemented in Phase 2.4.

### M3 — Authentication & Authorization (Category 05)

Phase 1 (done): Supabase Auth, backend JWKS verification, a server-side user
allow-list (`admin` / `user`), protected SPA and Jinja surfaces, exact-origin
CORS and documented configuration.

Remaining: durable actor audit records and MFA/enterprise SSO if required.
Per-dataset ownership and tenant isolation are implemented in Phase 2.4 (see
[ADR-0008](../adr/0008-postgresql-metadata-store.md)); public multi-user exposure
still waits for an independent review of that policy.

Gate: authentication, 401/403 and role-mapping tests pass; Phase 1 does.
Per-dataset access tests are required before multi-team use.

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

### M7 — PostgreSQL metadata and recovery (Categories 04/18)

Status: **Phase 2.2-P and Phase 2.2-I implemented** (2026-12-09; ADR-0010).
SQLite stays the default local-development and test backend; PostgreSQL/Supabase
is the planned production metadata store
([ADR-0008](../adr/0008-postgresql-metadata-store.md)). Phase 2.2 was split into
**2.2-P** (persistence contract and schema planning) and **2.2-I** (PostgreSQL
adapter implementation) by [ADR-0009](../adr/0009-phase-2-2-split.md). The
PostgreSQL integration suite passes locally against a disposable PostgreSQL
16.15 server and is wired into CI (`postgres:16`, exact patch version not
pinned); the remaining gate is a green CI (or operator) run in the target
environment. The application remains single-instance until M4 job
leases and startup-recovery scoping land and file storage is shared; Phase 2.4
adds per-dataset ownership (implemented).

#### Phase 2.0 — Decision and safety net

Deliverables: ADR-0008, amended ADR-0002, roadmap and checklist updates, the
SQLite backup/integrity procedure, the migration runbook (dry-run, verification,
cutover, rollback), the single-instance restriction and the ownership isolation
requirement.

Gate: decision recorded; backup and rollback steps reviewed; no application
source, configuration or dependency changes.

#### Phase 2.1 — Adapter seam (SQLite behaviour unchanged)

Deliverables: a `backend/core/db/` seam with a SQLite adapter that reproduces
current behaviour exactly; `backend/core/database.py` keeps its public helper
API; dialect and row-normalisation tests.

Gate: full pytest suite green on SQLite; no API or schema change.

#### Phase 2.2-P — Persistence contract and schema planning

Status: **complete** (documentation and decisions; see
`docs/data/data_contracts.md`). This is the planning half of the Phase 2.2 work
previously recorded here; the split is decided in
[ADR-0009](../adr/0009-phase-2-2-split.md).

Deliverables: the future `DatabaseAdapter` contract; the schema and data-type
mapping requirements for identifiers, booleans, timestamps, JSON/JSONB,
nullability, constraints and indexes; decisions for backend selection,
`db_path`/`get_connection` semantics, `execute` return values, `initialise()`
versus migration verification, placeholder/`LIKE`/upsert translation, value
normalisation at the API boundary, migration tooling, pool sizing and secret
handling; and future PostgreSQL adapter acceptance criteria.

Phase 2.2-P is planning, not PostgreSQL implementation: it adds no driver, no
`DATABASE_URL`, no PostgreSQL DDL execution, no migration tooling, no connection
pool, no database CI service and no application source or schema change.

Gate: contract and schema/data-type decisions recorded; roadmap, checklist and
ADRs consistent; SQLite suite green; no application source, configuration,
dependency or schema change.

#### Phase 2.2-I — PostgreSQL adapter implementation

Status: **implemented and verified locally against PostgreSQL 16.15**
(2026-12-09; ADR-0010). The PostgreSQL integration tests pass against a
disposable server and are wired into CI (`postgres:16`, exact patch version not
pinned); SQLite remains green.

Deliverables: `psycopg` with a bounded pool, configuration-driven backend
selection including `DATABASE_URL`, placeholder translation, PostgreSQL DDL,
versioned migrations, representation-preserving booleans/timestamps/JSON,
`ILIKE` search, configuration and startup validation, and a PostgreSQL CI job
against a disposable database.

Gate: full suite green on SQLite **and** PostgreSQL; an empty database migrates
cleanly; no production cutover yet.

#### Phase 2.3 — Data migration and verification

M1 (implemented): `migrate_sqlite_to_postgres.py --dry-run` with a read-only
source snapshot and read-only target inspection, plus pre-flight checks for
orphan rows, duplicate active jobs, invalid JSON, invalid booleans and
non-numeric values.

M2 (implemented): transactional import (one PostgreSQL transaction with
in-transaction verification and full rollback on any error), safe idempotent
rerun (`already-current` no-op, otherwise refuse a drifted target unless
`--truncate-target`), explicit `--repair`, and read-only `--verify-only` with
ordered per-table SHA-256 checksums, row counts and numeric sums. PostgreSQL
integration tests run when `TEST_POSTGRES_URL` points at a disposable database.

Gate: a staging/disposable PostgreSQL import matches row counts and checksums;
the API smoke suite passes against the migrated data.

#### Phase 2.4 — Ownership and authorization (implemented)

Deliverables: nullable, indexed `datasets.owner_id`; request-scoped identity
(`backend/core/tenancy.py`); ownership enforcement in the service layer for
every dataset-scoped path; explicit audited admin override; strict legacy
`NULL` semantics (invisible to ordinary users); SQLite and PostgreSQL
regression tests.

Gate: `tests/security/test_tenant_isolation.py` passes, including the
PostgreSQL variant in `tests/database/test_postgres_integration.py`.
Cross-user reads and writes return `404`; legacy rows are reachable only by
administrators or a controlled ownership migration, and every such access is
audited.

#### Phase 2.5 — Cutover

Deliverables: maintenance window, final verified SQLite backup, migration and
verification, `DATABASE_URL` switch, smoke tests, monitoring of `/health`,
`/ready`, error rate and pool usage.

Gate: production smoke tests pass; backup/restore is verified; rollback is
rehearsed and the RPO is documented.

#### Phase 2.6 — Cleanup and documentation

Deliverables: deployment and backup documentation, incident-response update,
retention schedules, and a decision on the empty `database/models`,
`database/repositories` and `database/seeds` placeholders.

Gate: documentation matches the deployed system; two consecutive production
backups verify successfully; SQLite remains documented for local development.

M7 is complete only when the full suite runs on both backends, a restore drill
passes into an empty environment, and production has completed at least one
verified backup cycle.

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
