# ADR-0008: PostgreSQL/Supabase as the production metadata store

- Status: Accepted
- Date: 2026-12-07
- Deciders: Engineering lead, backend maintainers, security owner
- Amends: [ADR-0002](0002-sqlite-metadata-store.md)
- Related: [ADR-0007](0007-supabase-auth.md)

> **Status note (2026-12-07).** Phase 2.2 below is split into **Phase 2.2-P**
> (persistence contract and schema planning) and **Phase 2.2-I** (PostgreSQL
> adapter implementation) by [ADR-0009](0009-phase-2-2-split.md). The store
> selection, configuration, security, ownership and cutover decisions in this
> record are unchanged; Phase 2.2-I requires separate authorization. The
> original text is retained for traceability.

## Context

ADR-0002 chose SQLite in WAL mode for a single Windows host running one Waitress
process. That decision was correct for the original deployment and remains
correct for local development. It does not survive the next step:

- SQLite has a single writer. Multiple web processes would contend and the
  in-process job state would diverge.
- Metadata is the shared state that ties multiple application instances to one
  logical system.
- The Phase 2 audit (2026-12-07) confirmed the persistence layer is already
  centralised behind `backend/core/database.py` (`query_one`, `query_all`,
  `execute`, `insert_json_row`, `update_json_row`, `json_load`). Services use
  parameterised SQL and never import `sqlite3` directly, so the boundary can be
  widened without rewriting domain code.
- The project already depends on Supabase for authentication (ADR-0007).
  Reusing the same provider for managed PostgreSQL keeps the operational
  footprint small.
- A production deployment needs migrations, connection pooling, tested backup
  and restore, and an ownership model. SQLite's `CREATE TABLE IF NOT EXISTS`
  plus ad-hoc `ALTER TABLE` is not a migration strategy.

The Phase 2 audit (2026-12-07) confirmed the schema is small (seven tables),
all identifiers are 32-character hex strings, timestamps are ISO-8601 text,
JSON is stored as text, and booleans are `0`/`1` integers. The data volume is
low enough for a controlled migration. Uploaded CSV and generated report files
stay on the local filesystem in this phase; only metadata moves.

## Decision

1. **SQLite remains the default local-development and test backend.** The
   SQLite schema, WAL mode, helper API and current behaviour are unchanged.
2. **PostgreSQL is the planned production metadata backend**, hosted on
   Supabase unless a deployment explicitly chooses another managed PostgreSQL.
3. **Selection is configuration-driven.** `DATABASE_URL` selects PostgreSQL
   when it is present and well formed; an unset `DATABASE_URL` keeps the
   existing `DATABASE_PATH` SQLite backend. There is no silent fallback from a
   configured PostgreSQL URL to SQLite — a broken production configuration
   must fail closed.
4. **The public helper API is the compatibility seam.** Services keep calling
   `backend.core.database`; the implementation gains SQLite and PostgreSQL
   adapters plus placeholder/dialect handling. API response shapes and the
   OpenAPI contract do not change.
5. **Production schema changes use versioned migrations**, not application
   startup DDL. `init_db()` may keep creating the SQLite schema locally, but in
   PostgreSQL mode startup verifies the migration version and fails if the
   schema is missing or behind.
6. **Connection pooling is mandatory in PostgreSQL mode.** Use a bounded
   `psycopg` pool with connection, statement and idle-in-transaction timeouts.
   SQLite keeps its per-operation connections and process-local write lock.
7. **Credentials stay on the backend.** `DATABASE_URL` is a backend secret. A
   dedicated least-privilege application role performs runtime DML; a separate
   owner/migration role applies DDL. The Supabase `service_role` key is never
   used by RailGuard and must never appear in frontend code, build arguments or
   this repository. No `VITE_*` database variable may exist; the browser only
   receives `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` for Auth.
