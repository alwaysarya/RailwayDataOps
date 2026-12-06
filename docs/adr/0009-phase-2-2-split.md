# ADR-0009: Split Phase 2.2 into persistence contract planning and PostgreSQL implementation

- Status: Accepted; supersedes the Phase 2.2 delivery scope in [ADR-0008](0008-postgresql-metadata-store.md) (phase sequencing and gates only)
- Date: 2026-12-07
- Deciders: Engineering lead, backend maintainers, security owner
- Amends: [ADR-0008](0008-postgresql-metadata-store.md) (Phase 2.2 only)
- Related: [Roadmap — M7](../engineering/roadmap.md), [Master checklist](../engineering/master-checklist.md), [PostgreSQL migration](../operations/postgresql_migration.md)

## Context

ADR-0008 accepted PostgreSQL/Supabase as the planned production metadata store
and defined migration phases 2.0–2.6. Its Phase 2.2 combined two different kinds
of work in one milestone: architectural decisions about the persistence
contract, and the introduction of a PostgreSQL runtime (driver, `DATABASE_URL`,
schema DDL, versioned migrations, connection pooling and a PostgreSQL CI job).

Combining them makes the phase unsafe to start incrementally. The contractual
questions — how `db_path` behaves outside SQLite, what `get_connection` means
with a pool, how `execute` reports affected rows, whether `initialise()` creates
schema or verifies migrations, and how `LIKE`, booleans, timestamps and JSONB
are normalised — must be answered before a driver is added. If they are answered
while the driver is being written, the implementation and the contract are
decided together and SQLite-incompatible assumptions leak into the default
backend.

The Phase 2.1 adapter seam (commit `40184eb`) provides a stable boundary for
that decision work: the public helper API is unchanged, all `sqlite3` usage is
confined to `backend/core/db/sqlite_adapter.py`, and the adapter, dialect, row
and schema modules already describe the SQLite contract.

The Phase 2.2 readiness review also identified unresolved compatibility
questions and documentation drift: no data dictionary or schema contract, no
decided migration tool, no decision on placeholder/`LIKE`/upsert translation,
and stale "Phase 2.0 started" status in the roadmap and checklist. Those are
decision work, not implementation work.

## Decision

Split the previously documented Phase 2.2 into two separately gated milestones.
Phases 2.3–2.6 keep their ADR-0008 scope and gates.

### Phase 2.2-P — Persistence Contract & Schema Planning

Documentation and architecture decisions only. Deliverables:

- The future `DatabaseAdapter` contract, covering `connect`, `initialise`,
  `query_all`, `query_one`, `execute`, `insert_row`, `update_row` and the
  `dialect` descriptor.
- The schema and data-type mapping requirements for the seven tables,
  including identifiers, booleans, timestamps, JSON/JSONB, nullability,
  constraints and indexes.
- Decisions for the compatibility questions raised by ADR-0008 and the Phase
  2.2 readiness review: backend selection, `db_path`/`get_connection`
  semantics, `execute` return values, `initialise()` versus migration
  verification, placeholder/`LIKE`/upsert translation, value normalisation at
  the API boundary, migration tooling, pool sizing and secret handling.
- Future PostgreSQL adapter acceptance criteria.
- Scope reconciliation across the roadmap, checklist and ADRs.

**Phase 2.2-P is planning, not PostgreSQL implementation.** It introduces no
driver, no `DATABASE_URL`, no PostgreSQL DDL execution, no migration tooling, no
connection pool, no database CI service and no application source or schema
change.

Gate: the adapter contract and schema/data-type decisions are recorded; the
roadmap, checklist and ADRs agree; the SQLite suite remains green; no
application source, configuration, dependency or schema change.

### Phase 2.2-I — PostgreSQL Adapter Implementation

The runtime implementation previously assigned to Phase 2.2:

- `psycopg` (or an explicitly approved equivalent) with a bounded pool.
- Configuration-driven backend selection, including `DATABASE_URL`, that fails
  closed when a configured database is unusable.
- PostgreSQL DDL and versioned migrations.
- Placeholder translation, `ILIKE` search, boolean/timestamp/JSONB handling.
- Configuration and startup validation.
- A PostgreSQL CI job against a disposable database.

**Phase 2.2-I cannot start until it is separately authorized.** The
authorization must explicitly lift the current restrictions on PostgreSQL
drivers, `DATABASE_URL`, migrations, connection pooling and database CI
services.

Gate (unchanged from ADR-0008): full suite green on SQLite **and** PostgreSQL;
an empty database migrates cleanly; no production cutover yet.

## Consequences

- Contract and schema work can proceed without adding a runtime dependency or
  changing application behaviour.
- The PostgreSQL implementation inherits explicit decisions instead of
  discovering them while writing the adapter.
- The roadmap and checklist must distinguish planning deliverables from
  implementation deliverables; "Phase 2.2" alone is no longer precise.
- The implementation gate remains the ADR-0008 gate, so the later authorization
  cannot weaken the existing acceptance criteria.
- ADR-0008's store selection, configuration model, security rules, ownership
  gate and cutover rules remain in force. This record changes phase sequencing
  and the Phase 2.2 gate boundary only.
- The migration runbook keeps describing the planned implementation; it remains
  accurate because nothing in it is implemented yet.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Keep Phase 2.2 as one milestone | Mixes contract decisions with runtime implementation; the contract would be inferred from the driver rather than decided first |
| Start the PostgreSQL adapter now and document the contract afterwards | Violates the current boundary and makes SQLite regression detection harder |
| Renumber Phase 2.2 and shift all later phases | Larger documentation churn for no architectural benefit; 2.3–2.6 scope is unchanged |
| Supersede ADR-0008 entirely | Its store selection, security model, ownership gate and cutover rules remain valid and should not be re-litigated |
| Treat Phase 2.2-P as a separate top-level milestone | It is a prerequisite inside M7, not a new capability area |
