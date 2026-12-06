# Capacity and Scalability

## 1. Current envelope

RailGuard is a single-node application. Capacity is bounded by four resources:
the web process, the SQLite writer, the local filesystem and the optional
Hadoop cluster. The numbers below are the design envelope the code enforces or
assumes; they are not benchmark claims.

| Resource | Enforced / assumed limit | Where |
| --- | --- | --- |
| Upload size | 50 MB per CSV | `MAX_UPLOAD_BYTES`, `MAX_CONTENT_LENGTH` |
| Upload extension | `.csv` only | `dataset_service.create_dataset` |
| Anomaly analysis rows | 50 000 (sampled above) | `anomaly_service` |
| Analytics rows | sampled for charts | `analytics_service` |
| Job concurrency | one active job per dataset; one thread per job | `job_service` |
| Metadata store | SQLite single writer today; PostgreSQL planned for production | ADR-0002, ADR-0008 |
| Request rate | configurable fixed window per IP | `extensions.configure_rate_limit` |
| Job timeout | 600 s default (Hadoop) | `configs/processing.yaml` |

## 2. Measured baseline (developer machine)

| Check | Result |
| --- | --- |
| Backend test suite | 126 passed, 1 skipped (pre-M1 baseline) |
| Python | 3.12.x, Flask 3.1, pandas 3.x |
| Frontend | Vite 8 production build |
| Upload path | synchronous parse + quality analysis of the whole file |

These are functional baselines, not load tests. A formal load benchmark is part
of milestone M8.

## 3. Where it breaks first

```mermaid
flowchart LR
    A[More concurrent users] --> B[Waitress worker saturation]
    B --> C[Synchronous CSV parse blocks a worker]
    C --> D[Upload latency grows]
    E[More/larger jobs] --> F[In-process thread growth]
    F --> G[Memory pressure + GIL contention]
    H[Multiple web workers] --> I[SQLite write contention]
    I --> J[In-process job state diverges]
```

1. **Synchronous ingest.** Upload parses and profiles the file inside the
   request. Large files consume a worker for the duration.
2. **In-process jobs.** Jobs are daemon threads. A restart marks them failed;
   several workers would each own a private thread pool.
3. **SQLite writer.** One writer at a time. Fine for interactive use; the first
   constraint under multi-worker deployment.
4. **Disk.** Raw, processed, quarantine and reports all live on one volume with
   no quota enforcement (retention is configured but not scheduled).

## 4. Scaling path (in order)

### Step 1 — Vertical + tuning (no code change)

- More CPU/RAM on the host; SSD for `storage/` and `database/`.
- Run a **single** Waitress process with more threads (`--threads`), not several
  processes, to preserve job-state and SQLite assumptions.
- Keep `RATE_LIMIT_PER_MINUTE` enabled in any shared environment.

### Step 2 — Move ingest off the request (M4)

- Upload only stores + validates the header; parsing/profiling runs as a job.
- Introduce a durable job queue and leases so jobs survive restarts and can be
  claimed by any worker. This is the prerequisite for horizontal scaling.

### Step 3 — Move metadata to PostgreSQL (M7 / Phase 2)

- Replace `backend/core/database.py` behind its existing helper API, keeping
  SQLite as the default local-development and test store
  ([ADR-0008](../adr/0008-postgresql-metadata-store.md)).
- Add versioned migrations and a bounded connection pool.
- Run the application as **one instance** even on PostgreSQL. The metadata
  writer stops being the bottleneck, but jobs are still in-process threads,
  startup recovery still fails every live job, and data files are still local to
  one host.
- Phase 2.4 adds per-dataset ownership; Phase 2.5 performs the verified cutover.
- Horizontal scaling becomes possible only after M4 (durable jobs/leases) and
  shared object storage. See
  [PostgreSQL migration](../operations/postgresql_migration.md).

### Step 4 — Object storage (optional)

- Move raw/processed/quarantine/report artefacts to S3-compatible storage when
  the host disk is no longer sufficient. The serializer boundary already hides
  paths from clients, so only the storage layer changes.

### Step 5 — Hadoop scale-out

- Hadoop decouples cleaning from the web host for large datasets. Today it is a
  single-node WSL cluster; adding DataNodes/NodeManagers is an infrastructure
  change that the adapter already supports (it executes real HDFS/YARN).

## 5. Sizing guide

| Deployment | vCPU | RAM | Disk | Notes |
| --- | --- | --- | --- | --- |
| Local development | 2 | 8 GB | 20 GB | Windows + WSL2 Hadoop optional |
| Small team (≤10 users) | 4 | 16 GB | 100 GB SSD | Single Waitress process, rate limiting on |
| Department (≤50 users) | 8 | 32 GB | 500 GB SSD | Requires M4 (durable jobs) first |
| Larger | — | — | — | Requires M7 (PostgreSQL) **and** M4 work plus shared storage; still one app instance until job leases and file locality are solved |

## 6. Capacity risks

| Risk | Mitigation | Milestone |
| --- | --- | --- |
| Large CSV blocks a worker | Async ingest + streaming reads | M4 |
| Job thread leak on restart | Durable queue + recovery sweep | M4 |
| SQLite lock contention | Single-writer process or PostgreSQL | M7 |
| Premature second app instance on PostgreSQL | Keep one process; job leases and shared storage first | M4 + Phase 2 |
| Disk exhaustion | Scheduled retention + quota | M7 |
| Unbounded report growth | Report retention + cleanup | M7 |
| No load evidence | k6/Locust benchmark in CI | M8/M10 |