8. **The application stays single-instance until job recovery and file storage
   are safe for multiple instances.** PostgreSQL removes the metadata writer
   bottleneck, but jobs are still process-local threads, startup recovery still
   marks every `queued`/`running` job as failed, and uploaded/report files are
   still per-host. Moving the database does not make the web tier horizontally
   scalable on its own.
9. **Per-dataset ownership is required before public multi-user access.**
   The current allow-list grants every approved account visibility of every
   dataset. Production multi-user exposure requires an `owner_id` on datasets,
   request-scoped identity for services, and ownership checks on every
   dataset-scoped read and write. Legacy rows may remain `NULL` ("shared")
   during the transition and are reassigned by an administrator.
10. **Cutover is gated by backup, dry-run, verification and a rehearsed
    rollback.** SQLite remains the source of truth until row counts, checksums
    and API smoke tests pass against the migrated PostgreSQL database.

## Consequences

- Local development, the existing test suite and offline demos keep working
  with no external service.
- Production gains managed backups, point-in-time recovery options, connection
  pooling and a path to more than one web replica once the application-level
  restrictions are removed.
- A new external dependency and secret are introduced. Deployment must
  provision the database role, network path, TLS settings and pooler mode.
- The test matrix grows: SQLite for every pull request, PostgreSQL in a
  dedicated CI job against a disposable database.
- Supabase's transaction pooler does not support all session features; the
  long-running app and migrations must use a direct or session-mode connection,
  and prepared statements must be disabled if transaction pooling is used.
- Metadata is no longer recoverable from a single copied file. `pg_dump` /
  managed backups, restore drills and documented RTO/RPO become mandatory.
- Two SQL dialects must stay in step. Placeholder translation, boolean and
  timestamp normalisation, case-insensitive search and JSONB handling need
  explicit tests.
- Files remain local. Backups and multi-instance plans must cover the
  filesystem separately until object storage is adopted.
- The database ownership model, not just the driver, becomes part of the
  release gate.

## Migration phases and gates

The Phase 2 plan in [roadmap.md](../engineering/roadmap.md) expands these into
deliverables, but the gates are fixed here:

| Phase | Scope | Gate |
| --- | --- | --- |
| 2.0 | ADRs, roadmap, backup and migration runbooks | Decision recorded; backup and rollback reviewed |
| 2.1 | Adapter seam with SQLite behaviour unchanged | Full suite green on SQLite; no API change |
| 2.2 | PostgreSQL adapter, schema and pooling | Full suite green on SQLite and PostgreSQL; empty database migrates cleanly |
| 2.3 | Data migration and verification tooling | Staging import matches counts/checksums; API smoke suite passes |
| 2.4 | Dataset ownership and service-layer authorization | Cross-user access tests pass; legacy data remains reachable |
| 2.5 | Production cutover | Verified backup; migration verified; smoke tests pass; rollback rehearsed |
| 2.6 | Cleanup and documentation | Docs and backup schedules match the deployed system |

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Stay on SQLite for production | Single writer, no multi-process safety, no managed PITR, weak operational story for a public deployment |
| MySQL/MariaDB or SQL Server | No existing dependency or operational familiarity; Supabase already provides PostgreSQL |
| Managed PostgreSQL without Supabase | Viable, but adds a second provider and credential set when Auth already lives in Supabase |
| Add an ORM and rewrite services now | Large behavioural risk; the existing parameterised helper API is a smaller, testable seam |
| Query Supabase tables directly from the frontend | Would expose data access to the browser, encourage `service_role` misuse and bypass backend authorization |
| Dual-write SQLite and PostgreSQL during the transition | Doubles failure modes and conflict handling; a short maintenance window with a verified import is safer at this scale |
| Move files to object storage in the same phase | Valuable, but independent of the metadata migration and increases cutover risk; kept as a later step |
| Add ownership and PostgreSQL in one release | Two high-risk changes at once; ownership is a separate gate (Phase 2.4) with its own tests |
