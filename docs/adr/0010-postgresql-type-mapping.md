# ADR-0010: PostgreSQL type mapping and parity choices for Phase 2.2-I

- Status: Accepted
- Date: 2026-12-09
- Deciders: Engineering lead, backend maintainers, security owner
- Related: [ADR-0008](0008-postgresql-metadata-store.md), [ADR-0009](0009-phase-2-2-split.md), [Persistence contract](../data/data_contracts.md), [PostgreSQL migration](../operations/postgresql_migration.md)

## Context

ADR-0009 split Phase 2.2 into a contract phase (2.2-P) and an implementation
phase (2.2-I). Phase 2.2-P left the PostgreSQL column mappings **OPEN**, and the
migration runbook's imperative conversion language ("convert `0`/`1` to
booleans, JSON text to JSONB, ISO text to `timestamptz`") conflicted with the
contract's requirement to preserve the exact API representations that services
and tests already depend on.

Phase 2.2-I must choose mappings that:

- keep the seven-table schema, IDs, constraints and API response shapes;
- do not require rewriting service SQL or front-end handling;
- preserve case-insensitive dataset search and the existing upsert;
- are testable on both SQLite and PostgreSQL.

Changing the stored type is not the same as changing the API. This ADR records
the mapping actually implemented by the PostgreSQL adapter and migration.

## Decision

The PostgreSQL schema is a representation-preserving translation of the SQLite
schema. Stored types are chosen for parity first, not for PostgreSQL
expressiveness.

| SQLite / service representation | PostgreSQL column type | Rationale |
| --- | --- | --- |
| `TEXT` 32-hex identifiers | `TEXT` | Exact round-trip; no UUID conversion, index or ordering change. |
| `TEXT` ISO-8601 timestamps | `TEXT` | API strings and lexicographic ordering are unchanged; recovery writes `to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')`, matching `datetime('now')`. |
| JSON serialised to `TEXT` | `TEXT` | Key order, whitespace and top-level array/object shape are preserved; `json.loads` behaviour and exact-string tests are unchanged. |
| `INTEGER` booleans (`0`/`1`) | `SMALLINT` with `0`/`1` values | `enabled = 1`, literal `1`/`0` and `bool(row['enabled'])` keep working without SQL rewrites. |
| `REAL` numerics | `DOUBLE PRECISION` | Preserves the `source_mtime` `1e-6` cache check and score precision. `REAL`/`float4` remains rejected for mtime columns. |
| Six explicit indexes | The same six indexes | No index divergence in Phase 2.2-I. |
| `reports.dataset_id`/`job_id` without an FK | No declared foreign key | Preserves the existing orphan tolerance and the explicit service-layer cleanup. |

The four existing foreign keys (`jobs`, `dataset_profiles`, `rule_evaluations`,
`anomaly_runs` → `datasets`) are declared exactly as in SQLite. `reports` keeps
no foreign key, and the adapter refuses to start if one is added.

### JSONB, `timestamptz` and `BOOLEAN`

The runbook's conversion steps are **not** part of Phase 2.2-I. They would
change API types (JSONB reorders keys and normalises whitespace; `timestamptz`
returns `datetime` objects; `BOOLEAN` invalidates `enabled = 1`) and therefore
belong to a later, separately approved normalisation phase. Any such change must
update the data contract, service serialisation, front-end handling and tests
together; it cannot be introduced as a silent storage optimisation.

### Placeholder, `LIKE` and upsert translation

- The adapter translates source `?` placeholders to `%s` outside string
  literals, comments and dollar-quoted blocks. Values are always bound.
- `LIKE` becomes `ILIKE` outside literals/comments, preserving the existing
  case-insensitive dataset search.
- `ON CONFLICT(dataset_id, source) DO UPDATE SET ... excluded.*` works natively;
  no service change is required.

### Migration and verification

- Migrations are versioned SQL files under
  `backend/core/db/migrations/postgres/` with a `schema_migrations` tracking
  table and a session advisory lock.
- The application never creates tables at startup. It verifies that the applied
  versions exactly match the files on disk and fails closed when the schema is
  missing, behind, ahead or inconsistent.
- `DATABASE_AUTO_MIGRATE` exists only as a non-production convenience and is
  rejected by production/staging configuration validation.
- Applying migrations uses a dedicated `DATABASE_MIGRATION_URL` role; the
  runtime role does not need DDL rights.

## Consequences

- Existing services, API payloads and SQLite tests keep their behaviour.
- PostgreSQL gives up JSONB indexing/operators and timestamp arithmetic until a
  later phase explicitly accepts the representation change.
- Booleans are not database-enforced; a `CHECK (enabled IN (0, 1))` constraint
  can be added in a future migration without changing service code.
- The runbook must describe this mapping instead of the earlier conversion
  steps; `docs/data/data_contracts.md` records the resolution.
- Phase 2.3 (SQLite → PostgreSQL data import) and Phase 2.4 (dataset ownership)
  remain out of scope.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Use `UUID`, `BOOLEAN`, `TIMESTAMPTZ` and `JSONB` now | Changes API types, ordering and exact-string behaviour; requires service and front-end churn that Phase 2.2-I is not authorised to make. |
| Use `UUID` for storage and normalise at the API | Still changes index/ordering behaviour and requires a lossless 32-hex ↔ UUID mapping that no requirement asks for. |
| Use `BOOLEAN` and rewrite `enabled = 1` | Touches rule queries and boolean reads across services and tests for no functional gain in this phase. |
| Add a `reports` foreign key | Changes delete/orphan behaviour and contradicts the SQLite contract, which the phase must preserve. |
| Add `reports.dataset_id` indexes now | Index parity is required first; performance work needs its own measurement and decision. |
