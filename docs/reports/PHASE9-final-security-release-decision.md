# RailGuard Phase 9 — Final Security and Release Decision

- Date: 2026-12-15 (host timezone Asia/Calcutta)
- Baseline: `02f6412eb5fa257e07788dd155b67fddb9c2bada`
- Branch: `main`, tracking `origin/main`
- Status: **BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**
- Release gate: **RED — 47 HIGH findings remain**
- Real staging deployment: **NOT EXECUTED**
- Staging acceptance: **NOT CLAIMED**
- Production readiness: **NOT CLAIMED**

No credential, DNS, cloud, production database or repository-setting action was taken.
No vulnerability finding was suppressed, ignored or reclassified.

## 1. Baseline and repository state

- `main` matched `origin/main` at Phase 9 start.
- Working tree was clean.
- Phase 8 preflight commit `3d464a29ecc85d86ff636e4c3b609033d8db998a` is an ancestor.
- Phase 8 report commit `02f6412eb5fa257e07788dd155b67fddb9c2bada` is an ancestor.
- No reset, rebase, amend, force-push or `git add .` was used.
- Frontend visual/layout files remained unchanged.

## 2. Fresh final vulnerability scan

Trivy 0.77.0 refreshed its vulnerability DB and scanned the exact Phase 7 image:

- image tag: `railguard-phase7-backend:release`
- image manifest: `sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815`
- repository digest: `railguard-phase7-backend@sha256:f81572f1501e8a0219a5f086e7018f18b03e72ea856ddd78c60e7bd1c923a815`
- image size: 528946461 bytes
- runtime user: appuser uid/gid 10001

| Severity | Previous | Fresh Phase 9 | Change |
| --- | ---: | ---: | ---: |
| CRITICAL | 0 | 0 | 0 |
| HIGH | 47 | 47 | 0 |
| MEDIUM | 70 | 70 | 0 |
| LOW | 72 | 72 | 0 |
| UNKNOWN | 16 | 16 | 0 |
| Image secrets | 0 | 0 | 0 |

Fresh and prior exact finding sets matched: 205 common findings, 0 added, 0 removed.

## 3. Vulnerability disposition

### 3.1 Fixable finding category

The only language-package findings with fixed versions were for pip metadata:

- CVE-2025-8869 fixed 25.3
- CVE-2026-13346 fixed 26.2.0
- CVE-2026-3219/CVE-2026-6357 fixed 26.1
- CVE-2026-8643 fixed 26.1.2
- CVE-2026-1703 fixed 26.0

Disposition: pip is not present in `/opt/venv/bin/pip` or the application virtualenv;
it is a metadata residue in the base Python layer. The runtime application imports
Flask, pandas, psycopg and Waitress from `/opt/venv`; no pip executable or build
workflow is retained in runtime. No speculative pip upgrade was added to application
requirements.

### 3.2 Upstream-Unfixed Debian groups

- util-linux/mount/blkid/login/bsdutils findings include
  CVE-2026-76642, CVE-2026-78408, CVE-2026-78409 and CVE-2026-78410.
- libc-bin/libc6 findings include historical glibc CVEs and new 2026 entries;
  some package fixes already exist and were applied, while others have no fixed
  version in the current Debian result set.
- libsqlite3-0 has 16 findings across CVE-2021-45346, CVE-2025-70873 and
  2026 SQLite CVEs, with no fixed version in the current scan.
- ncurses/libtinfo/ncurses-bin findings include CVE-2025-69720 and CVE-2025-6141.
- systemd/udev findings include CVE-2026-16742 and historical low-severity entries.
- Perl-base has CVE-2026-9538 plus 2026 medium findings and no fixed version.
- GCC 14/libgcc/libgomp/libstdc++ findings have no fixed version in the result set.
- tar has 2026 TOCTOU/hidden-file findings with no fixed version.
- PAM packages have CVE-2026-54411/CVE-2026-137898 without fixed versions.
- OpenSSL remains with CVE-2026-95690/CVE-2026-121481 with no fixed version in
  the current result set.
- libseccomp2 and liblzma5 use TEMP/UNKNOWN IDs with no vendor-fixed disposition.

No safe package-level upgrade was identified that reduces the totals without a
broader base/distribution or package compatibility change. No base switch was made.

### 3.3 Runtime relevance

Mitigations present:

- uid/gid 10001, non-root process;
- read-only root filesystem;
- all Linux capabilities dropped;
- no-new-privileges;
- no shell/build tools/JDK/Hadoop runtime in final image;
- loopback backend publication with nginx edge;
- Waitress instead of Flask development server;
- host allow-list and right-most trusted proxy limiter key;
- JWT signature, issuer, audience and expiry verification;
- server-side allow-list and tenant ownership enforcement;
- no service-role key use;
- no token/credential value logging.

