# Milestone 2 — DevSecOps & Application Security (Category 11)

- Date: 2026-12-06
- Scope: Category 11 subcategories 11.1–11.6
- Status: **Complete** — verification gate passed
- Previous gate: M1 baseline, `163 passed, 1 skipped`

## 1. Objective

Turn security from a set of accidental behaviours into a verified baseline:
fail closed on unsafe configuration, validate what users upload, stop CSV
formula injection at download boundaries, document the threat and incident
model, and make supply-chain checks a real gate rather than empty workflow files.

Authentication and authorization are deliberately **not** part of this
milestone. They are M3 and remain the largest production blocker.

## 2. Features delivered

| Subcategory | Delivered |
| --- | --- |
| 11.1 Secure development | Written secure-coding standard, STRIDE threat model, fail-closed startup validation, `StagingConfig`, request/upload boundary review |
| 11.2 Web application security | Upload content validation (binary/signature/NUL/HTML/XML/archive rejection), filename hardening, spreadsheet-formula neutralisation on every CSV download, CSP tightening, validated `X-Request-Id`, CORS guardrails |
| 11.3 Scanning | Real SAST (Bandit), SCA (pip-audit), secret scanning (detect-secrets), Trivy container scan in CI, scheduled weekly re-scan |
| 11.4 Tools | Bandit, pip-audit, detect-secrets, Trivy, Dependabot; tool versions isolated in `requirements-security.txt` |
| 11.5 Secrets | Secret inventory, rotation procedure, emergency revocation, access review; startup rejects weak/default production secrets |
| 11.6 Governance | `SECURITY.md`, vulnerability SLAs, incident-response playbooks, quarterly access-review checklist, scan evidence and report |

### Startup configuration rules (11.1)

Production and staging refuse to start when any of these is true:

- `SECRET_KEY` is empty, shorter than 32 characters, or a known placeholder
  (`railway-data-quality-secret-key`, `change-me-in-production`, …);
- rate limiting is disabled or negative;
- `DEBUG` or `TESTING` is enabled;
- upload limit is non-positive or extensions include anything other than CSV;
- CORS contains a wildcard.

Development and testing log warnings instead of blocking so the local workflow
still works. Wildcard CORS is rejected in every environment.

### Upload and download rules (11.2)

Uploads must be non-empty UTF-8 text, must not contain NUL bytes, and must not
look binary or like HTML, XML, PDF, ZIP, gzip, ELF, JPEG or PNG. Filenames are
reduced to a safe basename with a CSV extension. Stored cleaned/quarantine files
retain exact values; only exported/downloaded CSV copies neutralise leading
`=`, `+`, `-`, `@`, tab and carriage return with a `'` prefix.

## 3. Technologies

- **SAST:** Bandit 1.9 with a repository `.bandit` policy.
- **SCA:** pip-audit 2.10 against `requirements.txt`.
- **Secrets:** detect-secrets 1.5 over git-tracked files.
- **Container:** Trivy via `aquasecurity/trivy-action` in GitHub Actions.
- **Updates:** GitHub Dependabot (pip, npm, Actions, Docker).
- **Runtime:** Python 3.12 / Flask 3 / Waitress; no new runtime dependency.

Scanner versions are lower-bounded in `requirements-security.txt`; they are not
runtime dependencies.

## 4. Files created

```
SECURITY.md                              coordinated disclosure + control summary
.bandit                                  SAST scan policy and exclusions
.github/dependabot.yml                    pip/npm/Actions/Docker update PRs
.github/workflows/security-scan.yml       SAST/SCA/secrets + Trivy in CI
requirements-security.txt                 scanner dependencies (not runtime)
scripts/security_scan.py                  one-command local security gate
backend/core/config_validation.py         fail-closed startup security rules
backend/core/upload_validation.py         content and filename validation
backend/core/csv_safety.py                spreadsheet-formula neutralisation
backend/api/v1/downloads.py               sanitised CSV download responses
backend/integrations/hadoop/hadoop_command.py  read-only Hadoop CLI adapter (keeps services process-free)
backend/core/config.py                   added StagingConfig
docs/security/threat_model.md             STRIDE model, assets, trust boundaries
docs/security/secure_development.md       secure-coding standard and review checklist
docs/security/supply_chain.md             scan gates, suppressions, finding SLAs
docs/security/secrets_management.md       inventory, rotation, revocation, access review
docs/security/incident_response.md        severity, roles, evidence, playbooks
tests/security/test_config_validation.py  startup rule tests
tests/security/test_upload_content.py     malicious upload rejection tests
tests/security/test_csv_injection.py      formula-neutralisation regression tests
tests/security/test_security_gates.py     workflow/tool/dependabot guardrails
```

## 5. Files modified

