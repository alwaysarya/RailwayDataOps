# System Architecture (High-Level Design)

## 1. Purpose and scope

RailGuard is a data-quality and analytics platform for railway operational
datasets (CSV). It ingests a dataset, profiles it, evaluates configurable
quality rules, detects anomalies, cleans the data (locally or through Hadoop
Streaming), produces analytics and generates downloadable reports.

This document is the **high-level design** for the system as it exists. It also
records the constraints that shape the design. Low-level module details are in
[`backend_architecture.md`](backend_architecture.md); request flows are in
[`data_flow.md`](data_flow.md).

## 2. Architectural style

- **Modular monolith** for the control plane (`backend/`): one deployable
  Flask/Waitress process with explicit layers and blueprints.
- **Plugin-style execution adapters** for data processing: local pandas engine
  or Hadoop Streaming through a WSL/native adapter.
- **Single-page frontend** (`frontend/`, React + Vite) consuming the REST API.
- **Legacy server-rendered screens** (`templates/`, `static/`) remain available
  as a fallback UI. They are not removed; see ADR-0005.
- **SQLite (WAL)** for metadata; the filesystem for datasets and artefacts.

Reasons and rejected alternatives are recorded in [`../adr/`](../adr/).

## 3. System context

```mermaid
C4Context
    title RailGuard system context (current state)
    Person(analyst, "Data analyst", "Uploads railway CSV data, reviews quality, runs cleaning and downloads reports")
    Person(operator, "Platform operator", "Starts the service and the optional Hadoop cluster")
    System(railguard, "RailGuard", "Flask API + React SPA + processing engine")
    System_Ext(hadoop, "Hadoop 3.5 cluster (optional)", "HDFS, YARN, MapReduce Streaming inside WSL2")
    System_Ext(filesystem, "Local filesystem", "raw / processed / quarantine / interim files, reports")
    System_Ext(sqlite, "SQLite database", "Dataset, job, rule, profile and report metadata")

    Rel(analyst, railguard, "HTTPS/HTTP, JSON API and UI")
    Rel(operator, railguard, "Runs Waitress process")
    Rel(operator, hadoop, "Starts/stops daemons with scripts/hadoop_cluster.py")
    Rel(railguard, sqlite, "SQL, WAL mode")
    Rel(railguard, filesystem, "Reads CSV, writes outputs and reports")
    Rel(railguard, hadoop, "hadoop jar / yarn commands through wsl.exe")
```

### Trust boundaries

| Boundary | Current control | Gap |
| --- | --- | --- |
| Browser -> API | Security headers, exact-origin CORS, optional rate limit, Supabase bearer token verified against JWKS, server-side allow-list | No per-dataset ownership yet |
| API → filesystem | Allow-listed `.csv`, 50 MB cap, server-generated stored names | No malware/content scan |
| API → SQLite | Parameterised SQL, foreign keys, WAL | No encryption at rest |
| API → WSL/Hadoop | Argument arrays (no shell interpolation), fixed commands | Host-level access only |
| Operator → host | File-system permissions, non-root container | No secret validation |

## 4. Container view

```mermaid
C4Container
    title RailGuard containers
    Person(analyst, "Analyst")
    Container(spa, "React SPA", "React 19, TypeScript, Vite", "Upload, dashboard, profiling, rules, anomalies, cleaning, jobs, reports")
    Container(legacy, "Jinja UI", "Flask templates, vanilla JS", "Legacy fallback screens")
    Container(api, "Flask API", "Python 3.12, Flask 3, Waitress", "REST /api/v1, orchestration, validation, JSON envelope")
    Container(engine, "Processing engine", "pandas, Hadoop Streaming", "Quality analysis, cleaning, profiling, rules, anomalies, analytics, reports")
    ContainerDb(db, "SQLite", "WAL", "Metadata and history")
    ContainerDb(fs, "Filesystem", "Local disk", "Raw/processed/quarantine/interim datasets and artefacts")
    System_Ext(hadoop, "Hadoop cluster", "HDFS + YARN")
    System_Ext(nginx, "nginx", "Reverse proxy / static edge")

    Rel(analyst, nginx, "HTTP")
    Rel(nginx, spa, "Serves built assets")
    Rel(nginx, api, "Proxies /api, /health")
    Rel(analyst, api, "REST")
    Rel(api, legacy, "Renders pages")
    Rel(api, engine, "In-process calls")
    Rel(engine, hadoop, "Optional distributed job")
    Rel(api, db, "SQL")
    Rel(engine, fs, "CSV I/O")
```

