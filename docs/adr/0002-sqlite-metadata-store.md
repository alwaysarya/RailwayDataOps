# ADR-0002: SQLite for single-node metadata

- Status: Accepted
- Date: 2026-12-05
- Deciders: Engineering lead, backend maintainers

## Context

The platform stores metadata about datasets, jobs, reports, profiles, quality
rules, rule evaluations, anomaly runs and lineage events. Writes are low volume
compared with file processing, and the payloads are small JSON/summary rows.
The deployment is a single Windows host with a single Waitress process. There is
no database server to operate, and the project must remain easy to run for a
student/portfolio deployment.

## Decision

Use **SQLite in WAL mode** as the metadata store, accessed through
`backend/core/database.py` with parameterised SQL, foreign keys and explicit
transactions. The database file lives in the configured `database/` directory
and is included in backups.

## Consequences

- Zero external database dependency; a copy of the file is a backup.
- WAL allows readers during a write and gives durable commits.
- A single writer serialises writes; multiple web workers would contend and
  in-process job state would diverge. Horizontal scaling requires migrating to
  PostgreSQL (tracked in milestone M7).
- Schema changes currently use `CREATE TABLE IF NOT EXISTS` plus idempotent
  `ALTER TABLE` guards. This is not a migration framework and is scheduled to
  be replaced in M7.
- No encryption at rest; the host filesystem must be protected.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| PostgreSQL | Adds an operated service with no current concurrency need |
| DuckDB | Good analytics engine but not the metadata/transaction store |
| JSON files | No transactions, no concurrent safety, no indexes |
