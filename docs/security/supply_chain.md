# Supply Chain Security

This document describes the scanning gates that protect the build and runtime,
how to run them locally, and how findings are handled.

## Gates

| Gate | Tool | Scope | Runs in |
| --- | --- | --- | --- |
| SAST | Bandit | `backend/`, `scripts/` | `scripts/security_scan.py`, CI |
| SCA | pip-audit | `requirements.txt` (resolved) | `scripts/security_scan.py`, CI |
| Secret scanning | detect-secrets | git-tracked files | `scripts/security_scan.py`, CI |
| Container scan | Trivy | built Docker image (OS + libraries) | CI (`security-scan.yml`) |
| Dependency consistency | `pip check` | installed environment | `ci.yml` |
| Update PRs | Dependabot | pip, npm, GitHub Actions, Docker | `.github/dependabot.yml` |

Dependabot complements scanning: pip-audit detects a vulnerable resolved
version, Dependabot opens the upgrade PR. Both must be enabled — scanning alone
does not fix anything, and update PRs alone do not prove the current tree is
clean.

DAST (ZAP) is classified **conditional** and is not run automatically yet: it
needs a running instance and a stable base URL plus test credentials for an
allow-listed account. IaC scanning (Checkov) is **optional** because the
deployment is a single Docker Compose file and a small nginx config.

## Running locally

```bash
python -m pip install -r requirements-security.txt
python scripts/security_scan.py
```

Exit codes:

- `0` — all gates ran and found nothing (or missing tools were explicitly skipped
  with `--allow-missing`).
- `1` — at least one finding.
- `2` — a scanner was missing or failed to run.

A missing tool fails the run. This is deliberate: a green result must mean the
checks actually ran. Use `--allow-missing` only for a quick local smoke test.

Container scanning needs Docker and is therefore CI-only:

```bash
docker build -t railguard:local .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
  aquasec/trivy image railguard:local
```

## Reviewed suppressions

Bandit suppressions use inline `# nosec <ID>` comments with a written reason.
They are limited to:

| ID | Where | Why |
| --- | --- | --- |
| B404 / B603 | `backend/integrations/hadoop/`, `scripts/security_scan.py` | Process execution uses fixed argument arrays and `shell=False`; confined to the Hadoop integration by `tests/architecture/test_layering.py`. |
| B104 | probe address normalisation, container bind | Not binding an untrusted interface; the app sits behind TLS/reverse proxy in deployment. |
| B108 | WSL `/tmp/railguard_jobs/<uuid>` | Linux path inside WSL; the job id is a generated UUID. |
| B110 | background probes, best-effort cache persistence, connection cleanup, shutdown | A failure there must not crash a request, mask the original error, or hide real results. |
| B105 | status labels (`passed`) and a path-exclusion regex | Not credentials. |
| B311 | sample-data generator | Deterministic fixtures, not cryptography. |
| B608 | `backend/core/database.py`, `backend/core/db/`, `backend/core/migration/` | Table/column names cannot be bound parameters; every site passes them through `identifier()` (strict `[A-Za-z_][A-Za-z0-9_]*`) or a constant table name, and values remain bound. |

`B101` (asserts in the migration source reader) was **fixed**, not suppressed:
the two internal asserts were replaced with explicit `RuntimeError` checks so
`python -O` cannot remove them.

`B324` (SHA-1) was **fixed**, not suppressed: the anomaly cache key now passes
`usedforsecurity=False`.

Secret scanning finds dummy credentials in test fixtures and the CI-local
PostgreSQL service. Those exact lines carry `# pragma: allowlist secret` with a
reviewed reason in context; a new credential on another line is still reported.

## Finding handling

| Severity | Target |
| --- | --- |
| Critical | Fix or disable the affected feature within 24 hours; release a patch. |
| High | Fix within 7 days. If not fixable, document the compensating control and expiry. |
| Medium | Fix within 30 days or record a tracked exception. |
| Low | Fix in the next maintenance window. |

Rules:

1. Never merge a change that introduces a new Critical/High finding without an
   explicit, reviewed exception.
2. Prefer upgrading the dependency; do not pin a vulnerable version.
3. If a finding is a false positive, add the narrowest suppression with a
   one-line reason and reference this document.
4. Re-check findings on the weekly scheduled run even with no code changes.

## Dependency policy

- Runtime dependencies live in `requirements.txt`; test tooling in
  `requirements-dev.txt`; scanners in `requirements-security.txt`.
- New dependencies need a justification in review and must be actively
  maintained.
- Ranges are allowed for libraries, but releases should be produced from a
  resolved lock/scan, and CI re-audits weekly.
- Do not add a dependency that duplicates the standard library or an existing
  package.

## Current status (M2)

- SAST: clean after triaging the initial 24 items and the database/migration
  additions; real issues were fixed, the rest are narrow reviewed suppressions.
- SCA: clean at time of writing (`No known vulnerabilities found`). The socket
  timeout is 60s so a slow advisory lookup fails visibly instead of hanging.
- Secrets: clean over tracked files after allowlisting dummy test/CI credentials.
- Container scan: wired in CI; first result depends on the base image and OS
  packages built on the runner.
