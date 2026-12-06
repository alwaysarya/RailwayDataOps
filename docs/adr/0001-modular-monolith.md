# ADR-0001: Modular monolith over microservices

- Status: Accepted
- Date: 2026-12-05
- Deciders: Engineering lead, backend maintainers

## Context

RailGuard has one team, one deployment target (a Windows host with an optional
WSL2 Hadoop cluster) and one release cadence. The domain is cohesive: upload,
profile, rule evaluation, anomaly detection, cleaning, analytics and reporting
all operate on the same dataset records. The metadata store is a single SQLite
file and processing jobs run inside the web process.

Splitting into services now would introduce network failure modes, distributed
transactions and independent deployment pipelines before there is any team or
load pressure that requires them.

## Decision

Keep a **modular monolith**: a single Flask/Waitress process with enforced
layers (routes → services → core/integrations). Module boundaries are expressed
as Python packages and verified by tests in `tests/architecture/`, not as
network services.

## Consequences

- One deployable artefact; simple local development and debugging.
- Refactoring a boundary is a code change, not an inter-service migration.
- Horizontal scaling is limited by in-process jobs and SQLite (see ADR-0002).
  When that limit is reached, extract the job executor first, not the whole app.
- Layer discipline must be enforced mechanically or the monolith will erode.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Microservices | Operational cost and distributed complexity for a single team, no independent scaling need |
| Serverless functions | Long-running pandas/Hadoop jobs and local filesystem state do not fit |
| Event-driven core | No durable broker requirement yet; polling satisfies the current UI |
