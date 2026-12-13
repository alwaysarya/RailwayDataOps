# Enterprise Readiness Assessment

> Repository snapshot analysed: 2026-12-05
> Scope: Railway Data Quality System (`RailGuard`) — Flask backend, React/Vite
> frontend, SQLite persistence, optional Hadoop 3.5 / WSL execution.
> Baseline before hardening: `126 passed, 1 skipped` (`python -m pytest -q`).
> Progress: M1 and M2 complete; M3 Phase 1 and Phase 2.4 (dataset ownership) complete; M7 Phase 2.1 (SQLite adapter seam) complete; Phase 2.2-P (persistence contract and schema planning) and Phase 2.2-I (PostgreSQL adapter implementation, ADR-0010) are implemented and verified locally against a disposable PostgreSQL 16.15 server. The PostgreSQL integration job is wired into CI (`postgres:16`, exact patch version not pinned); the remaining gate is a green CI (or operator) run in the target environment. Local release-candidate suite: 567 backend tests passed, 16 skipped; 81 browser checks passed (desktop/tablet/mobile, visual + accessibility).

This document is the master matrix for the 25 categories of the Enterprise
Engineering Master Checklist. Every leaf item is classified for **this** system,
not for software in general.

## Classification keys

| Key | Meaning |
| --- | --- |
| **R** | REQUIRED — the system cannot be called production-grade without it |
| **C** | RECOMMENDED — high value, can follow the required work |
| **O** | OPTIONAL — situational; adopt only when the operating model needs it |
| **N** | NOT APPLICABLE — deliberately out of scope for this system |

State: ✅ implemented · ◐ partial / needs hardening · ✗ missing

## Current system facts

| Area | Reality |
| --- | --- |
| Runtime | Flask 3.1 application factory, Waitress WSGI, Python 3.12 |
| UI | React 19 + Vite 8 SPA (primary) and legacy Flask/Jinja screens served by the backend |
| API | Versioned REST under `/api/v1`, JSON envelope `{success, data|error, status_code, timestamp}` |
| Data | CSV uploads, pandas analysis, quality rules, profiling, anomaly detection, cleaning, reports |
| Persistence | SQLite (WAL) is the default local-development and test store; PostgreSQL/Supabase is the planned production store ([ADR-0008](../adr/0008-postgresql-metadata-store.md)); files on local disk |
| Distributed | Optional Hadoop Streaming via WSL adapter; honest local fallback |
| Jobs | In-process daemon threads; durable job rows in SQLite |
| Security | Security headers, exact-origin CORS, opt-in rate limiting, upload allow-list **and content-signature validation**, spreadsheet-formula neutralisation, parameterised SQL with identifier allow-listing, fail-closed startup validation, SAST/SCA/secret scanning; **Supabase Auth with backend JWKS verification and a server-side user allow-list** |
| CI | `ci.yml` runs tests on Python 3.11/3.12; `security-scan.yml` runs SAST, SCA, secret and Trivy container scans; Dependabot proposes dependency updates |
| Docs | Architecture, API, data, operations and security documents plus ADRs live under `docs/` |

## Master matrix

### 01. Software Architecture & System Design

| Subcategory | Leaf items and classification |
| --- | --- |
| 1.1 Application Architecture | Monolithic **R** ✅ (modular monolith implemented); Modular Monolith **R** ✅; Microservices **N** (single-team, single deployment unit); Service-Oriented **N**; Event-Driven **O** ✗ (only needed when durable workers are introduced); Serverless **N**; Distributed **C** ◐ (Hadoop execution is distributed; web tier is not) |
| 1.2 Software Design Principles | SOLID **R** ◐ (service boundaries are sound; `database` module is used as a global repository); DRY **R** ◐ (CSV reading and schema detection are shared; validation logic is duplicated between `domain/rules` and `services`); KISS **R** ✅; YAGNI **R** ✅; Separation of Concerns **R** ◐ (HTTP/service split exists; persistence leaks into services); Dependency Injection **C** ◐ (manual wiring, no container — acceptable); Loose Coupling **R** ◐ (services import concrete database module); High Cohesion **R** ✅ |
| 1.3 Design Patterns | Singleton **O** ✗ (module-level caches only); Factory **R** ✅ (`create_app`, engine factory); Abstract Factory **O** ✗; Builder **O** ✗; Adapter **R** ✅ (WSL/Hadoop adapter); Observer **O** ✗ (polling is used); Strategy **R** ✅ (local vs Hadoop engine); Repository **R** ✗ (`database/models` and `database/repositories` are empty); Dependency Injection **C** ◐; MVC **C** ✅ (Flask templates); MVVM **N**; CQRS **N** |
| 1.4 System Design | HLD **R** ✅; LLD **R** ✅; Component diagrams **R** ✅; Sequence diagrams **R** ✅; Data-flow diagrams **R** ✅; ER diagrams **R** ✅; ADRs **R** ✅; Scalability planning **R** ✅; Capacity planning **R** ✅ |
| 1.5 Engineering Documentation | Architecture docs **R** ✅; Technical specifications **R** ◐; API specifications **R** ✅; Infrastructure docs **R** ◐ (Hadoop only); Technical decision records **R** ✅ |

