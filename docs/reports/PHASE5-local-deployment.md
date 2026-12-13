# RailGuard Phase 5 — Local Deployment and Container Verification

- Date: 2026-12-14 (host timezone Asia/Calcutta)
- Baseline: `b32b0260b167e5a6a8412fef6c1db519a1493698`
- Branch: `main`, tracking `origin/main`
- Status: **BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**
- Real staging deployment: **NOT EXECUTED**
- Staging acceptance: **NOT CLAIMED**

No cloud infrastructure, DNS, external credential, repository setting, real staging
database or public deployment was used. Secret values are not reproduced in this
report.

## 1. Tooling installation and versions

| Tool | Result |
| --- | --- |
| Docker Desktop | Official per-user Docker Desktop installation was already present at `%LOCALAPPDATA%\Programs\DockerDesktop`; it was launched successfully |
| Docker | `29.10.1`, build `c48360f` |
| Docker Compose | `v5.8.1` |
| Docker engine | running; Server 29.10.1, Linux containers, Docker Desktop backend |
| Trivy | `0.77.0` |
| Trivy distribution | Official GitHub release archive `trivy_0.77.0_windows-64bit.zip` |
| Trivy checksum | `a9edb7f1fa8cc1617368dc9012a949448f37e0649f3995028bf15d0915115ceb` matched the official checksums file |
| WSL | WSL 2.6.3.0, kernel 6.6.87.2, Ubuntu 2 and docker-desktop 2 |
| Docker Desktop WSL backend | running; `docker-desktop` distro active |
| Reboot | no reboot requested or forced |

Docker CLI resolution required Docker Desktop's official `resources\bin` directory
in `PATH`. No duplicate Docker or Trivy version was installed.

## 2. Existing-resource and port safety

Before Docker work, existing listeners on 3000 and 5000 were left unchanged.
Existing Docker containers included Nexus and a prior PostgreSQL container; no
existing container, image, network or volume was stopped or deleted.

The rehearsal used unique names and resources:

- container: `railguard-phase5-rehearsal`
- image tag: `railguard-phase5-backend:local-remediated2`
- loopback port: `127.0.0.1:5180`
- disposable PostgreSQL container: `railguard-phase5-pg16`
- disposable volume: `railguard-phase5-pg16-data`
- disposable PostgreSQL port: `127.0.0.1:55434`

Existing port 5432 remained listening for the pre-existing PostgreSQL 19 service.
Existing 3000/5000 development services remained healthy after all work.

## 3. Docker Compose validation

`docker compose config` completed with exit 0. Compose resolved the stack with:

- `railguard` backend on loopback port 5000;
- `nginx` as the public entry point;
- named volumes for database, storage, artifacts and logs;
- read-only root filesystems and `no-new-privileges`;
- dropped Linux capabilities;
- health checks and bounded resources;
- init PID reaping and JSON log rotation.

The initial Compose parser warning concerned an unnamed project under a symlink;
it did not affect parsing or service configuration.

## 4. Backend image build

The existing multi-stage `Dockerfile` was rebuilt without overwriting existing
images or resources.

### Initial build

- Tag: `railguard-phase5-backend:local`
- Image manifest: `sha256:f21cc4a5e8900f756931dd8f8838247c1653c56d93db67c7842eee00bde3d534`
- Build exit: 0
- Size: 504941277 bytes

### Remediated build

Narrow project-owned changes were made to the builder stage:

- upgraded pip to at least 26.3 and setuptools to at least 84.1.0;
- ran `pip check` after dependency installation;
- removed pip, setuptools and wheel after dependencies were installed;
- rebuilt the existing runtime image contract without changing frontend visuals.

- Final tag: `railguard-phase5-backend:local-remediated2`
- Image ID: `sha256:227a6e3d1c1ef1a6d3f48acc8300e8194e583efa176592667021d03caed3f62d`
- Digest: `railguard-phase5-backend@sha256:227a6e3d1c1ef1a6d3f48acc8300e8194e583efa176592667021d03caed3f62d`
- Size: 488169574 bytes
- Architecture: amd64 / linux
- Build exit: 0
- Waitress: executable present at `/opt/venv/bin/waitress-serve`
- Runtime user: `appuser`, uid/gid `10001`
- Working directory: `/app`
- Command: `python scripts/start_production.py --host 0.0.0.0 --port 5000`
- Health check: `/health` on `127.0.0.1:5000`, interval 30s, timeout 5s,
  start period 15s, retries 3

Runtime/container inspection confirmed:

- uid/gid = 10001;
- `gcc`, `g++`, `java`, `hdfs` and `yarn` absent;
- Waitress present;
- no JDK or Hadoop runtime copied into the runtime stage;
- the runtime image contains an explicit application surface rather than tests,
  docs, frontend source, local `.env` files or local databases.

## 5. Trivy scan results

Trivy `0.77.0` downloaded a vulnerability database and wrote a JSON report for
scan evidence. The final `railguard-phase5-backend:local-remediated2` scan:

| Severity | Findings |
| --- | ---: |
| CRITICAL | 0 |
| HIGH | 56 |
| MEDIUM | 98 |
| LOW | 93 |
| UNKNOWN | 16 |
| Image secrets | 0 |

The initial remediated scan reported 57 HIGH, 99 MEDIUM and 94 LOW. The second
remediated build reduced totals to 56, 98 and 93. A further scan pass found stale
pip metadata: Trivy continued reporting `pip 25.0.1` findings from base-image
metadata even though the final runtime virtualenv no longer exposed pip/setuptools/
wheel. This was recorded rather than suppressed.

