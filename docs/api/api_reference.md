# API Reference

Machine-readable contract: [`openapi.yaml`](openapi.yaml) (OpenAPI 3.1). This
page is the human companion: envelope, conventions, lifecycle notes and error
behaviour.

## 1. Base URL and content type

| Environment | Base URL |
| --- | --- |
| Local backend | `http://127.0.0.1:5000` |
| Vite development (proxied) | `http://127.0.0.1:3000` |
| Docker Compose | `http://<host>:<published port>` |

All JSON endpoints accept and return `application/json`; uploads use
`multipart/form-data`; downloads stream the file body.

## 2. Envelope

Success:

```json
{
  "success": true,
  "data": { "...": "..." },
  "status_code": 200,
  "timestamp": "3f1c9b7e-..."
}
```

Failure:

```json
{
  "success": false,
  "error": "dataset_id is required.",
  "status_code": 400,
  "timestamp": "3f1c9b7e-..."
}
```

`timestamp` currently carries the `X-Request-Id` header value (or `null`).
Server filesystem paths are stripped from dataset/job/report payloads and
replaced by `has_original`, `has_cleaned` and `has_output`.

## 3. Status codes

| Code | Meaning |
| --- | --- |
| `200` | Success |
| `201` | Created (upload, job, rule, report) |
| `400` | Validation error / invalid option |
| `401` | Missing, invalid or expired Supabase access token |
| `403` | Valid account that is not on the RailGuard allow-list |
| `404` | Dataset, job, rule, report or file not found |
| `409` | Conflict (active job exists, job not completed/cancellable) |
| `413` | Upload exceeds 50 MB |
| `429` | Rate limit exceeded (when enabled) |
| `500` | Internal error; traceback logged server-side only |
| `503` | `/health` or `/ready` dependency failure |

## 4. Endpoints

### Health

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Process + database probe. `200` healthy, `503` degraded |
| GET | `/ready` | Database **and** storage writable. `200` ready, `503` not ready |
| GET | `/live` | Process is serving HTTP. Always `200` while alive |

### Uploads and datasets

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/uploads` | Upload a CSV (max 50 MB), parse, analyse, persist |
| GET | `/api/v1/datasets` | List the caller's datasets (`search`, `status`, `date_from`, `limit` 1-200, `offset`) |
| GET | `/api/v1/datasets/{id}` | Dataset details + quality |
| DELETE | `/api/v1/datasets/{id}` | Delete dataset, dependants and files |
| GET | `/api/v1/datasets/{id}/quality` | Quality metrics |
| GET | `/api/v1/datasets/{id}/preview` | Row preview (`limit`, `source`) |
| GET | `/api/v1/datasets/{id}/download/original` | Original CSV |
| GET | `/api/v1/datasets/{id}/download/cleaned` | Cleaned CSV (requires a completed job) |

### Profiling

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/datasets/{id}/profile` | Column profile (`source`, `refresh`) |

### Quality rules

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/rules` | List rules (`dimension`, `enabled`) |
| POST | `/api/v1/rules` | Create a rule |
| GET | `/api/v1/rules/meta` | Dimensions, types, severities, operators |
| GET | `/api/v1/rules/{rule_id}` | Get one rule |
| PUT / PATCH | `/api/v1/rules/{rule_id}` | Update a rule |
| DELETE | `/api/v1/rules/{rule_id}` | Delete a rule |
| GET | `/api/v1/datasets/{id}/rules/evaluation` | Evaluate enabled rules (`source`, `refresh`) |
| GET | `/api/v1/datasets/{id}/rules/history` | Past evaluations (`limit`) |

### Anomalies

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/anomalies/meta` | Methods and sensitivity levels |
| GET | `/api/v1/datasets/{id}/anomalies` | Detect/retrieve (`source`, `method`, `sensitivity`, `refresh`) |
| GET | `/api/v1/datasets/{id}/anomalies/history` | Past runs (`limit`) |

### Comparison

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/comparison/meta` | Metrics, issues and run limits |
| GET | `/api/v1/datasets/{id}/comparison` | Before/after quality comparison (`job_id` optional) |
| GET | `/api/v1/datasets/{id}/comparison/runs` | Completed runs available (`limit`) |

Comparison uses the upload-time quality snapshot and the `quality_after`
snapshot persisted by a real completed job; it never invents a side of the
comparison. A dataset with no completed run returns `409`.

### Cleaning and jobs

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/cleaning/preview` | Preview cleaning without persisting |
| GET | `/api/v1/jobs` | List the caller's jobs (`dataset_id`, `status`, `limit` 1-200, `offset`) |
| POST | `/api/v1/jobs` | Start a job (`dataset_id`, `mode`, `config`) |
| GET | `/api/v1/jobs/{job_id}` | Job status and summary |
| POST | `/api/v1/jobs/{job_id}/cancel` | Cancel a job |
| GET | `/api/v1/jobs/{job_id}/output` | Download cleaned output (`409` unless completed) |
| GET | `/api/v1/jobs/{job_id}/distributed` | Real cluster execution detail (`live=1` adds HDFS listing) |

