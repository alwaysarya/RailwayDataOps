# Deploying RailGuard

This guide covers the supported deployment for this repository: **Docker Compose
on a private, trusted host**. It serves the React SPA at `/` through nginx and
proxies `/api`, `/health`, `/static` and the legacy Jinja screens to the
Flask/Waitress backend.

> **Security first:** every `/api/v1` route requires a Supabase access token and
> an account on the backend allow-list. Configure Supabase before starting the
> stack; see [`docs/security/authentication.md`](docs/security/authentication.md).
> No reverse proxy or TLS is included, so terminate HTTPS in front of nginx for
> any non-LAN deployment.

## What gets deployed

| Component | Container | Served at | Notes |
| --- | --- | --- | --- |
| React SPA (`frontend/`) | `railguard-nginx` | `/`, `/assets/*` | Built from source in a Node stage, served by nginx |
| REST API | `railguard` | `/api/v1/*` | Flask + Waitress on port 5000 inside the network |
| Health probes | `railguard` | `/health`, `/ready`, `/live` | Proxied by nginx |
| Legacy Jinja UI | `railguard` | `/dashboard`, `/datasets`, `/upload`, `/jobs`, `/analytics`, `/reports`, `/settings`, `/about` | Still available; `/` is now the SPA (ADR-0004) |
| Data | named volumes | — | SQLite metadata, uploads, processed data, reports, logs |

The backend port `5000` is published to the host loopback only
(`127.0.0.1:5000`) for troubleshooting. External traffic uses nginx on
`HTTP_PORT` (default `8080` in the example environment).

### Authentication boundary

Every `/api/*` request (including all `/api/v1/*` routes) requires a Supabase
access token. The backend verifies the token itself against the project's JWKS
endpoint, checking the signature, issuer, audience and expiry, and derives the
`user` or `admin` role from the server-side allow-lists; see
[`docs/security/authentication.md`](docs/security/authentication.md).

The process probes `/health`, `/ready` and `/live` are intentionally public so
Docker and any reverse proxy can check liveness without a token. The legacy Jinja
pages are also outside `/api/*`, so the API guard does not block them; they are
HTML shells, and every data call they make still has to be authenticated. There
is no unauthenticated data API.

## Prerequisites

- Docker Engine 24+ with the Compose v2 plugin (`docker compose version`).
- ~1.5 GB free disk for images and Node modules during the build.
- A Supabase project with asymmetric JWT signing keys enabled and at least one
  user; its URL, anon key and user UUIDs go into `.env`.
- A trusted private network. No reverse proxy is included; nginx serves plain
  HTTP.

## 1. One-time configuration

From the project root:

```powershell
# Windows PowerShell
copy deploy\env.production.example .env
```

```bash
# Linux
cp deploy/env.production.example .env
chmod 600 .env
```

Generate a strong secret and paste it into `SECRET_KEY=` in `.env`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

> If this machine already has a local `.env` for development, back it up first.
> Do **not** reuse its development key for a deployment: replace `SECRET_KEY`
> with a freshly generated value. Compose reads `.env` from the project root.

Required environment values (the production profile fails closed if these are
unsafe):

| Variable | Required | Why |
| --- | --- | --- |
| `SECRET_KEY` | at least 32 chars, not a placeholder | Startup refuses weak/empty secrets |
| `RATE_LIMIT_PER_MINUTE` | greater than `0` | `0` is rejected in production |
| `CORS_ORIGINS` | blank or explicit origins | `*` is rejected everywhere |
| `FLASK_DEBUG` | `false` | Debug is rejected in production |
| `HTTP_PORT` | host port for nginx | Defaults to `80` in Compose if unset |
| `AUTH_REQUIRED` | `true` | Production refuses an anonymous API |
| `SUPABASE_URL` | Supabase project URL (`https://...`) | Used to derive issuer/JWKS |
| `SUPABASE_ANON_KEY` | public anon key | Legacy Jinja login; must match the frontend |
| `SUPABASE_JWKS_URL` | derived, or override | Token signature verification |
| `SUPABASE_JWT_ISSUER` | derived, or override | Expected `iss` claim |
| `SUPABASE_JWT_AUDIENCE` | `authenticated` | Expected `aud` claim |
| `AUTH_ALLOWED_USER_IDS` | one or more Supabase UUIDs | The entire authorisation boundary |
| `AUTH_ADMIN_USER_IDS` | optional UUIDs | Grants the server-derived `admin` role |
| `VITE_SUPABASE_URL` | Supabase project URL | Baked into the SPA at build time |
| `VITE_SUPABASE_ANON_KEY` | public anon key | Baked into the SPA at build time |
| `TRUST_PROXY_HEADERS` | `true` with the bundled nginx | Lets the limiter bucket per client, not per proxy |
| `TRUSTED_HOSTS` | exact host name(s), comma separated | Rejects requests with a foreign `Host` header |

Enable asymmetric JWT signing keys in Supabase so the backend can verify tokens
through JWKS. Never put the `service_role` key in `.env`, the frontend or the
image.