### 02. Frontend Engineering

| Subcategory | Leaf items and classification |
| --- | --- |
| 2.1 Core Technologies | HTML5 **R** ✅; CSS3 **R** ✅; JavaScript **R** ✅; TypeScript **R** ✅; React **R** ✅; Next.js **N**; Vue **N**; Angular **N** |
| 2.2 UI Frameworks & Styling | Tailwind **O** (custom CSS design system is in place); Bootstrap **N**; Material UI **N**; Shadcn **N**; Radix **O**; Ant Design **N**; CSS Modules **O** (global design tokens used instead) |
| 2.3 Component Architecture | Reusable components **R** ✅; Composition **R** ✅; Atomic Design **C** ◐; Layout components **R** ✅; Design tokens **R** ✅; Component libraries **O**; Shared components **R** ✅; Component documentation **C** ✗ (no Storybook) |
| 2.4 State Management | React Context **R** ✅; Redux Toolkit **N**; Zustand **N**; Jotai **N**; TanStack Query **C** ✗ (manual fetch + polling) |
| 2.5 Routing & Navigation | React Router **C** ✗ (custom page state); Next.js routing **N**; Protected routes **R** ✗ (no auth yet); Nested routes **C** ✗; Route guards **R** ✗; Navigation management **R** ◐ (in-memory only, no deep links/back button) |
| 2.6 Forms & Validation | React Hook Form **O**; Formik **N**; Zod **C** ✗; Yup **N**; Client-side validation **R** ◐; Server-side validation **R** ◐ (manual, inconsistent); Dynamic forms **C** ◐; Error handling **R** ◐ |
| 2.7 UI/UX Engineering | Responsive design **R** ✅; Dark mode **C** ✅; Light mode **C** ✅; Design systems **C** ✅; WCAG accessibility **R** ✅ (structural audit in Playwright: landmarks, one h1, heading order, named controls, alt text on all 19 routes × 3 viewports; axe-core remains optional); Keyboard navigation **R** ✅ (skip link, focus order, dialog focus trap tested); Screen reader support **R** ◐; Loading states **R** ✅; Skeleton screens **C** ◐; Empty states **R** ✅; Error states **R** ✅; Toasts **R** ✅; Modal systems **R** ✅; Micro interactions **O** ✅ |
| 2.8 Animation & Graphics | Framer Motion **O**; GSAP **N**; Three.js **N**; React Three Fiber **N**; Lottie **N**; CSS animations **O** ✅; SVG animations **O** ◐ |
| 2.9 Frontend Performance | Lazy loading **C** ✗; Code splitting **C** ✗; Tree shaking **R** ✅ (Vite); Bundle optimisation **C** ◐; Image optimisation **O**; Caching **C** ◐ (API no-store by design); Virtualisation **C** ✗; Web Vitals **C** ✗; Lighthouse optimisation **C** ✗ |
| 2.10 Frontend Quality | ESLint **R** ✗ (dependency approval pending); Prettier **R** ✗ (dependency approval pending); TypeScript strict mode **R** ◐ (verify/enable); React Testing Library **R** ✗; Storybook **O**; axe-core **C** ✗ (dependency-free structural audit implemented in `frontend/tests/browser/accessibility.spec.ts`) |

### 03. Backend Engineering

| Subcategory | Leaf items and classification |
| --- | --- |
| 3.1 Languages | JavaScript **N** (browser only); TypeScript **N** (backend); Python **R** ✅; Java **N** (Hadoop runtime only); Go **N**; Rust **N**; C# **N** |
| 3.2 Frameworks | Node/Express/Nest/Fastify **N**; Django/FastAPI **N**; Flask **R** ✅; Spring **N**; ASP.NET **N**; Gin **N** |
| 3.3 Backend Architecture | Controller layer **R** ✅; Service layer **R** ✅; Repository layer **R** ✗; Middleware layer **R** ◐; Configuration layer **R** ✅; Domain layer **C** ◐ (entities/rules exist but are not wired); DI **C** ◐; Modular architecture **R** ✅; Background workers **R** ◐ (in-process threads) |
| 3.4 API Development | REST **R** ✅; GraphQL/gRPC **N**; WebSockets **N**; SSE **O** ✗; Versioning **R** ✅ (`/v1`); Pagination **R** ✅ (bounded limit/offset on datasets, jobs and reports); Filtering **R** ◐; Rate limiting **R** ✅ (implemented; required in production); API documentation **R** ✅; Request validation **R** ◐; Response standardisation **R** ✅; OpenAPI **R** ✅ |
| 3.5 Backend Functionality | File uploads **R** ✅; Email **N**; Notifications **N**; Background jobs **R** ◐; Scheduled tasks **C** ✗; Payments **N**; Third-party integrations **O**; Webhooks **N**; Report generation **R** ✅; Export/import **R** ✅ (CSV/JSON/PDF export) |
| 3.6 Backend Reliability | Central error handling **R** ◐; Request timeouts **R** ◐; Retry mechanisms **C** ✗; Circuit breakers **C** ✗; Graceful shutdown **R** ✅ (`SIGTERM` stops the listener, drains HTTP requests, drains job threads, closes the pool; `stop_grace_period` matches); Idempotency **R** ◐ (active-job guard only); Health checks **R** ✅ (real `/health`, `/ready`, `/live`); Resource management **R** ◐ (bounded Waitress threads and `wait_for_active_jobs`; per-container limits in Compose) |
| 3.7 Backend Optimisation | Redis **N** (single node, SQLite is sufficient); Query optimisation **C** ◐; Connection pooling **R** ✅ (psycopg pool in PostgreSQL mode; SQLite stays per-operation); Async processing **R** ◐; Worker queues **C** ✗; Memory optimisation **C** ◐ (sampling caps exist) |

