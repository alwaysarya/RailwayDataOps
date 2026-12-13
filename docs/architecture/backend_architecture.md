# Backend Architecture (Low-Level Design)

## 1. Layering and dependency rules

```mermaid
flowchart TD
    subgraph HTTP
        R[API blueprints<br/>backend/api/v1/routes]
        P[Page blueprints]
    end
    subgraph Application
        S[Services<br/>backend/services]
    end
    subgraph Core
        C[Config / database / logging / extensions / version]
        E[Domain entities and rules]
    end
    subgraph Infrastructure
        I[Hadoop integration<br/>backend/integrations/hadoop]
        M[MapReduce engine<br/>data_engine]
    end
    R --> S
    P --> S
    S --> C
    S --> E
    S --> I
    I --> M
    R -. "health adapter" .-> S
```

**Enforced rules** (see `tests/architecture/`):

1. `backend/services/**` and `backend/core/**` must not import `flask` or
   `backend.api`.
2. API route modules must not import `backend.core.database`; persistence is
   reached through a service.
3. Page routes may only render/redirect; they must not execute business logic.
4. Domain modules must not depend on Flask, HTTP or the database.
5. Hadoop commands must be built in `backend/integrations/hadoop/`; services
   never spawn `wsl.exe` directly.

## 2. Module catalogue

| Path | Responsibility | Key public functions |
| --- | --- | --- |
| `backend/app/factory.py` | Application factory, blueprint/error registration, security headers, request IDs | `create_app(config_name)` |
| `backend/api/v1/responses.py` | Stable JSON envelope | `ok`, `fail`, `validation_error` |
| `backend/api/v1/serializers.py` | Strip filesystem paths from public payloads | `public_dataset`, `public_job`, `public_report` |
| `backend/api/v1/routes/health.py` | Liveness/readiness/health adapter | `health_check`, `readiness_check`, `liveness_check` |
| `backend/api/v1/routes/*.py` | Resource endpoints (datasets, uploads, jobs, rules, anomalies, analytics, reports, system, pages) | Blueprints |
| `backend/core/config.py` | Environment + YAML configuration, path resolution, Hadoop mode resolution | `BaseConfig` |
| `backend/core/database.py` | SQLite schema, connection factory, query helpers | `init_db`, `query_one`, `query_all`, `execute` |
| `backend/app/extensions.py` | CORS allow-list, Host allow-list, fixed-window rate limiting, timing helper | `configure_cors`, `configure_host_validation`, `configure_rate_limit` |
| `backend/core/logging_setup.py` | YAML logging configuration with absolute log paths | `configure_logging` |
| `backend/core/version.py` | Single source of version/build metadata | `VERSION`, `version_info()` |
| `backend/services/health_service.py` | Real dependency health probes | `health_status`, `readiness_status`, `liveness_status` |
| `backend/services/dataset_service.py` | Upload validation, CSV parsing, metadata, preview, deletion, storage stats | `create_dataset`, `get_dataset`, `read_csv_robust`, `preview` |
| `backend/services/quality_service.py` | Railway schema detection and quality metrics | `detect_schema`, `analyze_dataframe` |
| `backend/services/cleaning_service.py` | Local cleaning engine with quarantine policy | `clean_dataframe`, `run_local_cleaning` |
| `backend/services/job_service.py` | Durable job rows and background execution | `create_job`, `run_job`, `cancel_job` |
| `backend/services/profiling_service.py` | Column profiling with cache keyed by source mtime | `get_profile` |
| `backend/services/quality_rules_service.py` | Rule CRUD, validation, evaluation, history | `list_rules`, `create_rule`, `get_evaluation` |
| `backend/services/anomaly_service.py` | NumPy isolation forest + robust statistics | `get_anomalies`, `list_runs` |
| `backend/services/analytics_service.py` | Chart data from processed datasets | `get_overview`, `get_dataset_analytics` |
| `backend/services/report_service.py` | CSV/JSON/PDF report generation | `generate_report`, `list_reports` |
| `backend/services/system_service.py` | Composite system status for Settings | `get_system_status` |
| `backend/integrations/hadoop/*` | WSL adapter, health probes, HDFS/YARN clients, job runner | `run_wsl`, `full_status`, `run_hadoop_cleaning` |
| `data_engine/mapreduce/*` | Streaming mapper/reducer protocol, partitioning, command env | `map_line`, reducer handlers |