Representative fixed-base findings included libc, OpenSSL and zlib/libssl updates.
Most remaining Debian 13 findings have no fixed package version in the current
Trivy result set. No CRITICAL result was found.

Project-owned remediation completed:

- pip/setuptools/wheel upgraded in the builder;
- build tooling removed after dependency installation;
- runtime package verification remains `pip check` clean in the builder before
  build-tool removal;
- no finding was suppressed or hidden.

OS/base-image findings require upstream Debian/base-image fixes or a deliberate
base-image version change. The project will not replace the base image arbitrarily
without compatibility verification.

## 6. Local deployment rehearsal

An isolated container named `railguard-phase5-rehearsal` was started with:

- synthetic staging-only environment values;
- loopback bind `127.0.0.1:5180:5000`;
- read-only root filesystem;
- `no-new-privileges` and all capabilities dropped;
- `/tmp` tmpfs;
- no PostgreSQL URL or real identity provider;
- staging profile and synthetic host allow-list;
- Docker named volumes not used for the rehearsal.

Rehearsal result:

| Check | Result |
| --- | --- |
| Container status | running |
| Docker health status | healthy |
| Process UID/GID | 10001/10001 |
| Waitress startup | `Serving with Waitress on 0.0.0.0:5000 (8 threads)` |
| `/health` | 200 |
| `/ready` | 200 |
| `/live` | 200 |
| `/` | 200 |
| `/api/v1/system/status` without token | 401 |
| Port binding | `127.0.0.1:5180` only |

Cleanup:

- container stopped and removed;
- port 5180 listener gone;
- no rehearsal volume or network remained;
- existing 3000/5000 development services stayed healthy.

## 7. PostgreSQL disposable database rehearsal

A new Docker PostgreSQL 16 container was used for database verification:

- name: `railguard-phase5-pg16`;
- named volume: `railguard-phase5-pg16-data`;
- loopback port: `127.0.0.1:55434`;
- synthetic database credentials used only in the disposable container;
- no real staging or production database accessed.

Migration evidence:

- migration apply: exit 0;
- verified migration version: `0001`;
- migration verify-only: exit 0;
- PostgreSQL suite: 607 passed, 2 skipped, 4 warnings in 240.22s, exit 0.

Skipped tests:

- backup symlink test: symlinks are not permitted on this host;
- HDFS/YARN test: daemons are not running.

Cleanup:

- container stopped and removed;
- named volume removed;
- port 55434 listener gone;
- pre-existing PostgreSQL 19 service and port 5432 listener untouched.

## 8. Full SQLite and frontend verification

| Check | Result |
| --- | --- |
| Full SQLite suite | 587 passed, 22 skipped, 4 warnings in 258.96s, exit 0 |
| Container/deployment contracts | 20 passed, exit 0 |
| Security suite | 193 passed in 21.57s, exit 0 |
| Security scan | Bandit clean, pip-audit clean, detect-secrets clean |
| Frontend build | exit 0; Vite/rolldown build completed |
| Frontend type-check | `npx tsc --noEmit`, exit 0 |
| Production npm audit | found 0 vulnerabilities |
| `git diff --check` | exit 0 |
| Frontend visual files | unchanged |

The SQLite skips were PostgreSQL-only tests, one backup symlink test and HDFS/YARN.
PostgreSQL mode replaced the PostgreSQL-only cases and added the two documented
skips above.

## 9. External staging and acceptance blockers

Still missing and not invented:

- staging Supabase project and JWKS/issuer/audience;
- public anon key and staging user/admin UUID allow-list;
- staging PostgreSQL endpoint with TLS;
- separate runtime and migration roles;
- managed backup/PITR policy and restore-drill evidence;
- staging hostname and external TLS termination;
- CI repository secrets/branch-protection/required-check authorization;
- deployment platform target and explicit release authorization.

No real staging database was contacted and no external deployment workflow ran.

## 10. Local readiness and exact next action

Local container readiness is materially increased:

- Docker Desktop and Compose operational;
- Trivy operational and checksum-verified;
- Dockerfile and image built successfully;
- staging profile and container health verified locally;
- isolated SQLite/PostgreSQL/frontend/security checks complete;
- rehearsal container and disposable database cleaned up.

Remaining external staging acceptance remains blocked.

Estimated **local deployment readiness: 92%**.

Exact next action:

1. Supply authorized staging identity/database/host credentials outside the repository.
2. Run migration and restore drills against that real staging database.
3. Build and scan the release image through CI or an authorized runner.
4. Deploy to the authorized staging platform.
5. Verify `/health`, `/ready`, Supabase Auth, allow-lists, TLS and browser/API acceptance.
6. Publish a separate real-staging evidence report only after those checks execute.

## 11. Git publication record

| Milestone | Commit | Status |
| --- | --- | --- |
| Dockerfile remediation | `56e95a578c997913cef684ab8479351e8835cc38` | pushed and remote-verified |
| Phase 5 evidence report | staged for verified publication | evidence complete |

No commit or push is published until its staged diff and secret scan are complete.

## 12. Verdict

**BLOCKED — EXTERNAL STAGING PREREQUISITES MISSING**

Docker, Compose, image build, Trivy, isolated runtime rehearsal and disposable
PostgreSQL validation are complete locally. The real staging acceptance verdict is
still blocked by external credentials, infrastructure and authorization.