Optional: leave `ENABLE_HADOOP_INTEGRATION=false`. The container has no WSL2,
HDFS or YARN daemons, so the app honestly reports Hadoop as unavailable and uses
the local pandas engine.

## 2. Build and start

```bash
docker compose build
docker compose up -d
docker compose ps
```

The nginx image builds the SPA (`npm ci && npm run build`) before copying the
static files, so no local Node install is required.

## 3. Verify

Replace `8080` with your `HTTP_PORT`.

```bash
curl -i http://127.0.0.1:8080/health                 # 200, Flask JSON
curl -i http://127.0.0.1:8080/ready                  # 200, dependencies ready
curl -i http://127.0.0.1:8080/api/v1/system/status   # 401 without a token (expected)
curl -i http://127.0.0.1:8080/                       # 200, SPA index.html
curl -i http://127.0.0.1:8080/dashboard              # 200, legacy Jinja page
```

Then sign in through the SPA with an allow-listed Supabase user. To verify the
API from a shell, send a real access token:

```bash
curl -i -H "Authorization: Bearer $TOKEN" \
  http://127.0.0.1:8080/api/v1/system/status        # 200
curl -i -H "Authorization: Bearer $TOKEN" \
  http://127.0.0.1:8080/api/v1/auth/me              # identity + server role
```

PowerShell equivalent:

```powershell
Invoke-WebRequest http://127.0.0.1:8080/health -UseBasicParsing | Select-Object StatusCode
Invoke-WebRequest http://127.0.0.1:8080/ -UseBasicParsing | Select-Object StatusCode
```

Then open `http://<host-ip>:8080/` from another machine on the LAN, sign in, and
confirm the system-status panel populates.

Container health:

```bash
docker compose ps                  # both services healthy
docker compose logs -f railguard   # application logs
docker compose logs -f nginx       # proxy logs
```

Operational signals:

- `/ready` is the readiness gate (database **and** storage). Point load
  balancers and uptime probes at it; `/live` only proves the process is running.
- `/metrics` returns Prometheus text on the backend (loopback port 5000). The
  public nginx edge answers `404` for `/metrics`; scrape it from the monitoring
  network or add an `allow` list in `infrastructure/nginx/nginx.conf`.
- `LOG_FORMAT=json` (the Compose default) makes every log line a JSON object for
  container log shippers.

Graceful stop: `docker compose stop railguard` sends `SIGTERM`. The application
stops the listener, drains in-flight requests, waits for running job threads
(bounded by `GRACEFUL_SHUTDOWN_TIMEOUT`, default 30 s), closes the database pool
and exits `0`. Compose allows 45 s before `SIGKILL`. A second signal forces an
immediate exit; interrupted jobs are marked failed on the next startup.

Day-two procedures (incidents, metrics, rollback, maintenance) are in the
[operations runbook](docs/operations/runbook.md).

## 4. Data, persistence and backup

Named volumes keep data across rebuilds and `docker compose down`:

| Volume | Container path | Contents |
| --- | --- | --- |
| `database` | `/app/database` | SQLite metadata (`railguard.db`) |
| `storage` | `/app/storage` | raw/uploads, processed, interim, quarantine |
| `artifacts` | `/app/artifacts` | generated reports and exports |
| `logs` | `/app/logs` | application logs |

> `docker compose down -v` deletes the volumes **and all uploaded data**. Use
> plain `docker compose down` to stop without deleting data.

Consistent SQLite backup while running (uses Python's backup API inside the
container):

```bash
docker compose exec -T railguard python -c "import sqlite3; s=sqlite3.connect('/app/database/railguard.db'); d=sqlite3.connect('/app/database/railguard.backup.db'); s.backup(d); d.close(); s.close()"
docker cp railguard:/app/database/railguard.backup.db ./railguard-backup.db
docker compose exec -T railguard rm -f /app/database/railguard.backup.db
```

Restore:

```bash
docker compose stop railguard
docker cp ./railguard-backup.db railguard:/app/database/railguard.db
docker compose start railguard
```

Also back up the `storage` and `artifacts` volumes with your normal host backup
tooling if uploaded datasets and reports matter.

## 5. Updating

```bash
git pull            # when you deploy from a checkout
docker compose build
docker compose up -d
```

Volumes are retained. If you change `nginx.conf`, `docker compose restart nginx`
is enough because the file is bind-mounted read-only; changing application code
requires rebuilding the `railguard` image.

## 6. Non-Docker fallback (single host, private LAN)

Use this only when Docker is unavailable. It is fine for a demo or a trusted
LAN, but nginx in the Compose deployment is the intended setup.

Terminal 1 — backend in the production profile:

```powershell
cd <project-root>
$env:SECRET_KEY = "<paste a generated 48-byte secret>"
$env:RATE_LIMIT_PER_MINUTE = "60"
python scripts\start_production.py --host 0.0.0.0 --port 5000
```

Terminal 2 — built SPA:

```powershell
cd <project-root>\frontend
npm ci
npm run build
npm run preview -- --host 0.0.0.0 --port 3000
```

