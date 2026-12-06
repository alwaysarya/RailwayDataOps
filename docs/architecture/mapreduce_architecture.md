# MapReduce / Hadoop Architecture

## 1. Purpose

Hadoop is the optional distributed execution path for cleaning very large CSV
datasets. The web process submits a **Hadoop Streaming** job whose mapper and
reducer are plain Python programs in `data_engine/mapreduce/`. When the cluster
is unavailable the same cleaning semantics run locally in pandas, and the job
record states which engine actually ran.

## 2. Components

```mermaid
flowchart TD
    subgraph Windows host
        API[Flask API]
        JS[job_service]
        HR[hadoop_runner]
        WA[wsl_adapter<br/>wsl.exe argument arrays]
    end
    subgraph WSL2 Ubuntu
        CLI[hadoop / hdfs / yarn CLI]
        HDFS[(HDFS /railguard/...)]
        YARN[YARN ResourceManager]
        M[Streaming mapper<br/>data_engine/mapreduce/mapper.py]
        R[Streaming reducer<br/>data_engine/mapreduce/reducer.py]
    end
    API --> JS --> HR --> WA --> CLI
    CLI --> HDFS
    CLI --> YARN --> M --> R
    HR -->|upload input| HDFS
    HR -->|fetch output| HDFS
```

| Module | Responsibility |
| --- | --- |
| `backend/integrations/hadoop/wsl_adapter.py` | Detect WSL, execute commands with argument arrays, TCP probes, file existence checks |
| `backend/integrations/hadoop/hadoop_health.py` | Real HDFS/YARN/Java/Hadoop probes and status cache |
| `backend/integrations/hadoop/hadoop_runner.py` | Upload input, submit Streaming job, wait, fetch output, error mapping |
| `data_engine/mapreduce/mapper.py` | Decode a CSV line, apply per-field cleaning, emit key/value |
| `data_engine/mapreduce/reducer.py` | Aggregate partitions, de-duplicate, emit cleaned rows |
| `data_engine/mapreduce/protocols.py` | Deterministic encode/decode and field cleaning primitives |
| `data_engine/mapreduce/job_config.py` | Build the Streaming command environment |
| `backend/integrations/hadoop/hdfs_client.py` | HDFS put/get/rm helpers |
| `backend/integrations/hadoop/yarn_client.py` | YARN application inspection |

## 3. Job sequence

```mermaid
sequenceDiagram
    autonumber
    participant JS as job_service
    participant HR as hadoop_runner
    participant WA as wsl_adapter
    participant HDFS as HDFS
    participant YARN as YARN
    participant FS as local storage

    JS->>HR: run_hadoop_cleaning(dataset, config)
    HR->>WA: probe hadoop + hdfs + yarn
    alt cluster unavailable
        WA-->>HR: unavailable reason
        HR-->>JS: HadoopUnavailable(reason)
        JS->>FS: run local cleaning + record fallback
    else cluster available
        HR->>HDFS: mkdir /railguard/jobs/<id>/input
        HR->>HDFS: put raw CSV
        HR->>YARN: hadoop jar hadoop-streaming.jar -files mapper,reducer ...
        YARN-->>HR: application id + state
        HR->>HDFS: get output part files
        HR->>FS: write processed/quarantine CSV
        HR-->>JS: summary + application id
    end
```

## 4. Streaming protocol

- Input: CSV with a header line. The mapper reads the header once and skips it.
- Key: a deterministic composite used for partitioning (dataset id + row
  fingerprint) so identical rows land in the same reducer.
- Value: encoded field tuple produced by `protocols.encode_record`.
- Reducer: applies duplicate elimination and emits canonical CSV rows, plus a
  separate quarantine stream for invalid rows.
- All transformations are pure functions in `protocols.py` and are unit-tested
  without a cluster (`tests/unit/test_mapper.py`, `test_reducer.py`).

## 5. Availability contract

| Signal | Source | Meaning |
| --- | --- | --- |
| `hadoop_available` | `hadoop_health.full_status` | Hadoop CLI reachable and version parsed |
| `hdfs_available` | HDFS probe (port + `hdfs dfsadmin`) | NameNode usable |
| `yarn_available` | YARN probe (port + `yarn node -list`) | ResourceManager usable |
| `execution_mode` | job record | `hadoop` only when the job actually ran on the cluster |

Rules:

1. Never report Hadoop as available unless the probe succeeded.
2. Never label a job `hadoop` when the local fallback executed.
3. The fallback reason is written to the job log and visible in the UI.

## 6. Operational constraints

- Windows reserves TCP 7879–8178 (includes YARN 8032/8088). The backend probes
  and runs jobs **inside WSL**, where the ports are reachable; browser access to
  the YARN UI via WSL forwarding is not guaranteed.
- Daemons must be started with `scripts/hadoop_cluster.py` (`setsid`), never from
  a transient `wsl.exe` call, or they receive `SIGHUP` when that session exits.
- `WSL_HADOOP_HOME`, `WSL_JAVA_HOME`, `WSL_HADOOP_CONF_DIR` are Linux paths.
  Windows paths in `WSL_*` variables are a configuration error.
- Integration tests skip when the cluster is absent; they never fake a pass.

## 7. Failure handling

| Failure | Behaviour |
| --- | --- |
| WSL not installed | `HadoopUnavailable` → local fallback, job completed with fallback note |
| Hadoop not installed | Same as above |
| NameNode down | HDFS probe fails → local fallback |
| YARN job fails | Job marked `failed` with the YARN diagnostics; no partial output published |
| Job timeout | Runner aborts the application, job `failed` with timeout reason |
| Output missing | Job `failed`; no phantom `completed` state |
