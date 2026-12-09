# Architecture Decision Records

An ADR records a decision that is expensive to reverse. Each entry states the
context, the decision, the consequences, and the alternatives that were
rejected. ADRs are immutable: a changed decision gets a new record that
supersedes the old one.

| ADR | Title | Status |
| --- | --- | --- |
| [0001](0001-modular-monolith.md) | Modular monolith over microservices | Accepted |
| [0002](0002-sqlite-metadata-store.md) | SQLite for single-node metadata | Amended by ADR-0008 (SQLite remains the local-development backend) |
| [0003](0003-hadoop-wsl-adapter.md) | Hadoop through a WSL adapter with honest fallback | Accepted |
| [0004](0004-react-spa-primary-ui.md) | React SPA as the primary UI, Jinja as legacy | Accepted |
| [0005](0005-defer-authentication.md) | Defer authentication but constrain network exposure | Superseded by ADR-0007 |
| [0006](0006-openapi-contract.md) | OpenAPI document is the API contract | Accepted |
| [0007](0007-supabase-auth.md) | Supabase Auth with backend JWKS verification | Accepted |
| [0008](0008-postgresql-metadata-store.md) | PostgreSQL/Supabase as the production metadata store | Accepted |
| [0009](0009-phase-2-2-split.md) | Split Phase 2.2 into contract planning and PostgreSQL implementation | Accepted — amends ADR-0008 phase sequencing |
| [0010](0010-postgresql-type-mapping.md) | PostgreSQL type mapping and parity choices for Phase 2.2-I | Accepted |

## Format

```
# ADR-NNNN: Title
- Status: Proposed | Accepted | Superseded by ADR-NNNN
- Date: YYYY-MM-DD
- Deciders: <roles>
## Context
## Decision
## Consequences
## Alternatives considered
```