### 04. Database Engineering

| Subcategory | Leaf items and classification |
| --- | --- |
| 4.1 Relational | PostgreSQL **R** ✅ (implemented production store, ADR-0008/0009/0010; verified against PostgreSQL 16 and in CI); MySQL/MariaDB **N**; SQL Server **N**; SQLite **R** ✅ (default local-development and test store) |
| 4.2 NoSQL | MongoDB/Cassandra/DynamoDB/CouchDB **N** |
| 4.3 Caching | Redis/Memcached **N** (premature at current scale) |
| 4.4 Database Design | Normalisation **C** ◐; Denormalisation **O**; ER diagrams **R** ✗; Relationships **R** ✅; Primary keys **R** ✅; Foreign keys **R** ✅; Constraints **R** ◐; Indexing **R** ✅; Data modelling **R** ◐ |
| 4.5 Database Engineering | ACID **R** ✅; Isolation levels **C** ◐ (SQLite defaults; PostgreSQL defaults from Phase 2.2-I); Query optimisation **C** ◐; Connection pooling **R** ✅ (psycopg pool in PostgreSQL mode); Migrations **R** ✅ (`scripts/migrate_database.py`, versioned SQL, verify-only mode); Seeding **R** ◐ (quality rules only); Read replicas **N**; Replication **N**; Partitioning **N**; Sharding **N**; Backup/restore **R** ◐ (verified SQLite archive; PostgreSQL `pg_dump`/`pg_restore` procedure documented, not yet rehearsed on staging) |
| 4.6 Database Tools | Prisma/Drizzle/TypeORM/Sequelize/Flyway/Liquibase **N**; Alembic **O** (Python migration option; a small versioned SQL runner is the lightweight alternative; the choice is recorded in Phase 2.2-P and implemented in Phase 2.2-I) |
| 4.7 Database Security | Encryption at rest **C** ✗; Encryption in transit **C** ◐ (TLS required for the PostgreSQL connection; SQLite is a local file); Least privilege **C** ◐ (separate migration and application roles supported via `DATABASE_MIGRATION_URL`; not enforced by the provider yet); Access control **R** ✅ (Supabase Auth + allow-list + per-dataset ownership with audited admin override); Audit logging **R** ◐ (`railguard.audit`, no append-only store); Secure backups **C** ◐ (verified SQLite archive; PostgreSQL `pg_dump` procedure documented); SQL-injection prevention **R** ✅ |

### 05. Authentication & Authorization

| Subcategory | Leaf items and classification |
| --- | --- |
| 5.1 Authentication | Registration **R** ✗; Login **R** ✗; Logout **R** ✗; Password hashing **R** ✗; Email verification **O**; Password reset **O**; MFA **O**; OAuth 2.0/OIDC **O**; SSO **N**; Passkeys **O** |
| 5.2 Session Management | Secure sessions **R** ✗; JWT **O**; Access/refresh tokens **O**; Token rotation/revocation **C** ✗; Secure cookies **R** ✗; Device management **O** |
| 5.3 Authorization | RBAC **R** ◐ (server-derived `user` / `admin`); ABAC **O**; Permission management **R** ◐ (allow-list); Resource-level access **R** ✅ (per-dataset ownership enforced in `backend/core/tenancy.py`); Role hierarchy **C** ✗; Policy enforcement **R** ✅ (service-layer checks for dataset, job, report and lineage paths) |
| 5.4 Identity Providers | Keycloak/Auth0/Cognito/Firebase/Entra ID **O** (local credential auth is sufficient for this deployment) |

### 06. Docker & Containerisation

| Subcategory | Leaf items and classification |
| --- | --- |
| 6.1 Fundamentals | Engine/images/containers/registry/Hub/lifecycle **R** ✅ (basic support) |
| 6.2 Docker Development | Dockerfile **R** ✅; Compose **R** ✅; Multi-stage build **R** ✅ (nginx image builds the SPA in a Node stage); Build args **O**; Env vars **R** ✅; Networking **R** ✅; Volumes **R** ✅; Bind mounts **R** ✅; Health checks **R** ✅; Container logs **R** ✅ |
| 6.3 Production Containers | Minimal base **C** ◐; Non-root **R** ✅; Read-only FS **R** ✅ (tmpfs for `/tmp`, `/run`, nginx cache); Resource limits **R** ✅ (memory/CPU in Compose); Tagging/versioning **R** ◐; Image signing **O**; Scanning **R** ◐ (Trivy in CI, report-only until a registry exists); Hardening **R** ✅ (`cap_drop: ALL`, `no-new-privileges`, loopback-only backend port) |
| 6.4 Registries | Docker Hub **O**; GHCR **R** ✗ (no publish pipeline); ECR/GAR/ACR **N** |

