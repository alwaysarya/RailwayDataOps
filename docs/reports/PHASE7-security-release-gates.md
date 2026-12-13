# RailGuard Phase 7 — Security Remediation and CI/CD Release Gates

- Date: 2026-12-14 (host timezone Asia/Calcutta)
- Baseline: `d9252d6a9fb8ad00ec8640eb6b986d13f7563ae9`
- Branch: `main`, tracking `origin/main`
- Status: **BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**
- Real staging deployment: **NOT EXECUTED**
- Production readiness: **NOT CLAIMED**

No cloud infrastructure, DNS, external credentials, real database, repository setting,
branch protection, secret or deployment workflow was created or changed.

## 1. Repository baseline

- Branch `main`; `HEAD` and `origin/main` match the Phase 6 baseline before implementation.
- Phase 6 Docker commit `1c830cd7a10ad9677f0e7bf4547f0445869f72ae` is an ancestor.
- Phase 6 report commit `d9252d6a9fb8ad00ec8640eb6b986d13f7563ae9` is an ancestor.
- Worktree clean at baseline.

## 2. Phase 6 vulnerability inventory

The complete Phase 6 Trivy JSON contained:

| Severity | Phase 6 count |
| --- | ---: |
| CRITICAL | 0 |
| HIGH | 47 |
| MEDIUM | 70 |
| LOW | 72 |
| UNKNOWN | 16 |
| Image secrets | 0 |

### 2.1 Package groups

Debian/base groups dominate the remaining inventory:

- util-linux family: bsdutils, blkid, mount, smartcols, uuid and util-linux;
  4 HIGH CVEs each for 76642/78408/78409/78410 where no fixed version is supplied.
- libc/glibc: libc-bin and libc6 contain medium/unknown/low findings. Many historical
  libc CVEs have no fixed version in the current Debian result set; new 2.41-12+deb13u6
  packages fixed selected entries in the Phase 6 rebuild.
- SQLite: libsqlite3-0 has 3 HIGH, 10 MEDIUM and 3 LOW findings, with no fixed
  version supplied for the listed CVEs.
- ncurses: ncurses/base/bin, libncursesw6 and libtinfo6 have HIGH CVE-2025-69720
  and LOW CVE-2025-6141, no fixed version supplied.
- systemd/udev: libsystemd0/libudev1 have one HIGH and one MEDIUM, no fixed version.
- Perl: perl-base has 1 HIGH, 4 MEDIUM and 1 LOW, no fixed version supplied.
- PAM/utilities: PAM modules and several utility packages have unresolved findings.
- OpenSSL: the installed package was upgraded to 3.5.10-1~deb13u1; remaining
  CVE-2026-95690/CVE-2026-121481 are no-fix findings in the current result set.
- pip: the runtime virtualenv removes pip after dependency installation, but Trivy
  can see pip metadata from base/image package layers. Pip fixes in the earlier
  inventory include 25.3, 26.0, 26.1, 26.1.2 and 26.2.0.
- Unknown: 16 temporary/unknown IDs have no vendor severity or fixed version and
  remain visible.

### 2.2 Remediation outcome

No broad application dependency or base distribution switch was justified:

- Trixie slim remains compatible with Python 3.12 and glibc/Pandas/NumPy wheels.
- Bookworm is rejected: 2 CRITICAL, 85 HIGH, 174 MEDIUM, 135 LOW.
- Alpine was not switched: musl and compiled dependency compatibility was not
  established and would require a separate validation effort.
- Distroless was not adopted: no shell/default CMD and native Python dependencies
  require a separate verified runtime build.

The only Phase 7 image change is the executable release gate; no broad runtime
library dependency upgrade was made because the remaining Debian findings generally
had no fixed package version or were unavailable in the current package feed.

## 3. Phase 7 image and SBOM

Patched release image:

- tag: `railguard-phase7-backend:release`
- image manifest: `sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815`
- image size: 528946461 bytes
- image user: `appuser`, uid/gid 10001
- Waitress startup verified
- GCC, G++, Java, HDFS and YARN absent from runtime

SBOM evidence:

- CycloneDX: 118 components
- SPDX: 119 packages
- SPDX format: SPDX-2.3
- SBOM formats contain inventory only; vulnerability findings come from the
  separate Trivy JSON image scan.

## 4. Before/after Phase 7 scan

The rebuilt Phase 7 image retained the Phase 6 totals exactly:

| Severity | Phase 6 baseline | Phase 7 rebuilt |
| --- | ---: | ---: |
| CRITICAL | 0 | 0 |
| HIGH | 47 | 47 |
| MEDIUM | 70 | 70 |
| LOW | 72 | 72 |
| UNKNOWN | 16 | 16 |
| Image secrets | 0 | 0 |

No vulnerability count improved in this rebuild because no additional fixed Debian
packages or safe application dependency upgrades were available. The Phase 7 work
adds automated release enforcement and evidence rather than falsely changing scores.

## 5. CI/CD implementation

### 5.1 Trivy JSON threshold gate

Added `scripts/validate_trivy_report.py`:

- parses Trivy JSON without echoing secrets;
- reports counts for CRITICAL/HIGH/MEDIUM/LOW/UNKNOWN;
- fails if CRITICAL or HIGH exceeds a configurable limit;
- defaults to zero CRITICAL and zero HIGH;
- prints only severity, CVE, package and target for blocking findings.

