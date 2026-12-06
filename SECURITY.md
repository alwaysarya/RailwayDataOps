# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.0.x (current) | Yes, on a trusted private host |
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
- missing authentication, which is a **known, documented gap** (see below).

## Known security limitations

The project is under active hardening. The following are known and tracked, not
undisclosed:

| Limitation | Impact | Tracked |
| --- | --- | --- |
| No authentication or authorization | Any reachable client has full API access | M3 |
| No audit log | Changes cannot be attributed | M3/M6 |
| No TLS in the app | Traffic must be protected by a reverse proxy | M9 |
| No antivirus scanning of uploads | Content sniffing rejects binary/script/archive payloads, but malware embedded in valid CSV text is not scanned | M2.2 |
| SQLite is unencrypted at rest | Host/disk access exposes metadata | M7 |
| No dependency/secret scanning in CI yet | Vulnerable or leaked artefacts can ship | M2.3 |

Until M3 is complete, **run RailGuard only on localhost or a trusted private
network**. This is also recorded in `docs/adr/0005-defer-authentication.md`.

## Security controls currently implemented

- Startup refusal for unsafe production configuration (strong secret, rate
  limiting, debug off, CSV-only, no wildcard CORS).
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