### 07. Git & Source Control

| Subcategory | Leaf items and classification |
| --- | --- |
| 7.1 Fundamentals | Init/clone/add/commit/push/pull/fetch/merge/rebase/stash/cherry-pick/tag **R** ✅ (git repo present) |
| 7.2 Workflows | GitHub Flow **R** ◐; Git Flow **N**; Trunk-based **O**; Feature branching **R** ✅; PRs **R** ◐ (template empty); Code reviews **R** ◐; Release branching **O** |
| 7.3 Repository Management | Branch protection **R** ✗ (host setting, unverifiable locally); CODEOWNERS **C** ✗; Issue template **C** ✗ (empty file); PR template **C** ✗ (empty file); Commit conventions **R** ◐; SemVer **R** ◐; Changelog **R** ✅; Release management **R** ✗ |
| 7.4 Hosting | GitHub **R** ✅; GitLab/Bitbucket/Azure Repos **N** |

### 08. CI/CD & Build Automation

| Subcategory | Leaf items and classification |
| --- | --- |
| 8.1 Continuous Integration | Automated builds **R** ✅ (both images built and Compose validated in CI); Automated tests **R** ✅; Code quality **R** ◐ (byte-compile + tests; ESLint pending approval); Type checking **R** ✅ (`npx tsc --noEmit`); Dependency validation **R** ✅ (`pip check`, `npm audit`); Security scanning **R** ✅ (SAST/SCA/secrets + Trivy image scan); PR validation **R** ✅ (on pull_request) |
| 8.2 Continuous Delivery | Build artefacts **R** ✗; Versioning **R** ◐; Staging deployment **C** ✗; Release approval **R** ✗; Production readiness **R** ✗ |
| 8.3 Continuous Deployment | Automated deployment **C** ✗; Deployment verification **R** ◐ (documented post-deploy checks in the runbook); Smoke tests **R** ◐ (browser suite runs against a real backend in CI); Health checks **R** ✅; Rollback automation **C** ✗; Release strategies **C** ✗ |
| 8.4 Tools | GitHub Actions **R** ✅; others **N** |
| 8.5 Strategies | Rolling **C** ✗; Blue-green **O**; Canary **O**; Recreate **O**; Feature flags **O** |
| 8.6 Pipeline Management | Workflow YAML **R** ◐; Environment separation **R** ✗; Secrets **R** ◐ (repo secrets unused); Build caching **R** ✅ (pip cache); Parallel jobs **C** ◐; Approval gates **R** ✗; Notifications **O** |

### 09. Cloud Computing & Infrastructure

| Subcategory | Leaf items and classification |
| --- | --- |
| 9.1 Providers | AWS/Azure/GCP/Cloudflare **N** (on-prem/WSL deployment) |
| 9.2 Compute | VMs/EC2/etc **N**; container services **O**; serverless **N**; managed hosting **N** |
| 9.3 Storage | S3/Blob/GCS/object/block/file **N** (local filesystem by design) |
| 9.4 Cloud DB | RDS/Aurora/DynamoDB/Azure SQL/Cloud SQL/managed Redis **N** |
| 9.5 Networking | VPC/subnets/route tables/IGW/NAT/SGs/NACLs/LB/private networking **N** (no cloud account) |
| 9.6 IaC | Terraform/OpenTofu/Ansible/Pulumi/CloudFormation **O** (only if cloud deployment is chosen); IaC/config management/state **O** |

### 10. Kubernetes & Orchestration

| Subcategory | Leaf items and classification |
| --- | --- |
| 10.1–10.6 | All **N** for the current single-node deployment. **O** only if the platform moves to a multi-service cluster; the Docker Compose topology is the supported production packaging today. |

### 11. DevSecOps & Application Security