### Distributed processing

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/distributed/meta` | Engine metadata, real cluster probe, settings |
| GET | `/api/v1/distributed/readiness` | Whether a dataset can run on Hadoop (`dataset_id`) |
| GET | `/api/v1/distributed/runs` | Jobs that requested Hadoop (`dataset_id`, `limit`) |
| GET | `/api/v1/distributed/hdfs` | HDFS inventory inside `/railguard` (`path`) |

Hadoop mode submits a genuine Hadoop Streaming job: the input is staged in
HDFS, YARN schedules the map/reduce tasks and the merged output is retrieved.
The job summary stores the cluster's real MapReduce counters, YARN application
id and HDFS paths. If the cluster is unreachable the job falls back to local
pandas and records `fallback_reason`; it never reports a distributed run that
did not happen.

### Cluster monitoring

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/cluster/meta` | Read-only probes, cache policy and capabilities |
| GET | `/api/v1/cluster/overview` | Live HDFS + YARN snapshot with warnings (`refresh=1`) |
| GET | `/api/v1/cluster/nodes` | DataNodes and NodeManagers with capacity/state |
| GET | `/api/v1/cluster/applications` | YARN applications (`limit`, `state=all\|active`) |

Cluster monitoring runs only read-only client commands (`dfsadmin -report`,
`dfsadmin -safemode get`, `node -list`, `application -list`, `queue -status`).
Values are cached for a few seconds because every probe starts a Hadoop client
JVM through WSL. Unreachable components are returned as unavailable with a
reason; no metric is simulated and no HDFS/YARN write command is used.

### Lineage

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/lineage/meta` | Node types, categories, events, formats |
| GET | `/api/v1/datasets/{id}/lineage` | Lineage graph |
| GET | `/api/v1/datasets/{id}/lineage/history` | Per-dataset history (`limit`, `category`) |
| GET | `/api/v1/lineage/history` | Global history (`limit`, `category`, `dataset_id`) |
| GET | `/api/v1/datasets/{id}/lineage/export` | Export lineage (`format=json|csv`) |

### Analytics, reports and system

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/analytics/overview` | Aggregate totals and recent activity |
| GET | `/api/v1/analytics/charts` | Chart series (`dataset_id`, `source`) |
| GET | `/api/v1/reports` | List the caller's reports (`dataset_id`, `limit` 1-200, `offset`) |
| POST | `/api/v1/reports` | Generate report (`dataset_id`, `job_id`, `report_type`, `format`) |
| GET | `/api/v1/reports/{report_id}` | Report metadata |
| GET | `/api/v1/reports/{report_id}/download` | Download report file |
| GET | `/api/v1/system/status` | App, storage, database, Hadoop status (`refresh`; admin only) |
| GET | `/api/v1/system/overview` | Dashboard overview |

## 5. Lifecycle notes

### Upload

1. Extension must be `.csv`; body is size-capped at 50 MB.
2. The stored filename is generated server-side; the original name is display
   metadata only.
3. CSV encoding and delimiter are sniffed (`read_csv_robust`).
4. On parse failure the stored file is removed and `400` is returned.
5. On success the dataset row includes computed quality metrics.

### Job

- A dataset can have **one** active (`queued`/`running`) job; a second request
  returns `409`.
- `mode` is the request; `execution_mode` is what actually ran. When Hadoop is
  requested but unavailable, the job runs locally and records the fallback.
- On application restart, queued/running jobs are marked `failed` with
  `Interrupted by application restart`.
- Cancellation is cooperative: the runner observes the flag between stages.

### Caching

Profiles, rule evaluations and anomaly runs are cached by
`source path + mtime + algorithm parameters`. `refresh=true` forces recompute.
A changed source file invalidates the cache automatically.

### Downloads

`download/cleaned`, `jobs/{id}/output` and `reports/{id}/download` return `404`
when the file no longer exists, and `jobs/{id}/output` returns `409` until the
job is `completed`.

## 6. Security behaviour

| Control | Behaviour |
| --- | --- |
| Security headers | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, CSP on every response |
| API caching | `Cache-Control: no-store` on `/api/*` |
| CORS | Same-origin allow-list; no wildcard |
| Uploads | Extension allow-list, size cap, server-generated names |
| SQL | Parameterised statements only |
| Rate limiting | Fixed window per client when `RATE_LIMIT_PER_MINUTE > 0`; behind the bundled nginx set `TRUST_PROXY_HEADERS=true` so the limiter keys on the proxy-appended hop |
| Host validation | When `TRUSTED_HOSTS` is set, a foreign `Host` header gets a JSON `400` before any route runs |
| Authentication | Supabase access token (`Authorization: Bearer`) verified against JWKS; allow-listed user IDs only |
| Authorisation | `admin` / `user` derived from server-side allow-lists, never from token metadata |
| Error leakage | Generic `500` message; traceback logged server-side |

## 7. Examples

Upload:

```bash
TOKEN="<supabase-access-token>"
curl -H "Authorization: Bearer $TOKEN" \
  -F "file=@railway.csv" http://127.0.0.1:5000/api/v1/uploads
```

Evaluate rules:

```bash
curl -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:5000/api/v1/datasets/<id>/rules/evaluation?source=original"
```

Start a cleaning job:

```bash
curl -X POST http://127.0.0.1:5000/api/v1/jobs \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"dataset_id":"<id>","mode":"local"}'
```

Readiness probe:

```bash
curl -i http://127.0.0.1:5000/ready
```