Open `http://<host-ip>:3000/`. Vite preview reuses the `/api` and `/health`
proxy from `vite.config.ts` (target `127.0.0.1:5000`). The legacy UI remains at
`http://<host-ip>:5000/`. Allow ports 3000 (and 5000 only if you need the legacy
UI from other machines) through the host firewall.

`vite preview` is a static file server, not a hardened production server: prefer
the Compose/nginx path for anything long-lived.

## 7. Security checklist before handing the URL to others

- [ ] `SECRET_KEY` generated, unique, at least 32 characters, stored only in `.env`.
- [ ] `RATE_LIMIT_PER_MINUTE` greater than `0`.
- [ ] `TRUST_PROXY_HEADERS=true` (bundled nginx) so the limiter sees the real
      client; keep it `false` if the backend is ever reachable directly.
- [ ] `TRUSTED_HOSTS` lists the exact public host name(s); a wildcard is rejected
      and an empty value is reported as a startup warning.
- [ ] `CORS_ORIGINS` blank (same-origin) or explicit trusted origins.
- [ ] `FLASK_DEBUG=false` and the production profile is in use.
- [ ] Only `HTTP_PORT` is reachable from the LAN; backend `5000` stays on loopback.
- [ ] Host firewall limits access to trusted subnets.
- [ ] `.env` is not committed (`git status` must not show it).
- [ ] TLS terminated by a trusted reverse proxy for any non-LAN access. Every
      `/api/*` route requires a Supabase JWT verified against the project JWKS;
      only `/health`, `/ready`, `/live` and the legacy non-`/api/` pages skip the
      API guard.
- [ ] Backups of `database`, `storage` and `artifacts` are scheduled; for
      PostgreSQL, a verified `pg_dump` runs before every deploy.
- [ ] `/metrics` is unreachable through the public edge (nginx returns `404`);
      scrape it from the monitoring network only.
- [ ] Dataset ownership was smoke-tested: a second allow-listed user receives
      `404` for a dataset ID they do not own.
- [ ] `docker compose stop railguard` exits within `stop_grace_period` and the
      logs show the drain messages (`railguard.lifecycle`).

## 8. Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `service "railguard" refers to undefined volume configs` | Old Compose file. Use the current `docker-compose.yml`, which declares all volumes and no longer mounts `configs`. |
| `Refusing to start with unsafe configuration` | Set a strong `SECRET_KEY`, `RATE_LIMIT_PER_MINUTE` > 0, `FLASK_DEBUG=false`, complete Supabase auth settings, a non-empty `AUTH_ALLOWED_USER_IDS`, and remove wildcard CORS. See `docker compose logs railguard`. |
| API returns `401` for every call | No session or expired token. Sign in again; if the SPA itself is locked, check `VITE_SUPABASE_URL`/`VITE_SUPABASE_ANON_KEY` were set at build time. |
| API returns `403` after sign-in | The user UUID is not in `AUTH_ALLOWED_USER_IDS` / `AUTH_ADMIN_USER_IDS`. |
| API returns `503` | The backend cannot reach the Supabase JWKS endpoint; check DNS/proxy egress. |
| nginx returns `502 Bad Gateway` | Backend is not healthy. Check `docker compose ps`, `docker compose logs railguard`, and `curl http://127.0.0.1:5000/health` on the host. |
| SPA loads blank / assets 404 | Confirm `/assets/<hash>.js` returns 200. Rebuild the nginx image with `docker compose build --no-cache nginx`. |
| Port already in use | Change `HTTP_PORT` in `.env` and run `docker compose up -d`. |
| `hadoop_available: false` in system status | Expected inside the container (no WSL/HDFS/YARN). The app records the local pandas fallback instead of pretending a distributed run happened. |
| Upload rejected with 413 | `MAX_UPLOAD_BYTES` (50 MB default) or nginx `client_max_body_size` (100m) was exceeded. Raise both deliberately. |
| `npm ci` fails during image build | `frontend/package.json` and `package-lock.json` are out of sync. Run `npm install` in `frontend/`, commit the updated lockfile, and rebuild. |

## 9. Known limitations

- Dataset ownership is enforced per Supabase user; administrators can cross
  owners, and every override is logged in `railguard.audit`. There is no
  independent security review of that policy yet.
- No TLS in the app or the bundled nginx config; use a reverse proxy for HTTPS.
- SQLite is unencrypted at rest.
- SQLite and PostgreSQL are both implemented metadata stores. Staging should
  use PostgreSQL; the local single-node default remains SQLite. Supabase Storage
  is not used: datasets live on the mounted volume.
- This Compose deployment is the only supported target. No Vercel or Render
  configuration ships in this repository, and neither platform is supported yet.
- Hadoop MapReduce is not available inside the container; use the local engine,
  or run the backend on Windows with the WSL adapter for distributed jobs.
- The SPA has no URL router yet (hash-based navigation), so nginx only needs to
  serve `/` and `/assets/*`; legacy Jinja routes are proxied unchanged.