| Subcategory | Leaf items and classification |
| --- | --- |
| 11.1 Secure Development | Secure coding standards **R** (done) (`SECURITY.md`, `docs/security/secure_development.md`); Threat modelling **R** (done) (`docs/security/threat_model.md`, STRIDE); Security reviews **R** (in progress; no independent review); Least privilege **R** (in progress: process isolation, API allow-list and per-dataset ownership; administrators are the only cross-tenant readers); Input sanitisation **R** (in progress) (upload content signatures, CSV formula neutralisation, parameterised SQL; auth input now handled by Supabase); Secure defaults **R** (done) (fail-closed startup validation in production/staging) |
| 11.2 Web App Security | OWASP Top 10 **R** (in progress; A01/A03/A05/A06/A08 and A07 handled, including per-dataset ownership with audited admin override; no independent review); SQLi prevention **R** (done) (bound parameters + identifier allow-list); XSS prevention **R** (in progress) (React escaping; legacy `|safe` audit remains); CSRF **R** (not applicable to bearer tokens; no cookie sessions); SSRF **R** (done) (no outbound user URLs); CORS **R** (done) (exact allow-list, wildcard rejected); CSP **R** (done) (`object-src 'none'`, no CDN scripts; legacy `'unsafe-inline'` remains); secure headers **R** (done); secure uploads **R** (in progress) (extension, size, binary/signature/NUL rejection; no AV engine) |
| 11.3 Scanning | SAST **R** ✅ (Bandit); DAST **C** ✗ (needs a running authenticated target; scheduled with M9); SCA **R** ✅ (pip-audit); container scanning **R** ✅ (Trivy in CI); IaC scanning **O** ✗ (single Compose file); secret scanning **R** ✅ (detect-secrets); license scanning **C** ✗ |
| 11.4 Tools | Bandit, pip-audit, detect-secrets, Trivy and Dependabot are wired — **R** ✅ for SCA + secret scanning; DAST vendor **O** (ZAP later) |
| 11.5 Secrets | Env vars **R** ✅ (documented, git-ignored `.env`); Secrets Manager/Vault/Key Vault **O** ✗ (not integrated); rotation **R** ✅ (documented manual procedure); revocation **R** ✅ (emergency procedure + history search) |
| 11.6 Governance | Policies **R** (done) (`SECURITY.md` + security docs); vulnerability management **R** (done) (severity SLAs, scheduled scans, Dependabot); audit trails **R** (in progress) (request IDs + logs + authenticated user IDs; no append-only actor store until M6); incident response **R** (done) (`docs/security/incident_response.md`); access reviews **R** (in progress) (quarterly checklist); compliance **C** (out of scope) |

### 12. Software Testing & QA

| Subcategory | Leaf items and classification |
| --- | --- |
| 12.1 Unit | Component/function/service tests **R** ✅; mocking **R** ◐ |
| 12.2 Integration | API **R** ✅; database **R** ✅; service **R** ✅; external API **O** (Hadoop integration is environment-gated) |
| 12.3 E2E | User journeys **R** ✅ (API-level workflow); auth flows **R** ◐ (401/403 and identity lifecycle covered by API tests; a real Supabase session cannot be exercised without credentials); business workflow **R** ✅; browser automation **R** ✅ (Playwright: 19 routes × 3 viewports, keyboard/dialog checks and structural accessibility) |
| 12.4 Performance | Load **R** ◐ (one performance test); stress/spike/soak **C** ✗; scalability **C** ✗; benchmarking **C** ◐ |
| 12.5 Security | Penetration **C**; vulnerability **R** (done) (SAST/SCA/secret gates + regression tests); authn/authz testing **R** (done) (401/403/JWKS/allow-list tests in `tests/security/test_auth.py` plus cross-tenant tests in `tests/security/test_tenant_isolation.py`); API security **R** (done) (header/IDOR tests) |
| 12.6 Tools | pytest **R** ✅; Jest/Vitest **R** ✗ (frontend unit runner pending dependency approval); Playwright **R** ✅ (browser, responsive and accessibility suites in CI); Postman **O**; Supertest **N**; k6/JMeter **C** ✗; Pact **N** |
| 12.7 Metrics | Coverage **R** ◐ (tooling configured, no gate); defect density **O**; regression rate **O**; execution time **C** ◐; quality gates **R** ◐ (tests, type-check, build, browser and container gates in CI; coverage threshold not enforced) |

### 13. Monitoring, Logging & Observability

| Subcategory | Leaf items and classification |
| --- | --- |
| 13.1 Metrics | CPU/memory/disk/network **C** ✗ (host/container scope); API latency **R** ✗ (no histogram yet); error rates **R** ◐ (request counters by status/endpoint); throughput **R** ◐ (`railguard_http_requests_total`) |
| 13.2 Logging | Application/access/error logs **R** ◐; audit logs **R** ◐ (`railguard.audit`: admin overrides and legacy-unowned access; no append-only store); structured logging **R** ✅ (`LOG_FORMAT=json` emits one JSON object per line); centralised logging **O**; retention **R** ◐ (rotation configured) |
| 13.3 Tracing | OpenTelemetry **C** ✗; trace IDs **R** ◐ (`X-Request-Id` validated/generated/echoed; structured request logging in M6); spans/dependencies/correlation **C** ✗ |
| 13.4 Tools | Prometheus-compatible `/metrics` endpoint **R** ✅ (no client library; counters are scrape-ready); Prometheus/Grafana/Loki/ELK/OpenSearch/Sentry/Datadog/New Relic/Jaeger **O** (no monitoring account provisioned) |
| 13.5 Alerting | Alertmanager/error/uptime/resource/incident/escalation **R** ◐ (suggested Prometheus alert rules documented in the runbook; no alerting backend deployed) |

### 14. Performance Engineering

| Subcategory | Leaf items and classification |
| --- | --- |
| 14.1 Frontend | Bundle optimisation **C** ◐; lazy loading **C** ✗; image compression **O**; caching **C** ◐; CDN **N**; Web Vitals **C** ✗ |
| 14.2 Backend | Async processing **R** ◐; Redis **N**; pooling **N**; worker queues **C** ✗; compression **C** ✗; query optimisation **C** ◐ |
| 14.3 Database | Index optimisation **C** ◐; query plans **C** ✗; slow-query analysis **C** ✗; partitioning **N**; connection management **N** |
| 14.4 Network | CDN **N**; HTTP compression **C** ✗; HTTP/2 **C** ✗; HTTP/3 **O**; TLS optimisation **R** ✗; latency **C** ◐ |

