# Milestone 1 — Architecture & System Design (Category 01)

- Date: 2026-12-05
- Scope: Category 01 subcategories 1.1–1.5
- Status: **Complete** — verification gate passed

> **Historical note:** this report records the system as it was at M1. Statements
> about anonymous API access or deferred authentication describe that baseline;
> M3 Phase 1 has since added Supabase Auth, backend JWKS verification and a
> server-side allow-list. See [ADR-0007](../adr/0007-supabase-auth.md).

## 1. Objective

Establish a trustworthy architectural baseline before changing behaviour:
document the system as it is, make the API a machine-checked contract, fix the
two real code defects the assessment exposed, and prove the layering with tests.

## 2. Features delivered

| Subcategory | Delivered |
| --- | --- |
| 1.1 Application architecture | HLD with C4 context/container diagrams, deployment topology, component responsibility table |
| 1.2 Design principles | Documented layering rules and enforced them with source-level tests |
| 1.3 Design patterns | Documented factory, adapter, strategy and repository gaps; repository layer scheduled for M7 |
| 1.4 System design | LLD, request lifecycle sequence, ER diagram, job state machine, data-flow sequences, capacity plan, Hadoop design |
| 1.5 Engineering documentation | 6 ADRs, OpenAPI 3.1 contract, human API reference, README-level index of architecture docs |
| Health correctness | `/health`, `/ready`, `/live` now probe real dependencies; `/ready` was returning unconditional success before |
| Version correctness | `backend/core/version.py` imported `os` without importing it; fixed with a single `version_info()` source of truth |
| Layering correctness | Moved `core/extensions.py` (a Flask adapter) to `app/extensions.py`, removing the only Flask import from `backend.core` |

## 3. Technologies

- Documentation: Markdown, Mermaid (C4, sequence, ER, state, flowchart).
- Contract: OpenAPI 3.1 (`docs/api/openapi.yaml`), parsed with PyYAML.
- Tests: pytest, `ast`-based import inspection, Flask `url_map` introspection.
- Runtime: Flask 3 / Waitress, SQLite WAL, Python 3.12.

No new runtime dependency was added. `PyYAML` was already a project dependency.

## 4. Files created

```
docs/engineering/master-checklist.md     25-category matrix with R/C/O/N classification
docs/engineering/roadmap.md              M1–M10 dependency-ordered roadmap and gates
docs/architecture/system_architecture.md HLD, context/container diagrams, trust boundaries
docs/architecture/backend_architecture.md LLD, layering rules, ERD, job state machine
docs/architecture/frontend_architecture.md SPA composition, state ownership, gap plan
docs/architecture/data_flow.md           upload/job/analysis/report/delete sequences
docs/architecture/capacity_and_scalability.md envelope, bottlenecks, scaling path
docs/architecture/mapreduce_architecture.md Hadoop streaming design and availability contract
docs/api/openapi.yaml                     OpenAPI 3.1 contract for every route
docs/api/api_reference.md                 human API reference and lifecycle notes
docs/adr/README.md                        ADR index and format
docs/adr/0001-modular-monolith.md
docs/adr/0002-sqlite-metadata-store.md
docs/adr/0003-hadoop-wsl-adapter.md
docs/adr/0004-react-spa-primary-ui.md
docs/adr/0005-defer-authentication.md
docs/adr/0006-openapi-contract.md
docs/reports/M1-architecture.md           this report
backend/services/health_service.py        real health/readiness/liveness probes
backend/app/extensions.py                 CORS + rate limiting moved out of core
tests/architecture/test_layering.py       source-level layering conformance
tests/architecture/test_api_contract.py   OpenAPI ↔ route contract
tests/api/test_health.py                  health/readiness/liveness behaviour
```

## 5. Files modified