### Deployment topology

```mermaid
flowchart LR
    subgraph Windows host
        subgraph "nginx (container or host)"
            N[Reverse proxy :80]
        end
        subgraph "RailGuard process"
            W[Waitress :5000]
            T[Background job threads]
        end
        D[(SQLite WAL)]
        F[[storage/ and artifacts/]]
    end
    subgraph "WSL2 Ubuntu"
        H[HDFS NameNode/DataNode]
        Y[YARN ResourceManager/NodeManager]
    end
    B[Browser] --> N
    N --> W
    W --> D
    W --> F
    T --> D
    T --> F
    W -. "wsl.exe (argument arrays)" .-> H
    W -. "wsl.exe (argument arrays)" .-> Y
```

Windows reserves TCP 7879–8178, which includes YARN's default UI/ResourceManager
ports. The backend probes and executes Hadoop **inside WSL**, where those ports
are reachable; browser access to YARN UI through WSL localhost forwarding is not
guaranteed and is not part of the product contract.

## 5. Component responsibilities

| Component | Responsibility | Does not do |
| --- | --- | --- |
| `backend/api/v1/routes/*` | HTTP parsing, status codes, JSON envelope | Business rules, SQL |
| `backend/services/*` | Use cases, orchestration, validation | HTTP objects |
| `backend/core/*` | Configuration, database access, logging, extensions, version | Domain workflows |
| `backend/integrations/hadoop/*` | Real Hadoop probing/execution through WSL or native binaries | Web concerns |
| `data_engine/*` | MapReduce mapper/reducer and Hadoop job configuration | Metadata persistence |
| `frontend/*` | Presentation, client-side state, API client | Trusted validation |
| `database/` | Intended repository/model layer | Currently empty (gap) |
| `observability/` | Intended metrics/health modules | Currently not wired (gap) |

## 6. Quality attributes

| Attribute | Current position | Evidence / limit |
| --- | --- | --- |
| Correctness | High for local engine; metrics computed from real data | 565 backend tests + 81 browser checks; anomaly/rules engines tested |
| Honesty | Hadoop never faked; shutdown marks interrupted jobs failed | `job_service`, `database.init_db`, `hadoop_health` |
| Security | Supabase JWT verification, allow-list, per-dataset ownership and edge hardening | See trust boundary table |
| Maintainability | Clear service/route split; some dead modules | Empty `observability/` module remains |
| Testability | App factory + isolated test environment | `tests/conftest.py` redirects all state to a temp dir |
| Scalability | Vertical only | SQLite/PostgreSQL + in-process threads |
| Operability | Health/ready endpoints, JSON logs, `/metrics`, graceful shutdown | Alerting backend not provisioned (M6) |
| Portability | Windows + WSL is first-class; Docker path exists | WSL adapter isolates platform differences |

## 7. Key constraints

1. The backend host is Windows; Hadoop lives in WSL2. All Hadoop commands go
   through `wsl_adapter.py` using argument arrays.
2. Uploads are CSV only; processing is bounded by `MAX_UPLOAD_BYTES` and
   analysis sampling caps.
3. Datasets are owned by the Supabase user that uploaded them. Ordinary
   accounts can only reach their own datasets (foreign and legacy `owner_id IS
   NULL` rows return `404`); administrators may cross owners with an audited
   override. There are no per-tenant quotas or separate schemas yet.
4. SQLite is the supported store for the single-node deployment. Horizontal
   scaling requires a migration (ADR-0003).
5. The React SPA is the primary UI; Jinja screens are a compatibility surface.

## 8. Related documents

- [Backend LLD](backend_architecture.md)
- [Frontend architecture](frontend_architecture.md)
- [Data flows and sequences](data_flow.md)
- [MapReduce/Hadoop design](mapreduce_architecture.md)
- [Capacity and scalability](capacity_and_scalability.md)
- [API contract](../api/openapi.yaml) and [API reference](../api/api_reference.md)
- [Architecture decision records](../adr/README.md)