### 15. Scalability & High Availability

| Subcategory | Leaf items and classification |
| --- | --- |
| 15.1 Scaling | Vertical **R** ✅ (documented host sizing); horizontal **C** ✗ (PostgreSQL removes the metadata-writer blocker, but in-process jobs, startup recovery and local files still block it until M4 and shared storage); auto-scaling **N**; capacity planning **R** ✗ |
| 15.2 Load distribution | Load balancers **C** ✗; reverse proxies **R** ✅ (nginx config); traffic distribution **C** ✗; health-based routing **C** ✗ |
| 15.3 Reliability | Failover **C** ✗; redundancy **C** ✗; circuit breakers **C** ✗; retry policies **C** ✗; graceful degradation **R** ✅ (Hadoop → local fallback is explicit); fault isolation **R** ◐ |
| 15.4 Distributed | CAP **C** ◐ (documented for future); eventual consistency **N**; distributed transactions **N**; leader election **N**; service discovery **N**; distributed locking **N** |
| 15.5 Standards | SLI/SLO/SLA **R** ✗; error budgets **C** ✗; availability targets **R** ✗ |

### 16. Networking & Protocols

| Subcategory | Leaf items and classification |
| --- | --- |
| 16.1 Fundamentals | TCP/IP, OSI, IPv4/IPv6, subnetting, ports, DNS, DHCP, NAT **O** (environment knowledge, not code) |
| 16.2 Protocols | HTTP **R** ✅; HTTPS/TLS **R** ✗; WebSocket/SSH/SMTP/SFTP **N** (Hadoop uses internal SSH only) |
| 16.3 Infrastructure | Nginx **R** ✅; HAProxy **O**; Cloudflare **N**; firewalls **R** ◐ (host responsibility); VPN **N**; reverse proxy **R** ✅; load balancing **C** ✗ |
| 16.4 Security | Segmentation **O**; TLS certificates **R** ✗; WAF **O**; DDoS **N** (private deployment); private endpoints **N**; network policies **N** |

### 17. Message Queues & Event Streaming

| Subcategory | Leaf items and classification |
| --- | --- |
| 17.1 Brokers | RabbitMQ/Kafka/Redis Streams/SQS/PubSub **O** (only when jobs must survive process restarts across replicas) |
| 17.2 Event processing | Producers/consumers/ordering/DLQ/retry/replay **C** ✗ |
| 17.3 Reliability | Delivery semantics/idempotent consumers/outbox/schema registry **C** ✗ |

### 18. Backup, Recovery & Disaster Management

| Subcategory | Leaf items and classification |
| --- | --- |
| 18.1 Backup | DB/file/config backups **R** ◐ (`scripts/backup_storage.py` for SQLite; verified `pg_dump`/`pg_restore` procedure for PostgreSQL in `docs/operations/backup_recovery.md` §7); encryption **C** ✗; scheduling **R** ✗; retention **R** ◐ (documented policy, manual execution) |
| 18.2 Recovery | DB restoration **R** ◐ (SQLite verified restore + PostgreSQL dump/restore procedure; no rehearsal on staging yet); PITR **C** ◐ (SQLite WAL + file snapshots; managed PostgreSQL PITR available from the provider, untested); infrastructure/app recovery **R** ✗; rollback **R** ◐ (migration and restore rollback documented, not yet rehearsed) |
| 18.3 Disaster recovery | DR plan **R** ◐ (database cutover/rollback runbook exists; full DR plan pending); RTO/RPO **R** ✗; failover **C** ✗; restore testing **R** ✗; continuity **C** ✗ |
| 18.4 Incident management | Detection/classification/response/RCA/postmortems/preventive **R** ◐ (`docs/security/incident_response.md` and the operations runbook cover detection, response and escalation; postmortem cadence is manual) |

### 19. Developer Experience & Workflow

| Subcategory | Leaf items and classification |
| --- | --- |
| 19.1 Tooling | VS Code **R** ✅; IntelliJ **N**; terminal **R** ✅; package managers **R** ✅; dev containers **O** ✗ |
| 19.2 Code quality | ESLint **R** ✗; Prettier **R** ✗; SonarQube **O**; static analysis **R** ✗; type checking **R** ✗; complexity analysis **C** ✗ |
| 19.3 Collaboration | GitHub Projects/Jira/Linear **O**; PRs **R** ✅; code reviews **R** ◐; sprint planning **O**; issue tracking **R** ◐ |
| 19.4 Standards | Coding standards **R** ✗; branch naming **R** ✗; commit standards **R** ◐; code ownership **C** ✗; review guidelines **R** ✗; release guidelines **R** ✗ |

### 20. Software Documentation

