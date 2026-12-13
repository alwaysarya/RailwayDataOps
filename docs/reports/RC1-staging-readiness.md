# Release candidate: staging readiness (RC1)

- Date: 2026-12-13
- Scope: tenant isolation, PostgreSQL path, frontend quality, CI/CD, container
  hardening, observability, operations documentation
- Status: **Ready for staging, not for public production**
- Previous gate: M2 DevSecOps (163 tests at the time of that report)

No tag or deployment was made as part of this verification. All results below
were produced from the working tree before the verified milestone was published;
the commit series is recorded in
[PG2 §11.1](PG2-real-staging-readiness.md#111-git-publication).

## 1. What changed

| Area | Change |
| --- | --- |
| Tenant isolation | `datasets.owner_id` plus a central policy module (`backend/core/tenancy.py`); ownership enforced in dataset, job, report and lineage services for listing, detail, preview, download, deletion, profiles, rules, anomalies, comparison, lineage, analytics and distributed runs |
| Identity | Uploads always persist the authenticated immutable user ID. Foreign, missing and legacy (`owner_id IS NULL`) resources return `404`. Administrators may cross owners; every override is logged to `railguard.audit` and counted in `railguard_admin_override_total` / `railguard_legacy_owner_access_total` |
| PostgreSQL | `0001_initial_schema.sql` includes `owner_id` and `idx_datasets_owner_id`; migration runner, transactional importer, verify-only mode and a disposable acceptance procedure |
| Reliability | Graceful shutdown (signal → stop listener → drain HTTP → drain jobs → close pool), bounded `limit`/`offset` pagination, active-job draining |
| Observability | In-house Prometheus registry, `/metrics`, JSON log format, `railguard.audit` and `railguard.lifecycle` loggers |
| Frontend | Responsive chart fix, valid heading outline (`h2` for card/empty state), labelled upload input, structural accessibility suite |
| Containers | Read-only root filesystems, `cap_drop: ALL`, `no-new-privileges`, tmpfs scratch, resource limits, loopback-only backend port, nginx `/metrics` denial |
| CI/CD | Test matrix, PostgreSQL service job, frontend type-check/build/audit, Playwright browser + accessibility job, container build and SARIF scans, report-only Trivy |
| Docs | Operations runbook, PostgreSQL acceptance procedure, SQLite and PostgreSQL backup/restore procedures, corrected security/architecture/API/checklist claims |

## 2. Verification evidence (local host)

| Gate | Command | Result |
| --- | --- | --- |
| Backend suite | `python -m pytest -q` | **567 passed, 16 skipped** (3:52) |
| Security regression | `python -m pytest -q tests/security tests/unit/test_observability.py tests/api/test_pagination.py tests/migration/test_migration_import.py` | **195 passed** |
| Container/deployment contracts | `python -m pytest -q tests/security/test_container_hardening.py` | **9 passed** |
| SAST / SCA / secrets | `python scripts/security_scan.py` | Bandit clean, pip-audit clean, detect-secrets clean |
| Python dependency audit | `pip-audit -r requirements.txt` | No known vulnerabilities |
| PostgresQL API/auth acceptance (PG2) | `pytest -q tests/database/test_postgres_api_acceptance.py` with `TEST_POSTGRES_URL` | **6 passed**; disposable API harness **57/57 HTTP + 64/64 semantic** (see [PG2](PG2-real-staging-readiness.md)) |
| Frontend type-check | `npx tsc --noEmit` | Exit 0 |
| Frontend build | `npm run build` | Succeeded (chunk-size advisory only) |
| Browser/visual/accessibility | `npx playwright test` | **81 passed** (desktop/tablet/mobile) |
| Frontend dependency audit | `npm audit --omit=dev --audit-level=high` | 0 vulnerabilities |
| Compile gate | `python -m compileall -q backend scripts` | Exit 0 |
| Environment | `python scripts/validate_environment.py` | READY |
| YAML configs | `yaml.safe_load` on CI, compose, logging and Hadoop configs | Parsed; CI jobs `browser, containers, frontend, postgres, test` |
| Live stack | `/health`, `/ready`, `/metrics`, `/api/v1/system/status` (direct and via Vite proxy) | 200 on all four |

Skipped tests and why:

- 14 PostgreSQL tests — `TEST_POSTGRES_URL` was unset for this run (the
  `postgres` CI job runs them against `postgres:16`). **Update 2026-12-14: these
  14 tests now pass locally against a disposable PostgreSQL 19.0 cluster; see
  [PG1 staging acceptance](PG1-staging-acceptance.md).**
- 1 distributed test — HDFS/YARN daemons are not running on this host.
- 1 backup test — symlinks are not permitted on Windows.

Local environment note: `pip check` reports a pre-existing conflict from
`onnxruntime` (installed outside this project's requirements); it is not a
RailGuard dependency and does not appear in the project environment.

## 3. Tenant isolation proof

`tests/security/test_tenant_isolation.py` (29 cases) exercises, for an ordinary
user against another user's dataset ID:

- `404` on dataset detail, quality, preview, original/cleaned download, profile,
  rules evaluation and history, anomalies and history, comparison and runs,
  lineage, lineage history and export;
- `404` on analytics charts and distributed readiness/runs by `dataset_id`;
- `404` on cleaning preview, job creation, report creation and deletion;
- listing is owner-scoped for datasets, jobs, reports and global lineage history;
- legacy `owner_id IS NULL` rows are invisible to ordinary users;
- administrators see cross-owner and legacy rows only with an audit record.

PostgreSQL parity is covered by
`tests/database/test_postgres_integration.py::test_dataset_ownership_is_enforced_through_postgres_queries`,
which runs in CI.

## 4. Not verified here (external or unavailable)

| Item | Reason |
| --- | --- |
| PostgreSQL migration/acceptance run | **Completed 2026-12-14** on a disposable local PostgreSQL 19.0 cluster: migrations, import, integrity, rollback and backup/restore all passed (see [PG1 staging acceptance](PG1-staging-acceptance.md)). **PG2** then ran the PostgreSQL-backed two-user API/auth/tenant acceptance (57/57 HTTP, 64/64 semantic, fail-closed startup, repeatable test) — see [PG2 real staging readiness](PG2-real-staging-readiness.md). A real staging instance and a real Supabase-token smoke remain outstanding |
| Container image build and Trivy scan | Docker CLI is not installed on this host; CI `containers` job performs it |
| Real Supabase sign-in and cross-user browser check | No project credentials or allow-listed identities |
| TLS, domain, DNS, registry, monitoring backend | Not provisioned; no fabricated credentials |
| Backup restore drill on staging | No staging database; procedure documented |
| Independent security review of the ownership policy | Not performed |
| ESLint/Prettier/Vitest/axe-core | New dev dependencies require explicit approval |

## 5. Verdict

**READY FOR STAGING, NOT PUBLIC PRODUCTION.**

The application is safe to run for a controlled staging cohort: tenant isolation
is enforced and tested, the database path is versioned, the runtime is hardened,
and the release gates are automated. It is not ready for unrestricted public
traffic until the external items in section 4 are completed — in particular a
real staging identity-provider smoke test, a restore drill against the real
staging database, TLS at the edge, and an independent review of the ownership
policy. The PostgreSQL migration/import/rollback/backup-restore acceptance gap is
closed by [PG1](PG1-staging-acceptance.md); the PostgreSQL-backed API,
authentication and two-user tenant-isolation acceptance is recorded in
[PG2](PG2-real-staging-readiness.md).