| File | Change |
| --- | --- |
| `backend/core/version.py` | Added missing `import os`; added `version_info()` used by health and system status |
| `backend/api/v1/routes/health.py` | Delegates to `health_service`; added `/ready` and `/live`; honest 503 responses |
| `backend/services/system_service.py` | Reports shared version and build metadata |
| `backend/app/factory.py` | Imports CORS/rate limiting from `backend.app.extensions` |
| `backend/core/extensions.py` | **Removed** (moved to `backend/app/extensions.py`) |
| `README.md` | Architecture/stack corrected; documentation index and security note added |

## 6. Verification

### Automated tests

```
python -m pytest -q
163 passed, 1 skipped, 4 warnings in 42.47s
```

Baseline before M1 was `126 passed, 1 skipped`. The skipped test is the
environment-gated Hadoop cluster execution test (it skips honestly when the
cluster is not exercised). The 4 warnings are pre-existing deprecated
`datetime.utcnow()` calls in tests.

New tests: 29 (layering, API contract, health).

### Frontend build

```
npm run build
vite v8.4.1 — 46 modules transformed
dist/assets/index-*.js 464.58 kB (gzip 121.15 kB)
✓ built in 308ms
```

### Startup and live endpoints

| Check | Result |
| --- | --- |
| `http://127.0.0.1:5000/health` | 200, `status=healthy`, `database=ok` |
| `http://127.0.0.1:5000/ready` | 200, `status=ready`, database + storage ok |
| `http://127.0.0.1:5000/live` | 200, `status=alive` |
| `http://127.0.0.1:5000/api/v1/system/status` | 200 |
| `http://127.0.0.1:3000/` | 200 |
| `http://127.0.0.1:3000/api/v1/system/status` | 200 |

### Contract gate

- Every registered `/api/v1` operation is present in `openapi.yaml`
  (`test_every_api_route_is_documented`).
- No documented path lacks a route and documented methods equal registered
  methods (`test_every_documented_path_exists`,
  `test_documented_methods_match_registered_methods`).
- Every `$ref` resolves and every operation declares responses.
- `/health`, `/ready`, `/live` are documented.

### Layering gate

- `backend/services` and `backend/core` contain no Flask/HTTP imports.
- API routes never import `backend.core.database`.
- `backend/domain` stays framework-free.
- Services never spawn processes; `wsl.exe` appears only in
  `backend/integrations/hadoop`.
- Every route module is registered by the factory.

## 7. Security verification

- Health responses do not leak stack traces; failures return a generic detail
  string and a 503.
- The architecture tests prevent new HTTP coupling in services/core and new
  direct SQLite access in routes.
- No secret, credential or filesystem path was added to the API contract.
- The OpenAPI document explicitly states the API is anonymous and restricted to
  trusted hosts until M3 (ADR-0005); no production-readiness claim is made.
- `docs/api/openapi.yaml` documents the existing security controls (headers,
  CORS, upload limits, parameterised SQL, rate limiting) truthfully.

## 8. Remaining issues / limitations

| Item | Owner milestone |
| --- | --- |
| No authentication/authorization; API anonymous | M3 |
| `SECRET_KEY` still falls back to a default; no startup refusal | M2 |
| Request ID is generated in `before_request` but overwritten with the raw header/`unknown` in `after_request`; `timestamp` is not an ISO timestamp | M6 |
| CI has only `ci.yml`; build/lint/security/test workflow files are empty | M5 |
| Repository/domain layers still unwired; services use `backend.core.database` helpers | M7 |
| No migrations; schema evolves via idempotent DDL | M7 |
| Background jobs are in-process threads | M4 |
| Frontend `strict: false`, no ESLint/Prettier/tests | M8 |
| OpenAPI is hand-maintained; M3 will add `securitySchemes` | M3 |

## 9. Gate decision

All M1 gate conditions are met:

- full pytest suite green;
- OpenAPI covers 100% of registered API operations and all refs resolve;
- layering checks pass;
- `/health`, `/ready`, `/live` verified against a real database and storage.

**Next milestone: M2 — DevSecOps baseline (Category 11).**