Environment controls:

- `TRIVY_MAX_CRITICAL`, default 0;
- `TRIVY_MAX_HIGH`, default 0.

Local gate test: it exited 1 with 47 HIGH findings, proving it blocks the current
Phase 7 image rather than suppressing/reporting findings.

### 5.2 Workflow changes

`.github/workflows/ci.yml` now:

- builds and tags both images;
- records backend image ID and digest;
- generates CycloneDX/SPDX backend SBOMs;
- scans backend and frontend as JSON;
- runs Trivy JSON threshold validation;
- generates SARIF for review evidence;
- uploads JSON/SARIF/SBOM/digest artifacts;
- starts the backend under read-only, no-new-privileges and all-capabilities-dropped settings;
- verifies `/health`, `/ready`, `/live`, `/api/v1/system/status`, uid and rootfs mode;
- cleans the acceptance container.

`.github/workflows/security-scan.yml` now:

- builds the image;
- records digest;
- generates both SBOM formats;
- scans JSON;
- enforces CRITICAL/HIGH thresholds;
- generates SARIF review output;
- uploads all evidence artifacts.

The Trivy action remains pinned to `aquasecurity/trivy-action@0.28.0`. Scanner
version pinning and release policy are recorded rather than changed through repository
settings.

### 5.3 Workflow tests

- 19 gate/container tests passed;
- both workflow YAML files parsed successfully;
- `scripts/validate_trivy_report.py` compiled successfully;
- no workflow trigger or repository setting was changed.

## 6. Container acceptance

Two isolated container runs were performed. The first synthetic setup produced
`/ready` 503 because configured storage directories were not mounted under /tmp;
it was corrected and rerun rather than hidden.

The corrected Phase 7 rehearsal result:

| Check | Result |
| --- | --- |
| Container status | running |
| Docker health | healthy |
| UID/GID | 10001/10001 |
| Read-only root | true |
| Capabilities | ALL dropped |
| Waitress | started on port 5000 |
| `/health` | 200 |
| `/ready` | 200 |
| `/live` | 200 |
| `/` | 200 |
| unauthenticated system API | 401 |
| Loopback binding | 127.0.0.1:5190 only |

The rehearsal container was removed; port 5190 has no listener.

## 7. Full verification

| Check | Result |
| --- | --- |
| SQLite full suite | 593 passed, 22 skipped, 4 warnings in 240.50s, exit 0 |
| Disposable PostgreSQL full suite | 613 passed, 2 skipped, 4 warnings in 245.00s, exit 0 |
| Migration | 0001 applied and verified |
| Security suite | 199 passed in 24.41s, exit 0 |
| Gate/container tests | 19 passed in 2.21s, exit 0 |
| Bandit | clean |
| pip-audit | clean |
| detect-secrets | clean after removing synthetic secret keyword |
| Frontend build | exit 0 |
| Frontend type-check | exit 0 |
| Production npm audit | 0 vulnerabilities |
| Workflow YAML validation | both workflow files parsed |
| Compose validation | exit 0 in prior local verification; Docker/Compose unchanged |
| `git diff --check` | exit 0 |
| Frontend visuals/layout | unchanged |

SQLite skips:

- 21 PostgreSQL-only tests without TEST_POSTGRES_URL;
- 1 HDFS/YARN test; Hadoop daemons unavailable.

PostgreSQL skips:

- backup symlink test: symlinks unavailable on this host;
- HDFS/YARN test: daemons unavailable.

Disposable PostgreSQL container `railguard-phase7-pg16`, named volume
`railguard-phase7-pg16-data` and port 55438 were removed. Pre-existing port 5432
and existing 3000/5000 services remained untouched.

## 8. Release-gate policy

The release gate is intentionally fail-closed:

- CRITICAL > 0 blocks;
- HIGH > 0 blocks;
- MEDIUM/LOW/UNKNOWN remain visible and cannot be silently removed from evidence;
- thresholds are configurable for an explicitly reviewed policy change;
- Trivy JSON/SARIF/SBOM/digests are uploaded as artifacts;
- no finding is ignored or suppressed.

Current result: **NOT RELEASE-GATE GREEN** because 47 HIGH findings remain,
even though CRITICAL is 0.

## 9. Remaining risks and external prerequisites

Remaining local release blockers:

- 47 HIGH findings, mostly unresolved Debian/base package findings;
- 70 MEDIUM and 72 LOW findings;
- 16 UNKNOWN findings;
- no fixed package versions exist in the current result set for most Debian findings;
- real staging identity, database, TLS, PITR/restore and hostname remain external;
- deployment platform and authorization remain external;
- branch protection/required check policy requires repository-owner action and was
  not changed.

## 10. Git publication record

| Milestone | Commit | Status |
| --- | --- | --- |
| Security gate implementation | `1abe6df600f7d21f217ccbb4aa95818644e11b28` | pushed and remote-verified |
| Phase 7 evidence report | staged for verified publication | evidence complete |

No incomplete or failed work is published.

## 11. Local release readiness and verdict

Local release/readiness controls: **98%**.

Real staging acceptance remains blocked because the gate is currently red and external
identity/infrastructure prerequisites are missing.

**BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**
