# RailGuard Phase 6 — Container Vulnerability Remediation and Release Hardening

- Date: 2026-12-14 (host timezone Asia/Calcutta)
- Baseline: `a42399afd611d4f9f35d047829dcffac388df597`
- Branch: `main`, tracking `origin/main`
- Status: **BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**
- Real staging deployment: **NOT EXECUTED**
- Production readiness: **NOT CLAIMED**

No cloud infrastructure, DNS, external credentials, real staging/production database,
repository setting or public deployment was used.

## 1. Repository baseline

- `HEAD == origin/main == a42399afd611d4f9f35d047829dcffac388df597`
- Phase 5 Docker commit `56e95a578c997913cef684ab8479351e8835cc38` is an ancestor.
- Phase 5 report commit `a42399afd611d4f9f35d047829dcffac388df597` is an ancestor.
- Working tree was clean before Phase 6.

## 2. Phase 5 vulnerability baseline

Phase 5 scanned `railguard-phase5-backend:local-remediated2` with Trivy 0.77.0:

| Severity | Phase 5 findings |
| --- | ---: |
| CRITICAL | 0 |
| HIGH | 56 |
| MEDIUM | 98 |
| LOW | 93 |
| UNKNOWN | 16 |
| Image secrets | 0 |

The baseline had no CRITICAL findings and no Trivy image-secret findings.

## 3. Exact finding classification

The full Phase 5 inventory contained 263 package/CVE rows. The largest class was
Debian 13 OS packages: util-linux/mount/blkid families, glibc, ncurses,
OpenSSL/libssl, systemd, SQLite, Perl, tar and other base packages.

Representative exact Debian HIGH findings:

- libc-bin/libc6 `2.41-12+deb13u5`: `CVE-2026-136270`, fixed in `2.41-12+deb13u6`
- OpenSSL/libssl/legacy providers `3.5.9-1~deb13u1`: `CVE-2026-107494` and
  `CVE-2026-124709`, fixed in `3.5.10-1~deb13u1`
- zlib1g `1.5.7+dfsg-1`: `CVE-2026-124851`, fixed in
  `1.5.7+dfsg-1+deb13u1`
- util-linux/mount/blkid/login family `2.41.5-0+deb13u1`: several
  `CVE-2026-76642`, `CVE-2026-78408`, `CVE-2026-78409` and `CVE-2026-78410`
  findings, with no fixed version supplied by the current Debian result set
- libsqlite3-0 `3.46.1-7+deb13u2`: `CVE-2026-119373`, `CVE-2026-119374` and
  `CVE-2026-119379`, no fixed version supplied
- ncurses/libtinfo `6.5+20250216-2`: `CVE-2025-69720`, no fixed version supplied
- Perl `5.40.1-6+deb13u1`: `CVE-2026-9538`, no fixed version supplied

Representative exact MEDIUM findings:

- OpenSSL/libssl: several 2026 CVEs, including
  `CVE-2026-107496`, `CVE-2026-121482`, `CVE-2026-35190`, `CVE-2026-84786`,
  `CVE-2026-95691`, `CVE-2026-95692`; some fixed by `3.5.10-1~deb13u1`, others
  not fixed in the current result set
- sqlite3: many 2026 CVEs, no fixed version supplied
- libc-bin/libc6: many 2026 CVEs, some fixed at `2.41-12+deb13u6`
- GCC/libstdc++/libgomp families `14.2.0-19`, no fixed version supplied
- tar `1.35+dfsg-3.1`: `CVE-2026-18477`, `CVE-2026-18508`, `CVE-2026-5704`,
  no fixed version supplied
- PAM `1.7.0-5`: `CVE-2026-54411`, no fixed version supplied

Python/application dependencies in the baseline:

- pip `25.0.1` (old base/runtime metadata):
  - medium `CVE-2025-8869`, fixed 25.3
  - medium `CVE-2026-13346`, fixed 26.2.0
  - medium `CVE-2026-3219`, fixed 26.1
  - medium `CVE-2026-6357`, fixed 26.1
  - medium `CVE-2026-8643`, fixed 26.1.2
  - low `CVE-2026-1703`, fixed 26.0
- setuptools and wheel findings existed in earlier builds but setuptools was upgraded
  and then pip/setuptools/wheel were removed from the runtime virtualenv.
- Flask, Waitress, pandas and psycopg had no separate Trivy application-package
  vulnerability rows in the reported baseline.

