# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.0.x (current) | Yes, with Supabase Auth configured |
| < 1.0 | No |

## Reporting a vulnerability

Do **not** open a public issue for a security problem.

1. Email the maintainer listed in the repository profile, or use GitHub's
   private vulnerability reporting on the repository.
2. Include: affected version/commit, reproduction steps, impact, and any
   suggested fix.
3. You will receive an acknowledgement within 3 working days.
4. Please allow a coordinated disclosure window before publishing details.

## Scope

In scope:

- the Flask API and its `/api/v1` endpoints;
- the React SPA and legacy Jinja screens;
- upload handling, file storage and serializers;
- the Hadoop/WSL adapter and job execution path;
- configuration handling and secret management;
- CI workflows and dependency configuration.

Out of scope:

- the host operating system, WSL itself, and the Hadoop distribution;
- denial-of-service through infrastructure the operator controls;
- vulnerabilities requiring an already-compromised trusted host;
- vulnerabilities in the Supabase identity service itself; report those to
  Supabase.

## Known security limitations

The project is under active hardening. The following are known and tracked, not
undisclosed:

| Limitation | Impact | Tracked |
| --- | --- | --- |
| No independent security review of the ownership policy | The per-dataset rules are covered by tests but not reviewed by a second party | M9 |
| No durable audit log | Administrator overrides are written to `railguard.audit`, but no append-only store or SIEM ships with the app | M6 |
| No TLS in the app | Traffic must be protected by a reverse proxy | M9 |
| No antivirus scanning of uploads | Content sniffing rejects binary/script/archive payloads, but malware embedded in valid CSV text is not scanned | M2.2 |
| SQLite is unencrypted at rest | Host/disk access exposes metadata | M7 |
| Image scanning is report-only in CI | Trivy findings do not block a merge until a registry and patching policy exist | M8 |

Every `/api/v1` route requires a Supabase access token verified against the
project JWKS, and the account must be on the server-side allow-list. Every
dataset is owned by the Supabase user ID that uploaded it: ordinary accounts see
only their own datasets (foreign IDs, and legacy rows with `owner_id IS NULL`,
return `404`), while administrators may cross owners with every override written
to the audit log. Configuration and troubleshooting live in
[`docs/security/authentication.md`](docs/security/authentication.md).

## Security controls currently implemented

- Startup refusal for unsafe production configuration (strong secret, rate
  limiting, debug off, CSV-only, no wildcard CORS, complete Supabase auth,
  non-empty allow-list, testing bypass off).
- Supabase access-token verification against JWKS (signature, issuer, audience,
  expiry) with a global `/api/v1` guard: 401 for missing/invalid/expired tokens,
  403 for accounts outside the server-side allow-list.
- Server-derived roles from `AUTH_ALLOWED_USER_IDS` / `AUTH_ADMIN_USER_IDS`;
  token `user_metadata` and custom role claims are ignored.
- Exact-origin CORS; bearer tokens only, no credential cookies.
- Security headers and `Cache-Control: no-store` on API responses.
- Same-origin CORS allow-list; wildcard origins rejected.
- Upload extension allow-list, size cap, server-generated storage names.
- Upload content validation: rejects binary/NUL data, embedded
  HTML/XML/PDF/ZIP/archive signatures, control-character swamps and unsafe
  filenames before anything is stored.
- CSV formula-injection neutralisation for report, lineage and cleaned/job
  downloads while stored data products keep their exact values.
- CSP with no external script hosts, `object-src 'none'`, and validated
  `X-Request-Id` reflection.
- Parameterised SQL only; foreign keys and WAL.
- Path-stripping serializers; generic 5xx messages.
- Architecture tests preventing layering regressions.
- Real health/readiness/liveness probes.

## Disclosure policy

We follow coordinated disclosure: fix, release, then publish. Credit is given
unless the reporter prefers anonymity.