| Subcategory | Leaf items and classification |
| --- | --- |
| 20.1 Project docs | README **R** ✅; installation/setup/config/troubleshooting **R** ◐ (README + empty troubleshooting file) |
| 20.2 Technical docs | Architecture/API/database/infrastructure/security/dependencies **R** ◐ (architecture, API, security and dependency docs exist; data dictionary/contracts pending) |
| 20.3 Operational docs | Deployment/monitoring/backup/recovery/incident/maintenance **R** ✅ (deployment guide, operations runbook, incident response, SQLite backup and PostgreSQL migration runbooks; the troubleshooting file is still empty) |
| 20.4 API & schema | OpenAPI/Swagger **R** ✅; AsyncAPI **N**; ERD **R** ✅; sequence diagrams **R** ✅ |

### 21. Compliance, Governance & Privacy

| Subcategory | Leaf items and classification |
| --- | --- |
| 21.1 Security standards | OWASP **R** ◐; ISO 27001/SOC 2/NIST/CIS **O** (organisational certification, not code) |
| 21.2 Privacy | Classification/minimisation/consent/retention/deletion/policies **C** ◐ (datasets may contain passenger counts, not PII; add policy when PII is onboarded) |
| 21.3 Audit & governance | Audit trails **R** ✗; access reviews **R** ✗; change management **R** ◐; risk assessment **R** ✗; evidence **C** ✗ |
| 21.4 Legal | GDPR **O**; Indian DPDP **C** (project is India-oriented); PCI DSS **N**; industry rules **O** |

### 22. Advanced Enterprise Engineering

| Subcategory | Leaf items and classification |
| --- | --- |
| 22.1 API management | Kong/AWS API Gateway/Apigee **N**; rate/quota **C** ◐ |
| 22.2 Service mesh | Istio/Linkerd/traffic/mTLS/observability **N** |
| 22.3 GitOps | Argo CD/Flux/declarative/reconciliation **N** (no cluster) |
| 22.4 Workflow orchestration | Temporal/Airflow/scheduling/distributed **O** (Hadoop jobs are synchronous) |
| 22.5 Search | Elasticsearch/OpenSearch/full-text/indexing **N** |
| 22.6 Analytics engineering | ClickHouse/BigQuery/Snowflake/pipelines/warehousing **N** (Hadoop is the analytics engine) |
| 22.7 Multi-tenancy | Isolation/permissions/separation/limits **R** ◐ (dataset-level tenant isolation with audited admin override; no per-tenant quotas or separate schemas) |
| 22.8 Cost engineering | Monitoring/optimisation/allocation/budgets/FinOps **N** (no cloud spend) |

### 23. AI & Machine Learning Integration

| Subcategory | Leaf items and classification |
| --- | --- |
| 23.1 AI integration | LLM API/local model/model serving/streaming/workflow **N** (deterministic anomaly model only) |
| 23.2 Retrieval & search | RAG/embeddings/vector DB/semantic/hybrid/reranking **N** |
| 23.3 AI infrastructure | Ollama/vLLM/Hugging Face/MLflow/versioning/monitoring **N**; model versioning **C** ◐ (algorithm constants in code) |
| 23.4 AI security | Prompt injection **N**; data privacy **R** ✅ (processing stays local); output validation **R** ✅ (bounded payloads); model access control **C** ◐; usage monitoring **C** ✗ |
| 23.5 AI evaluation | Model evaluation **C** ◐ (unit tests); hallucination **N**; quality metrics **C** ◐; latency **R** ◐ (sampling caps); cost **N** |

### 24. Release & Production Operations

| Subcategory | Leaf items and classification |
| --- | --- |
| 24.1 Release management | SemVer **R** ◐; release notes **R** ✅ (CHANGELOG); tags **R** ✗; artefacts **R** ◐ (container images built and scanned in CI; no registry publish); deployment approval **R** ✗ |
| 24.2 Environments | Dev/test/staging/prod **R** ◐ (configs exist; only dev is exercised); isolation **R** ✗ |
| 24.3 Operations | Uptime monitoring **R** ✗ (external probe not provisioned); health checks **R** ✅; incident management **R** ◐ (documented runbook and incident process; no paging integration); capacity **R** ◐ (host sizing documented; Compose limits set); maintenance windows **O**; operational reviews **C** ✗ |
| 24.4 Verification | Smoke tests **R** ◐ (Playwright browser suite against a real backend in CI); deployment verification **R** ◐ (documented `/health`, `/ready`, `/metrics` checks); synthetic monitoring **C** ✗; rollback verification **R** ◐ (procedure documented; not yet rehearsed on staging); post-release monitoring **R** ◐ (metrics exposed; dashboard not provisioned) |

### 25. Engineering Maturity & Optimisation

| Subcategory | Leaf items and classification |
| --- | --- |
| 25.1 Metrics | DORA/deployment frequency/lead time/change failure/MTTR **C** ✗ |
| 25.2 Reliability | SRE/error budgets/reviews/chaos/failure testing **C** ✗ |
| 25.3 Improvement | Debt reduction/architecture reviews/dependency updates/performance/security reviews/retrospectives **R** ◐ (no cadence) |
| 25.4 Maintenance | Version upgrades/legacy code/deprecation/migration/roadmaps **R** ◐ (dual frontend and empty compatibility modules need a plan) |