| File | Change |
| --- | --- |
| `backend/app/factory.py` | Enforces config validation, tightened CSP, validated request IDs, `X-Request-Id` in CORS allow-headers |
| `backend/app/extensions.py` | Wildcard CORS is ignored even if runtime config is changed |
| `backend/services/dataset_service.py` | Sanitises filenames and validates uploaded bytes |
| `backend/api/v1/routes/datasets.py` | Cleaned downloads stream through the sanitiser |
| `backend/api/v1/routes/jobs.py` | Job output downloads stream through the sanitiser |
| `backend/services/report_service.py` | Report CSV exports neutralise formula cells |
| `backend/services/lineage_service.py` | Lineage CSV exports neutralise formula cells |
| `backend/core/database.py` | SQL identifiers allow-listed before interpolation |
| `backend/services/anomaly_service.py` | SHA-1 cache key marked `usedforsecurity=False` |
| `backend/integrations/hadoop/*.py` | Documented reviewed process-execution suppressions |
| `scripts/generate_sample_data.py`, `scripts/start_production.py` | Documented non-security randomness/bind suppressions |
| `.env.example` | Documents secure production values and scanner tooling |
| `.github/workflows/security-scan.yml` | Replaced 0-byte placeholder with a working pipeline |
| `.github/workflows/build.yml`, `lint.yml`, `tests.yml` | Removed empty placeholder files |
| `docs/engineering/master-checklist.md` | Category 11 status updated with evidence and residual gaps |
| `docs/engineering/roadmap.md` | M2 marked complete and gate restated |
| `tests/security/test_security.py` | Added CORS allow-header assertion |

## 6. Verification

### Automated tests

```
python -m pytest -q
521 passed, 15 skipped, 4 warnings in 259.86s
```

The 15 skips are environment-gated PostgreSQL integration/migration tests
(`TEST_POSTGRES_URL` unset) plus the Hadoop cluster execution test. The working
tree also contains database and migration work beyond the M2 scope; the gate
confirms M2 did not break it. The four warnings are pre-existing
`datetime.utcnow()` deprecations in tests.

### Security gates

```
python scripts/security_scan.py
[OK] SAST (bandit): no findings
[OK] SCA (pip-audit): no findings
[OK] Secrets (detect-secrets): no findings
Security scan passed.
```

Bandit started with 24 items. One real issue was fixed (SHA-1 in a cache key);
the remaining reviewed items are narrow `# nosec <ID>` suppressions with a reason
and are listed in `docs/security/supply_chain.md`.

A later scan picked up the database/migration work that landed in the same
working tree. Each new finding was inspected before suppression: the migration
source reader's two `assert` statements were replaced with explicit
`RuntimeError` checks (`B101` fixed, not suppressed), SQL identifier sites were
confirmed to pass through `identifier()` or a constant table name, and
best-effort cleanup paths were confirmed not to mask the original error. Dummy
credentials in PostgreSQL/backup tests and the CI-local service were marked
`# pragma: allowlist secret` on the exact reviewed lines. `pip-audit` now uses a
60-second socket timeout so a slow advisory lookup fails visibly instead of
hanging the gate.

All three scanners report clean in the final run above.

### Production refusal

`create_app('production')` raises `ConfigurationError` with the default
`SECRET_KEY`; it starts with a random 48-character secret and rate limiting
enabled. Development logs the same findings as warnings.

### Live malicious-request matrix (restarted backend)

| Request | Result |
| --- | --- |
| Binary payload named `binary.csv` (NUL bytes) | **400** |
| HTML/script body named `page.csv` | **400** |
| Folder traversal / unsafe filename | rejected by the filename sanitiser (unit + API tests) |
| Formula CSV `=1+1` stored, then downloaded | stored file keeps `=1+1`; download contains `'=1+1` |
| `X-Request-Id: railguard-test-1234` | echoed unchanged |
| `X-Request-Id: bad id <script>` | replaced with a generated 32-hex ID |
| CSP inspection | no `cdn.jsdelivr.net`; includes `object-src 'none'` |
| CORS inspection | no wildcard origin; `X-Request-Id` allowed |

### Service and build checks

| Check | Result |
| --- | --- |
| `http://127.0.0.1:5000/health` | 200 |
| `http://127.0.0.1:5000/ready` | 200 |
| `http://127.0.0.1:5000/api/v1/system/status` | 200 |
| `http://127.0.0.1:3000/` | 200 |
| `http://127.0.0.1:3000/api/v1/system/status` (Vite proxy) | 200 |
| `npm run build` | success (chunk-size warning only) |

The verification dataset and job created for the formula test were deleted;
saved state was left clean.

## 7. Residual risks (tracked, not hidden)

| Risk | Severity | Owner milestone |
| --- | --- | --- |
| No authentication, authorization, CSRF or session model | High | M3 |
| DAST not run automatically | Medium | M9 (needs a running authenticated target) |
| No malware/AV scan on uploads | Low | Accepted: no executable upload path, content signatures rejected |
| CSP still allows `'unsafe-inline'` in legacy Jinja screens | Medium | M8 |
| No license scanning | Low | Conditional; revisit if distribution model changes |
| Secrets are environment variables, rotation is manual | Medium | Accepted for single-host; revisit with a secret manager |
| No actor attribution in audit logs | High | M3/M6 |
| Dependency ranges are not locked into a reproducible release file | Medium | M5 |
| `pip-audit` reflects the advisory database at run time | Low | Weekly scheduled CI run |
| Container scan only runs in CI | Low | Local runs need Docker; documented |

## 8. Exit criteria

- [x] Security scans run for real and fail on findings/missing tools.
- [x] Production/staging refuse unsafe configuration.
- [x] Malicious uploads and formula-injection downloads are rejected/neutralised.
- [x] Security policy, threat model, incident response and secrets procedures exist.
- [x] Full test suite passes and the frontend builds.
- [x] Live service verification passes after restart.
- [x] Residual risks are documented with owners.

## 9. Next milestone

**M3 — Authentication & Authorization (Category 05):** users, password hashing,
sessions, CSRF, roles (`admin`, `analyst`, `viewer`), route guards, actor
attribution in audit logs, and login UI. M3 closes the anonymous-access blocker
that limits the value of every network-level control added in M2.
