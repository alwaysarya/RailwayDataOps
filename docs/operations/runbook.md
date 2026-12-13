# Operations runbook

Day-two operations for a RailGuard deployment. It assumes the supported Docker
Compose topology (nginx → Flask/Waitress → SQLite or PostgreSQL) described in
[DEPLOYMENT.md](../../DEPLOYMENT.md). Commands are shown for both PowerShell
(local Windows host) and a POSIX shell (Linux server / container host).

## 1. Service map

| Component | Port | Health | Notes |
| --- | --- | --- | --- |
| nginx (SPA + reverse proxy) | 80/443 | `GET /health` | Only public entry point; `/metrics` is denied at the edge |
| Flask API (Waitress) | 5000 (loopback) | `GET /health` | Started by `scripts/start_production.py` |
| Readiness probe | — | `GET /ready` | Database **and** storage directories must both be usable |
| Liveness probe | — | `GET /live` | Process is up; no dependency checks |
| Metrics | — | `GET /metrics` | Prometheus text format; scrape from the internal network only |
| Background jobs | — | `/api/v1/jobs` | In-process worker threads; persisted in the `jobs` table |

Health semantics:

- `GET /health` → `200` when a real database probe succeeds, `503` otherwise.
- `GET /ready` → `200` only when the database and storage are usable. A load
  balancer must use `/ready`, not `/live`.
- `GET /live` → `200` while the process serves requests. Never use it to decide
  whether traffic should be routed.

## 2. Start, stop and restart

Docker Compose (production):

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f --tail=200 railguard
```

Graceful stop. `SIGTERM` triggers a bounded drain: the listener stops, in-flight
HTTP requests finish, running job threads finish, the database pool closes, and
the process exits `0`. A second signal forces an immediate exit. Docker waits
`stop_grace_period` (45 s) before `SIGKILL`.

```bash
docker compose stop railguard      # graceful
docker compose restart railguard   # rolling restart of the app container
```

Non-Docker:

```powershell
$env:OPEN_BROWSER = 'false'
python serve.py                              # local development profile (port 5000)
python scripts/start_production.py --port 5000  # production profile (Waitress)
```

`serve.py` refuses to start when `FLASK_ENV` is `production` or `staging`.
`start_production.py` refuses to fall back to the Flask development server when
Waitress is missing.

## 3. Logs and audit events

- Application logs: `logs/` volume (JSON lines when `LOG_FORMAT=json`).
- Structured audit events use the `railguard.audit` logger:
  - `admin_override actor=<id> resource=<name> id=<id> owner=<owner>`
  - `<legacy-unowned>` appears as the owner when an administrator opens a dataset
    with `owner_id IS NULL`.
- Lifecycle events use `railguard.lifecycle` (shutdown requested, jobs drained,
  pool closed, forced exit).
- Authentication denials are counted under `railguard_auth_denied_total` with a
  `reason` label; request-level detail is deliberately not logged with tokens.

Do not paste tokens, JWTs or `.env` values into incident tickets.

## 4. Metrics and alerting

Scrape `http://<backend>:5000/metrics` from the monitoring network. The public
nginx edge returns `404` for `/metrics`; to expose it, replace the deny in
`infrastructure/nginx/nginx.conf` with an explicit `allow` list.

Suggested alerts (thresholds to be tuned per deployment):

| Alert | Expression | Meaning |
| --- | --- | --- |
| API 5xx rate | `rate(railguard_http_requests_total{status=~"5.."}[5m]) > 0.05` | Server-side failures |
| Auth denial spike | `rate(railguard_auth_denied_total[5m]) > 1` | Misconfiguration, expired keys or probing |
| Job failures | `increase(railguard_jobs_failed_total[15m]) > 0` | A processing run failed |
| Admin overrides | `increase(railguard_admin_override_total[1h]) > 0` | Cross-owner access occurred; review the audit log |
| Readiness | `probe_success{job="railguard"} == 0` | Database or storage unusable |

Labels are low-cardinality (method, status, endpoint name, job mode). No dataset
IDs, user IDs or request IDs are used as labels.

## 5. Incident procedures

### 5.1 `/ready` fails

1. `GET /health` — if this is also `503`, the database is unreachable.
2. Check the database service (`docker compose ps`, `pg_isready`, SQLite file
   permissions and free space).
3. Check storage: the configured upload/processed/artifact directories must
   exist and be writable by the application user.
4. Do not restart in a loop; a crash-loop hides the failing dependency.

### 5.2 Jobs stuck in `queued`/`running`

1. `GET /api/v1/jobs?status=running` and inspect `logs` for the job.
2. A restart marks interrupted jobs `failed` with
   `Interrupted by application restart`; this is intentional and honest.
3. Cancel a queued job with `POST /api/v1/jobs/<id>/cancel` before retrying.
4. The active-job guard rejects duplicate processing of the same dataset; find
   and cancel the active job instead of forcing a second one.

### 5.3 Disk pressure

1. Uploads, processed files, reports and exports are all on named volumes.
2. Remove exports/reports only through the retention procedure; never delete
   `database/` or `storage/raw/` to free space.
3. Take a verified backup first (`python scripts/backup_storage.py`).

### 5.4 Authentication outage

If the identity provider (Supabase/JWKS) is unreachable, the API returns `503`
for authenticated routes and increments
`railguard_auth_denied_total{reason="idp_unavailable"}`. Never disable
`AUTH_REQUIRED`, never add a bypass user, and never switch to the testing
bypass in a deployed environment.

### 5.5 Suspected cross-tenant access

1. Search logs for `admin_override`.
2. Confirm the actor is in `AUTH_ADMIN_USER_IDS` and the access was expected.
3. If it was not expected, rotate the administrator list and credentials, then
   follow the security incident process.

## 6. Deploy, verify and roll back

Verification after every deploy:

```bash
curl -fsS https://<host>/health
curl -fsS https://<host>/ready
curl -fsS http://127.0.0.1:5000/metrics | head
```

Rollback (application):

1. `docker compose down` (keeps named volumes).
2. Check out the previous release revision (do not edit data volumes).
3. `docker compose up -d --build`.
4. Re-run the verification commands and confirm job recovery in the logs.

Rollback (data): use the verified archive from the same release window, as
described in [Backup and recovery](backup_recovery.md). PostgreSQL cutover
rollback is covered in [PostgreSQL migration](postgresql_migration.md) §7 and the
disposable acceptance procedure in
[PostgreSQL acceptance](postgresql_acceptance.md).

## 7. Routine maintenance

- Apply migrations before starting the new application version when the backend
  uses PostgreSQL (`python scripts/migrate_database.py`); production never
  applies DDL itself. A SQLite deployment auto-upgrades its schema on startup and
  does not need this script.
- Rotate logs by size; JSON lines are compatible with Docker's log driver.
- Re-run the release gates before every promotion:
  `python -m pytest -q`, `npx tsc --noEmit`, `npm run build`, `npx playwright test`.
- Record each promotion with its gate results and skipped checks under
  `docs/reports/` (the current staging evidence is
  [RC1-staging-readiness](../reports/RC1-staging-readiness.md)).