## 3. Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant W as Waitress
    participant F as Flask app factory
    participant MW as Middleware
    participant R as Blueprint
    participant S as Service
    participant D as SQLite
    participant FS as Filesystem

    C->>W: HTTP request + optional X-Request-Id
    W->>F: WSGI call
    F->>MW: before_request (request id, rate limit)
    MW->>R: dispatch
    R->>R: parse/validate input
    R->>S: use case
    S->>D: parameterised SQL
    S->>FS: read/write CSV/report
    S-->>R: domain result or typed error
    R-->>MW: ok()/fail() JSON envelope
    MW-->>C: security headers + Cache-Control: no-store for /api
```

### JSON envelope

Success:

```json
{"success": true, "data": {...}, "status_code": 200, "timestamp": "<request id>"}
```

Failure:

```json
{"success": false, "error": "human readable", "status_code": 400, "timestamp": "<request id>"}
```

`timestamp` is currently populated from the `X-Request-Id` header. Milestone 6
replaces it with the generated correlation ID and an actual ISO-8601 timestamp;
the field is retained for client compatibility.

## 4. Application factory sequence

```mermaid
sequenceDiagram
    autonumber
    participant Main as serve.py / start_production.py
    participant Factory as create_app()
    participant Config as BaseConfig
    participant DB as init_db()
    participant Rules as ensure_builtin_rules()
    participant Hadoop as ensure_background_refresh()
    participant BP as register_blueprints()

    Main->>Factory: create_app("development")
    Factory->>Config: from_object(config map)
    Factory->>Config: ensure_dirs()
    Factory->>DB: create schema + recover interrupted jobs
    Factory->>Rules: seed built-in rules (best effort)
    Factory->>Hadoop: start status refresher when enabled (best effort)
    Factory->>BP: register 12 blueprints + error handlers
    Factory-->>Main: Flask app
