# Threat Model

- Version: 1.0
- Date: 2026-12-06
- Owner: Security owner (see `SECURITY.md`)
- Review cadence: every milestone that changes a trust boundary, and at least
  quarterly.
- Method: asset inventory → trust boundaries → STRIDE per boundary → mitigations
  → residual risk.

## 1. Scope

In scope: the Flask/Waitress API, the React SPA and legacy Jinja screens, the
SQLite metadata store, local file storage, the optional Hadoop/WSL execution
path, and the CI/build pipeline. Out of scope for this version: the host
operating system, WSL itself, the Hadoop distribution's own vulnerabilities, and
physical security.

## 2. Assets

| Asset | Why it matters | Where |
| --- | --- | --- |
| Uploaded railway CSVs | Operational data, may contain passenger counts | `storage/raw` |
| Cleaned/quarantine data | Derived operational data | `storage/processed`, `storage/quarantine` |
| Metadata | Dataset/job/rule/report history | SQLite `database/railguard.db` |
| Reports | Derived summaries | `artifacts/reports` |
| Credentials/config | Secret key, CORS/rate settings, Hadoop paths | `.env`, environment |
| Execution capability | Ability to run Hadoop commands through WSL | `backend/integrations/hadoop` |
| Integrity of results | Quality scores and reports drive decisions | services layer |

No authentication credentials or PII are stored today. This changes in M3; the
threat model must be revisited before that milestone ships.

## 3. Actors

| Actor | Capability | Trust |
| --- | --- | --- |
| Anonymous network client | Full API access today | **Untrusted** |
| Local analyst | Uses the UI on the host | Semi-trusted |
| Platform operator | Starts services, configures environment | Trusted |
| Malicious dataset author | Controls CSV content and filename | Untrusted |
| Supply-chain attacker | Controls a dependency or CI action | Untrusted |
| WSL/Hadoop process | Executes submitted jobs | Trusted infrastructure, untrusted input |

## 4. Trust boundaries

```mermaid
flowchart LR
    B[Browser] -->|1 HTTP| API[Flask API]
    API -->|2 SQL| DB[(SQLite)]
    API -->|3 file I/O| FS[[storage / artifacts]]
    API -->|4 wsl.exe args| H[Hadoop in WSL2]
    DEV[Developer] -->|5 git push| CI[GitHub Actions]
    CI -->|6 build/deploy| API
    ENV[Environment / .env] -->|7 config| API
```

1. Browser → API: no identity, no CSRF token, same-origin CORS.
2. API → SQLite: parameterised SQL, no encryption at rest.
3. API → filesystem: server-generated names, CSV-only, size cap.
4. API → Hadoop: argument arrays, no shell interpolation.
5. Developer → CI: repository write access.
6. CI → deployment: artefacts and secrets.
7. Environment → API: secrets and toggles.

## 5. STRIDE analysis

### Boundary 1 — Browser → API

| Threat | Example | Current control | Residual |
| --- | --- | --- | --- |
| Spoofing | Any client acts as an admin | **None** (auth deferred to M3) | **High** — private host only |
| Tampering | Delete/modify datasets anonymously | **None** | **High** — private host only |
| Repudiation | No record of who changed what | No audit log | High until M3/M6 |
| Information disclosure | Read other users' datasets | **None** | High until M3 |
| Denial of service | Flood uploads/jobs | Opt-in rate limit, size cap, one active job per dataset | Medium |
| Elevation of privilege | Reach admin-only actions | No roles exist | High until M3 |
| Script injection | Reflected content runs script | CSP, auto-escaping, validated request IDs (M2.2) | Medium — legacy screens need `'unsafe-inline'` |

**Interim control:** ADR-0005 restricts deployment to a trusted private host and
requires M3 before any untrusted exposure.

### Boundary 2 — API → SQLite

| Threat | Control | Residual |
| --- | --- | --- |
| SQL injection | Parameterised statements everywhere; injection test in `tests/security` | Low |
| Unauthorised direct access | File permissions on host | Medium (no encryption) |
| Data corruption | Transactions, WAL, foreign keys | Low |
| Backup theft | Host filesystem protection | Medium |

### Boundary 3 — API → filesystem

| Threat | Control | Residual |
| --- | --- | --- |
| Path traversal via filename | Server-generated stored name; filename path components stripped | Low |
| Malicious file content | Extension + parse validation + size cap + content sniffing (M2.2) | Low–Medium — no malware/AV scan |
| CSV formula injection in exports | Report/lineage generated with neutralised cells; cleaned/job downloads streamed through `csv_safety` (M2.2); stored data unchanged | Low |
| Disk exhaustion | Size cap, retention config | Medium — retention enforcement M7 |
| Symlink escape | Server-chosen directory; OS permissions | Low |

### Boundary 4 — API → Hadoop/WSL

| Threat | Control | Residual |
| --- | --- | --- |
| Command injection | `wsl.exe` argument arrays, fixed commands, no shell | Low |
| Running arbitrary user code | Only the bundled mapper/reducer are submitted | Low |
| Cluster compromise affecting host | WSL isolation; least-privilege user | Medium |
| Fake success | Availability probed; fallback recorded | Low |

### Boundary 5–7 — Supply chain, CI, configuration

| Threat | Control | Residual |
| --- | --- | --- |
| Vulnerable dependency | `pip check` today; SCA scanning in M2.3 | High until M2.3 |
| Leaked secret in git | `.env` git-ignored; secret scanning in M2.3 | Medium until M2.3 |
| Default/weak secret in production | **Enforced startup validation (M2.1)** | Low |
| Wildcard CORS | **Rejected by validation (M2.1)** | Low |
| Rate limiting disabled in production | **Rejected by validation (M2.1)** | Low |
| Malicious CI action | Pin actions, review workflow changes | Medium |
| Debug mode in production | **Rejected by validation (M2.1)** | Low |

## 6. Highest risks (current)

| ID | Risk | Likelihood | Impact | Rating | Milestone |
| --- | --- | --- | --- | --- | --- |
| R1 | Anonymous access to all data and operations | Certain if exposed | High | **Critical** | M3 |
| R2 | No audit trail of changes | High | Medium | High | M3/M6 |
| R3 | Malicious CSV content not scanned | Medium | Medium | Medium → **lowered in M2.2** (content sniffing + export neutralisation; no AV) | M2.2 |
| R4 | Vulnerable dependency shipped | Medium | High | High | M2.3 |
| R5 | Secret committed to git | Low–Medium | High | High | M2.3 |
| R6 | In-process jobs exhaust memory | Medium | Medium | Medium | M4 |

## 7. Assumptions

1. The service runs on a trusted private host or localhost until M3.
2. TLS is terminated by the operator/reverse proxy; the app itself is HTTP.
3. The host filesystem and `.env` are readable only by the service account.
4. Hadoop runs under a dedicated WSL user; the adapter executes fixed commands.
5. Uploaded data is not executed as code.

## 8. Review triggers

- Adding authentication/authorization (M3).
- Adding an external integration or outbound HTTP.
- Accepting a new file type.
- Moving to a public network or cloud provider.
- Any new secret or credential.
- A security incident or dependency advisory affecting the stack.
