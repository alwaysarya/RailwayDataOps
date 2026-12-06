# Data Flow and Sequence Design

## 1. Dataset lifecycle

```mermaid
flowchart LR
    U[CSV upload] --> V{Validate<br/>extension, size, parse}
    V -- invalid --> X[400/413 + no stored file]
    V -- valid --> R[(storage/raw)]
    R --> Q[Quality analysis<br/>schema + metrics]
    Q --> DB[(datasets row)]
    DB --> P[Profile]
    P --> E[Rule evaluation]
    E --> A[Anomaly detection]
    A --> C{Cleaning}
    C -- local --> L[(storage/processed)]
    C -- hadoop --> H[HDFS/YARN] --> L
    C --> K[(storage/quarantine)]
    L --> AN[Analytics]
    L --> RP[Reports<br/>CSV/JSON/PDF]
    AN --> UI[Dashboard / charts]
    RP --> AR[(artifacts/reports)]
```

Every arrow is implemented; there is no simulated stage. Unavailable Hadoop does
not produce fake results — the job records the fallback and runs locally.

## 2. Upload and validation

```mermaid
sequenceDiagram
    autonumber
    participant UI as React UploadPage
    participant API as POST /api/v1/uploads
    participant DS as dataset_service
    participant FS as Filesystem
    participant DB as SQLite

    UI->>API: multipart file
    API->>DS: create_dataset(file_storage)
    DS->>DS: filename + .csv allow-list
    DS->>DS: read bytes, enforce MAX_CONTENT_LENGTH
    DS->>FS: write {uuid}_{safe_name}
    DS->>DS: read_csv_robust (encoding + delimiter sniff)
    alt parse failure
        DS->>FS: unlink stored file
        DS-->>API: DatasetError 400
    else valid
        DS->>DS: detect_schema + analyze_dataframe
        DS->>DB: INSERT datasets
        DS-->>API: dataset record
        API-->>UI: 201 {dataset}
    end
```

Important properties:

- The stored filename is generated server-side; the client filename is used only
  for display and the downloaded name.
- File type is checked by extension, non-empty bytes and successful CSV parsing.
  Content-level malware scanning is a Milestone 2 control.
- The API serializer removes `raw_path` and `stored_filename` so clients never
  receive server filesystem paths.

## 3. Cleaning job (local and Hadoop)

```mermaid
sequenceDiagram
    autonumber
    participant UI as Jobs/Cleaning UI
    participant API as POST /api/v1/jobs
    participant JS as job_service
    participant TH as Worker thread
    participant CS as cleaning_service
    participant HR as hadoop_runner
    participant FS as storage/
    participant DB as SQLite

    UI->>API: {dataset_id, mode, config}
    API->>JS: create_job(background=True)
    JS->>DB: reject if active job exists (409)
    JS->>DB: INSERT job (queued)
    JS->>TH: start daemon thread
    JS-->>API: 201 {job}
    TH->>DB: status=running, dataset=processing
    alt mode=local
        TH->>CS: run_local_cleaning
        CS->>FS: read raw CSV
        CS->>CS: clean_dataframe
        CS->>FS: write processed + quarantine
        CS->>DB: dataset cleaned_path/status
        CS-->>TH: summary
    else mode=hadoop and cluster available
        TH->>HR: run_hadoop_cleaning
        HR->>HR: upload input to HDFS, submit Streaming job
        HR->>FS: fetch output to processed/
        HR-->>TH: result + application id
    else mode=hadoop and unavailable
        TH->>DB: execution_mode=local
        TH->>CS: run_local_cleaning
        TH->>DB: append fallback log
    end
    TH->>DB: job completed/failed + summary + duration
    UI->>API: GET /jobs/{id} (polling)
    API-->>UI: job status/summary
```

### Cleaning semantics

1. Whitespace normalisation (optional).
2. Empty-row removal (optional).
3. Duplicate removal (optional).
4. Per-column missing-value policy (text/numeric/date).
5. Date, numeric and status validation.
6. Invalid rows are always written to quarantine.
7. `invalid_policy` decides whether invalid rows remain in the cleaned output
   (`mark`), are removed (`remove`), or are kept untouched (`keep`).