```

## 5. Persistence model

```mermaid
erDiagram
    datasets ||--o{ jobs : "has"
    datasets ||--o{ reports : "has"
    datasets ||--o{ dataset_profiles : "has"
    datasets ||--o{ rule_evaluations : "has"
    datasets ||--o{ anomaly_runs : "has"
    jobs ||--o{ reports : "optionally produces"

    datasets {
        TEXT id PK
        TEXT name
        TEXT original_filename
        TEXT stored_filename
        TEXT raw_path
        TEXT cleaned_path
        INTEGER file_size
        TEXT encoding
        TEXT delimiter
        INTEGER row_count
        INTEGER column_count
        TEXT columns_json
        TEXT schema_json
        INTEGER missing_values
        INTEGER duplicate_count
        INTEGER invalid_dates
        INTEGER invalid_numeric
        REAL quality_score
        REAL completeness
        TEXT status
        TEXT quality_json
        TEXT processing_mode
        TEXT created_at
        TEXT updated_at
    }
    jobs {
        TEXT id PK
        TEXT dataset_id FK
        TEXT job_type
        TEXT mode
        TEXT execution_mode
        TEXT status
        REAL progress
        TEXT created_at
        TEXT started_at
        TEXT completed_at
        REAL duration_seconds
        TEXT hadoop_app_id
        TEXT output_path
        TEXT quarantine_path
        TEXT summary_json
        TEXT config_json
        TEXT logs
        TEXT error
    }
    reports {
        TEXT id PK
        TEXT dataset_id FK
        TEXT job_id FK
        TEXT report_type
        TEXT format
        TEXT path
        TEXT summary_json
        TEXT created_at
    }
    dataset_profiles {
        TEXT id PK
        TEXT dataset_id FK
        TEXT source
        TEXT source_path
        REAL source_mtime
        INTEGER rows
        INTEGER columns
        TEXT profile_json
        TEXT generated_at
    }
    quality_rules {
        TEXT id PK
        TEXT rule_key UK
        TEXT name
        TEXT description
        TEXT dimension
        TEXT rule_type
        TEXT target
        TEXT column_name
        TEXT params_json
        TEXT severity
        REAL max_violation_percentage
        INTEGER enabled
        INTEGER builtin
        TEXT created_at
        TEXT updated_at
    }
    rule_evaluations {
        TEXT id PK
        TEXT dataset_id FK
        TEXT source
        REAL source_mtime
        TEXT rules_signature
        INTEGER rows
        INTEGER rules_total
        INTEGER rules_passed
        INTEGER rules_failed
        INTEGER rules_skipped
        REAL overall_score
        TEXT summary_json
        TEXT results_json
        TEXT created_at
    }
    anomaly_runs {
        TEXT id PK
        TEXT dataset_id FK
        TEXT source
        REAL source_mtime
        TEXT signature
        TEXT method
        TEXT sensitivity
        INTEGER rows
        INTEGER columns
        INTEGER anomaly_count
        TEXT summary_json
        TEXT results_json
        TEXT created_at
    }
```

Notes:

- JSON columns are encoded/decoded by `database.insert_json_row`,
  `update_json_row` and `json_load`.
- WAL mode allows readers during writes; a process-level write lock serialises
  writes in this process. Cross-process write safety is limited (gap: M4).
- Deleting a dataset cascades manually in `dataset_service.delete_dataset`
  (reports → jobs → profiles → evaluations → anomaly runs → dataset).

## 6. Job state machine

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: thread starts
    queued --> cancelled: cancel before start / restart
    running --> completed: local or Hadoop output persisted
    running --> failed: exception / interruption
    running --> cancelled: cancellation flag observed
    completed --> [*]
    failed --> [*]
    cancelled --> [*]
```

Guarantees:

- Every terminal state is persisted with `completed_at` and `duration_seconds`.
- On application restart, `queued`/`running` rows are marked `failed` with
  `Interrupted by application restart`; the UI never shows a phantom running
  job.
- A dataset may have at most one active (`queued`/`running`) job; duplicate
  submissions return `409`.
- Hadoop unavailability is recorded: `mode` keeps the request, `execution_mode`
  records what actually ran, and job logs contain the fallback message.

## 7. Error taxonomy

| Exception | Layer | HTTP mapping |
| --- | --- | --- |
| `DatasetError` | Dataset service | `400`/`404`/`413` from `status_code` |
| `JobError` | Job service | `400`/`404`/`409` |
| `RuleError` | Rules service | `400`/`404` |
| `AnomalyError` | Anomaly service | `400`/`404` |
| `ReportError` | Report service | `400`/`404` |
| `HadoopUnavailable` | Integration | Caught by job service → explicit local fallback |
| `HadoopJobError` | Integration | Job becomes `failed` with the reason |
| Unhandled `Exception` | Global | `500` JSON, full traceback logged server-side only |

## 8. Extension points

- New processing engine: implement `data_engine.engines.*` and register it in
  `engine_factory.py`; do not change routes.
- New API resource: add a service function + blueprint; register in
  `create_app.register_blueprints`.
- New quality dimension: extend `quality_rules_service` whitelists and the rule
  metadata endpoint; evaluation stays data-driven.
- Persistence swap (e.g. PostgreSQL): replace `backend/core/database.py` behind
  the same helper API, then wire the empty repository layer.

## 9. Known architectural debt

| Debt | Impact | Planned milestone |
| --- | --- | --- |
| Empty repository/domain wiring | Services know SQL helpers directly | M7 |
| In-process thread jobs | No horizontal scaling, restart interruption | M4 |
| SQLite-only schema creation problem | Schema drift risk before Phase 2.2-I; now versioned migrations cover SQLite and PostgreSQL | M7 |
| Dead `observability/` modules | Legacy package unused; real metrics live in `backend/core/metrics.py` | M6 |
| `backend/core/exceptions.py` largely unused | Two error styles | M4 |
| `backend/domain/rules` duplicates service validation | Inconsistent rules | M4 |
| `database/models` / `repositories` empty | Misleading structure | M7 |