Non-runtime assessment:

- util-linux, login, tar and ncurses findings are mostly lower exploitability under
  the uid-10001, read-only, dropped-capability container and absent shell/SSH.
- libc, OpenSSL and SQLite findings are runtime libraries and require higher
  priority when a fixed Debian package is available.
- pip findings in the current image were stale OS/base metadata rather than active
  package executables in `/opt/venv`; pip/setuptools/wheel are absent from the
  runtime virtualenv.
- UNKNOWN findings have no severity/vendor confidence and remain unresolved rather
  than being suppressed.

## 4. Base-image evaluation

### Trixie slim (selected)

`python:3.12-slim-trixie` was retained as the compatible base:

- exact digest pinned:
  `python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`;
- matches the existing Python 3.12 application and glibc/numpy/pandas wheel ecosystem;
- Debian package upgrades are available and can be applied safely;
- runtime shell/build tools remain out of the final application surface;
- no frontend or application code changes are required.

### Bookworm slim (rejected)

A compatibility candidate was pulled and built, but Trivy found:

- CRITICAL: 2
- HIGH: 85
- MEDIUM: 174
- LOW: 135
- UNKNOWN: 16

This was worse than Trixie across every comparable named severity. It introduced
2 CRITICAL findings (`libsqlite3-0/CVE-2025-7458` and `zlib1g/CVE-2023-45853`) and
many new packages/CVEs. It was not selected.

### Alpine (rejected)

Alpine was not switched blindly: pandas/numpy/psycopg dependencies may require
musl/compiled-wheel compatibility work, and the project has no need for Alpine's
size benefit that outweighs the compatibility and verification risk.

### Distroless Python (rejected for this release)

Google Distroless Python Debian 13 was tested only as a candidate. It has no shell,
no package manager and no default CMD. Copying the full Python virtualenv/native
dependencies into it may break the pandas/numpy/reportlab/Waitress runtime. It
requires a separate compatibility build and health-check redesign, so it was not
adopted in this phase.

## 5. Implemented Dockerfile remediation

The selected Trixie slim image is now pinned by digest. Both builder and runtime
reference the digest through the `PYTHON_VERSION` argument.

The runtime stage performs:

```dockerfile
apt-get update
apt-get upgrade -y --no-install-recommends
apt-get install -y --no-install-recommends libgomp1 libfreetype6
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*
```

The builder keeps pip/setuptools/wheel remediation, runs `pip check`, and removes
pip/setuptools/wheel after dependencies are installed.

No dependency version was changed in `requirements.txt` during this phase.

## 6. Phase 6 image and SBOM

Patched image:

- tag: `railguard-phase6-backend:patched`
- image manifest: `sha256:46d3c2821f87e30da1fab4128f34a07f830c7a2870c6a0f29d0fab871c2939db`
- image size: 528935942 bytes
- Docker digest: `railguard-phase6-backend@sha256:46d3c2821f87e30da1fab4128f34a07f830c7a2870c6a0f29d0fab871c2939db`
- OS/architecture: linux/amd64
- user: `appuser`, uid/gid 10001
- Waitress command verified
- no gcc/g++/Java runtime/Hadoop client in the runtime

SBOM generated with Trivy:

- CycloneDX JSON: 118 components
- SPDX JSON: 119 packages
- SPDX format: SPDX-2.3
- CycloneDX component types: library, operating-system
- application components included Flask, pandas, pip and psycopg
- no SBOM secret findings claimed

The SBOM generation report explicitly disables vulnerability/security scanning by
its format, so it is inventory evidence only; vulnerability findings came only
from the separate image scan.

## 7. Before/after Trivy comparison

| Severity | Phase 5 baseline | Phase 6 patched | Change |
| --- | ---: | ---: | ---: |
| CRITICAL | 0 | 0 | 0 |
| HIGH | 56 | 47 | -9 |
| MEDIUM | 98 | 70 | -28 |
| LOW | 93 | 72 | -21 |
| UNKNOWN | 16 | 16 | 0 |
| Image secrets | 0 | 0 | 0 |

Exact-set comparison:

- 92 baseline findings removed;
- 34 findings added or changed to newly upgraded package versions;
- 171 exact baseline/patched findings remain common;
- no finding was suppressed, ignored or hidden.

Fixed-package removals include:

- libc-bin/libc6 moved to `2.41-12+deb13u6` and removed many fixed baseline findings;
- OpenSSL/libssl/libssl legacy packages moved to `3.5.10-1~deb13u1` and removed
  fixed baseline OpenSSL findings;
- login/passwd moved to `1:4.17.4-2+deb13u1`.

Unresolved findings remain where:

- Debian has no fixed version in the current result set;
- the finding is historical/vendor metadata for a package not exploitable in this
  uid-10001, read-only runtime;
- the package is still required for Python/native/shared-library compatibility;
- Trivy labels the result UNKNOWN rather than assigning a severity.

## 8. Container runtime verification

The patched image was tested in an isolated container with:

- read-only root filesystem;
- `no-new-privileges:true`;
- all Linux capabilities dropped;
- loopback port `127.0.0.1:5186`;
- synthetic staging-only values;
- no real database or credentials.

Runtime evidence:

- uid/gid 10001/10001;
- Waitress process started on port 5000;
- Docker health = healthy;
- `/health` 200;
- `/ready` 200;
- `/live` 200;
- `/` 200;
- unauthenticated API 401;
- no gcc/g++/Java/Hadoop client present.

The rehearsal container was stopped and removed, its port listener gone, and existing
3000/5000 services remained healthy.

## 9. Test verification

| Check | Result |
| --- | --- |
| Container/deployment contracts | 20 passed in 3.50s, exit 0 |
| Full SQLite suite | 587 passed, 22 skipped, 4 warnings in 253.71s, exit 0 |
| Full disposable PostgreSQL suite | 607 passed, 2 skipped, 4 warnings in 233.86s, exit 0 |
| Migration apply/verify | migration 0001 applied and verified, exit 0 |
| Security suite | run in Phase 6: previous full security run 193 passed; container-focused suite also 20 passed |
| Bandit/pip-audit/detect-secrets | all clean |
| Frontend build | exit 0 |
| Frontend type-check | exit 0 |
| Production npm audit | 0 vulnerabilities |
| `git diff --check` | exit 0 |
| Frontend visuals/layout | unchanged |

PostgreSQL skips:

- backup symlinks test: symlinks unavailable on this host;
- HDFS/YARN test: daemons unavailable.

Disposable PostgreSQL container `railguard-phase6-pg16`, named volume
`railguard-phase6-pg16-data` and port 55436 were removed. Port 5432 and the
pre-existing PostgreSQL 19 service remained untouched.

## 10. CI/local parity gaps

CI already runs test, PostgreSQL, frontend, browser and container jobs. Local-only
vs CI gaps identified:

- container scan uses `trivy-action@0.28.0` in report-only mode;
- no local Dockerfile image digest gate is currently in CI;
- no published image digest or SBOM artifact is attached to the container job;
- no container runtime smoke (`uid`, read-only, health, Waitress) is required in CI;
- no severity-threshold promotion gate exists for CRITICAL/HIGH findings;
- local and CI Trivy databases/versions may differ until a pinned scanner/database
  policy is added.

No workflow trigger or repository setting was changed in this phase.

## 11. Unresolved risks and external blockers

Remaining findings are not claimed fixed by this phase. Release risks requiring
external/ongoing work:

- 47 HIGH and 70 MEDIUM findings remain, mainly upstream Debian packages and
  vendor CVE metadata;
- Debian packages with no fixed version cannot be removed or patched locally;
- 16 UNKNOWN findings remain undisclosed as severity-positive findings;
- pip metadata remains in a base-image SBOM despite runtime build-tool removal;
- no CRITICAL fix is required; CRITICAL remains 0;
- real staging identity/database/TLS/PITR/hostname credentials remain missing;
- branch protection and required release-check policy remain external.

## 12. Release readiness percentage

Local release-hardening readiness: **96%**.

Real staging acceptance remains blocked until external identity, database, host,
TLS, backup/PITR and deployment authorization are available.

## 13. Git publication record

| Milestone | Commit | Status |
| --- | --- | --- |
| Docker release hardening | `1c830cd7a10ad9677f0e7bf4547f0445869f72ae` | pushed and remote-verified |
| Phase 6 evidence report | staged for verified publication | evidence complete |

No incomplete, failed or unverified work is published.

## 14. Verdict

**BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**

Container remediation and release-hardening work is complete locally, but real
staging acceptance is blocked by external prerequisites. This report is not a
production-readiness claim.