8. A post-cleaning quality snapshot is computed from the cleaned DataFrame.

## 4. Profiling, quality rules and anomalies

```mermaid
sequenceDiagram
    autonumber
    participant UI as SPA
    participant API as API
    participant PR as profiling_service
    participant QR as quality_rules_service
    participant AS as anomaly_service
    participant FS as CSV source
    participant DB as SQLite

    UI->>API: GET /datasets/{id}/profile?source=original&refresh=0
    API->>PR: get_profile
    PR->>DB: look up cached profile by source mtime
    alt cache valid
        PR-->>API: cached profile
    else stale/missing
        PR->>FS: read CSV (sampled if large)
        PR->>DB: upsert dataset_profiles
        PR-->>API: profile
    end

    UI->>API: GET /datasets/{id}/rules/evaluation
    API->>QR: get_evaluation
    QR->>DB: load enabled rules + cached evaluation signature
    QR->>FS: read source
    QR->>QR: evaluate closed whitelist of rule types
    QR->>DB: insert rule_evaluations
    QR-->>API: scores, failures, samples

    UI->>API: GET /datasets/{id}/anomalies?method=hybrid&sensitivity=medium
    API->>AS: get_anomalies
    AS->>DB: look up cached run signature
    AS->>FS: read source (max 50k rows)
    AS->>AS: isolation forest + robust z-score + rare/missing signals
    AS->>DB: insert anomaly_runs
    AS-->>API: anomalies with per-row reasons
```

Caching is keyed by source path + mtime + algorithm parameters, so a changed
source file invalidates results automatically.

## 5. Analytics and reports

```mermaid
sequenceDiagram
    autonumber
    participant UI as SPA
    participant API as API
    participant AN as analytics_service
    participant RS as report_service
    participant FS as Filesystem
    participant DB as SQLite

    UI->>API: GET /analytics/overview
    API->>AN: get_overview
    AN->>DB: aggregate dataset/job statistics
    AN->>FS: read latest dataset
    AN-->>API: totals + recent jobs + latest dataset

    UI->>API: GET /analytics/charts?dataset_id=...&source=auto
    API->>AN: get_dataset_analytics
    AN->>FS: read cleaned if available else raw
    AN->>AN: compute delay/passenger/platform/status charts
    AN-->>API: summary + chart series

    UI->>API: POST /reports {dataset_id, job_id, report_type, format}
    API->>RS: generate_report
    RS->>DB: load dataset + job summary
    RS->>FS: write JSON/CSV/PDF to artifacts/reports
    RS->>DB: INSERT reports row
    RS-->>API: report metadata (no filesystem path)
    UI->>API: GET /reports/{id}/download
    API-->>UI: file attachment
```

## 6. Deletion flow

```mermaid
sequenceDiagram
    autonumber
    participant UI as SPA
    participant API as DELETE /datasets/{id}
    participant DS as dataset_service
    participant FS as Filesystem
    participant DB as SQLite

    UI->>API: delete dataset
    API->>DS: delete_dataset
    DS->>FS: unlink raw, cleaned, quarantine, report files
    DS->>DB: delete reports, jobs, profiles, evaluations, anomaly runs
    DS->>DB: delete dataset
    DS-->>API: success
```

If a file cannot be unlinked, the metadata deletion still proceeds and the
failure is logged; orphan cleanup is covered by `scripts/cleanup_storage.py`.

## 7. Data classification and retention

| Data | Location | Sensitivity | Retention (config) |
| --- | --- | --- | --- |
| Raw railway CSV | `storage/raw` | Operational data; may contain passenger counts | Until dataset deleted |
| Cleaned CSV | `storage/processed` | Derived | Until dataset deleted |
| Quarantine CSV | `storage/quarantine` | Invalid rows; may contain raw values | 30 days (`configs/storage.yaml`) |
| Reports | `artifacts/reports` | Derived summaries | 90 days |
| Metadata | SQLite | Dataset/job/rule metadata | Until dataset deleted |
| Logs | `logs/` | Operational; no dataset payloads | Rotation ×5 |

Retention values are configuration only today; enforcement is a Milestone 7
deliverable.