These mitigations do not reclassify or suppress a Trivy finding.

## 4. Independent security review

### 4.1 Authentication and authorization

- `/api/v1` routes require Supabase access tokens unless testing/development bypass.
- Tokens are verified against JWKS with issuer/audience/expiry checks.
- Roles come from server-side allow-lists, never token role claims.
- Dataset access is scoped to owner identity; admins may use explicit audited
  overrides; legacy unowned data requires review.

Review artifacts: `tests/security/test_auth.py`, `test_tenant_isolation.py`,
`test_edge_hardening.py`, `test_config_validation.py` and `test_api_hardening.py`.

### 4.2 Container and network

- Dockerfile and Compose remain read-only/non-root/drop-cap/no-new-privileges.
- Backend port is loopback-only in Compose.
- Health/readiness/liveness endpoints and Waitress startup were verified.
- Public metrics path remains denied by nginx.

### 4.3 Sensitive logging

- Secret and service-role key words were not found in application log statements.
- Security scan and detect-secrets are clean.

## 5. Release gate verification

Passing scenario: synthetic report with 0 CRITICAL/0 HIGH exits 0.
Failing scenario: the Phase 9 Trivy report exits 1 for 47 HIGH findings.

| Gate | Result |
| --- | --- |
| CRITICAL threshold <= 0 | passes (0) |
| HIGH threshold <= 0 | **fails** (47) |
| MEDIUM/LOW/UNKNOWN | visible, not suppressible |
| Suppression rules | none |
| Evidence | JSON/SARIF/SBOM/digest artifacts in workflows |
| Scanner/action pin | Trivy 0.77.0 / trivy-action 0.28.0 |

## 6. Test evidence

| Check | Result |
| --- | --- |
| Independent auth/tenant/edge/API review | 121 passed |
| Security suite | 204 passed in 24.26s |
| Release gate/preflight/container tests | 24 passed in 5.21s |
| SQLite full suite | 598 passed, 22 skipped, 4 warnings in 241.15s |
| Disposable PostgreSQL full suite | 618 passed, 2 skipped, 4 warnings in 264.55s |
| Migration apply/verify | migration 0001 applied and verified |
| Bandit/pip-audit/detect-secrets | clean |
| Frontend build | exit 0 |
| Frontend type-check | exit 0 |
| Production npm audit | 0 vulnerabilities |
| Workflow YAML | both workflow files parsed |
| Docker Compose config | exit 0 |
| Container rehearsal | healthy; health/ready/live/root/auth checks passed |
| `git diff --check` | exit 0 |
| Frontend visual/layout | unchanged |

PostgreSQL skips:

- backup symlink test: symlinks unavailable;
- HDFS/YARN test: daemons unavailable.

Disposable PostgreSQL container `railguard-phase9-pg16`, volume
`railguard-phase9-pg16-data` and port 55442 were removed. Existing port 5432 and
pre-existing PostgreSQL service remained untouched.

A server restart interrupted the Docker Desktop backend while work was in progress;
it was restarted, the existing disposable container was safely resumed, migration
and PostgreSQL suite completed, and the resource was removed.

## 7. SBOM and image evidence

- CycloneDX SBOM: `118` components
- SPDX SBOM: `119` packages
- SPDX format: 2.3
- image secret findings: 0
- phase 9 SBOMs generated successfully

## 8. External prerequisites

No real staging acceptance evidence exists because the following remain missing:

- staging Supabase URL/JWKS/issuer/audience;
- public anon key and allow-listed staging identities;
- staging PostgreSQL endpoint/TLS and separate runtime/migration roles;
- backup/PITR policy and verified restore drill;
- staging hostname/TLS termination;
- deployment platform and explicit authorization;
- CI staging secrets and required-check/branch-policy readiness;
- real staging browser/API smoke and independent acceptance sign-off.

## 9. Readiness and recommendation

Local code/container/security readiness: approximately **99%**.
Local release gate: **NOT GREEN**.
Real staging acceptance readiness: **blocked**.

This repository is not ready to claim staging acceptance. The defensible release
decision is to hold promotion until remaining upstream fixes or an independently
approved release-risk exception is available, and until the external staging
acceptance inputs are supplied.

## 10. Publication record

| Milestone | Commit | Status |
| --- | --- | --- |
| Phase 9 evidence report | committed in this publication | staged and verified for publication |

No incomplete or failed work is published.

## 11. Final verdict

**BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**

The local security gate remains red only because 47 upstream/unfixed or no-fixed-
package HIGH findings remain. No staging or production readiness claim is made.