## Priority findings (technical weaknesses)

1. **Per-dataset ownership is implemented; admin override is audited.** Every
   dataset-scoped path is enforced in the service layer (`backend/core/tenancy.py`);
   cross-user access returns `404`, legacy `owner_id IS NULL` rows are invisible
   to ordinary users, and every administrator override is logged as
   `admin_override` / `legacy-unowned`. Remaining gap: an independent security
   review of the policy.
2. **Insecure defaults in production.** `SECRET_KEY` fell back to a known literal
   and rate limiting was off. **Resolved in M2:** startup now refuses unsafe
   production/staging settings (`backend/core/config_validation.py`).
3. **CI/CD was largely empty.** Build/lint/tests workflows were 0-byte files and
   no security workflow existed. **Resolved in M2 and the RC pass:** the empty
   files were removed, `security-scan.yml` runs SAST/SCA/secrets/Trivy,
   Dependabot is configured, and `ci.yml` now runs tests (3.11/3.12), PostgreSQL
   migrations and adapter tests, frontend type-check/build, a Playwright browser
   and accessibility job, and container builds with SARIF scans.
4. **Documentation was 0-byte.** Architecture, API, data and operations documents
   were empty placeholders. **Resolved in M1/M2** under `docs/`.
5. **No migrations.** Schema evolution relied on `CREATE TABLE IF NOT EXISTS`
   plus ad-hoc `ALTER TABLE` in `init_db`. **Resolved:** versioned migrations
   (`0001_initial_schema.sql`) apply to SQLite and PostgreSQL through
   `scripts/migrate_database.py`, with transactional import and verify-only mode.
6. **Background jobs are process-local threads.** A restart marks jobs failed,
   and multiple workers would race; there is no queue or lease. **M4.**
   PostgreSQL does not fix this: the application stays single-instance until
   leases/heartbeat recovery and shared file storage exist.
7. **Repository/domain layers are dead code.** `database/models`,
   `database/repositories` are empty; services call the database module directly.
   **M7.**
8. **Two frontends.** React SPA and Jinja templates duplicate screens with no
   documented source of truth. **M8.**
9. **Observability is still thin, but no longer absent.** Request IDs are
   validated/echoed, `LOG_FORMAT=json` emits structured logs, `railguard.audit`
   records ownership overrides, and `/metrics` exposes Prometheus counters.
   Missing: latency histograms, a deployed metrics backend and alerting. **M6.**
10. **No dependency pinning or vulnerability scanning.** Scanning, Dependabot and
    a weekly CI schedule are in place; reproducible lock files remain M5.
11. **Readiness was not real.** `/ready` returned ready unconditionally (fixed in
    Milestone 1).
12. **`backend/core/version.py` crashed on import.** `os` was used without an
    import (fixed in Milestone 1).

## Milestone order

The checklist is implemented in dependency order, not numeric order. Each
milestone must pass its verification gate before the next begins.

| # | Category | Why now | Gate |
| --- | --- | --- | --- |
| M1 | 01 Architecture & System Design | Establish the baseline, decisions and machine-checked contracts | 126+ tests pass, OpenAPI covers every route, architecture checks pass |
| M2 | 11 DevSecOps & Application Security | Harden defaults, uploads, headers and the supply chain; document the security operating model | Security scans clean, malicious request matrix rejected, production refuses unsafe config |
| M3 | 05 Authentication & Authorization | Supabase Auth, backend JWKS verification, server-side allow-list and protected SPA/Jinja surfaces are implemented (Phase 1) | Auth tests pass; per-dataset ownership remains future work |
| M4 | 03 Backend Reliability | Graceful shutdown, timeouts, idempotency, durable jobs | Failure-injection tests |
| M5 | 08 CI/CD & Build Automation | Make every future change verifiable | Real lint/type/build/security workflows |
| M6 | 13 Observability | Operate what we ship | Metrics endpoint, structured logs, readiness/liveness SLOs |
| M7 | 04/18 Database & Recovery | PostgreSQL metadata store, versioned migrations, backup verification, restore drill, ownership gate | Full suite green on SQLite and PostgreSQL; staging import verified; restore/rollback drilled |
| M8 | 02/12 Frontend Quality | Accessibility, lint, tests, routing | Vitest + axe + build gate |
| M9 | 16/24 Production Ops | TLS, reverse proxy, release process | Deployment smoke test |
| M10 | 25 Maturity | DORA metrics and continuous improvement | Dashboard + review cadence |

Within M7, Phase 2.2 is split by [ADR-0009](../adr/0009-phase-2-2-split.md) into
2.2-P (persistence contract and schema planning) and 2.2-I (PostgreSQL adapter
implementation, verified locally against PostgreSQL 16.15 and covered by CI
(`postgres:16`, patch version not pinned); see
[ADR-0010](../adr/0010-postgresql-type-mapping.md)). Phases 2.3–2.6 keep their
ADR-0008 scope and gates.

Items marked **NOT APPLICABLE** are deliberate scope decisions, not omissions.
They are revisited if the deployment model changes (cloud, Kubernetes,
multi-tenant, external LLM).
