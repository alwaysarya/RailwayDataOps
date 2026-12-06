# ADR-0003: Hadoop through a WSL adapter with honest fallback

- Status: Accepted
- Date: 2026-12-05
- Deciders: Engineering lead, data engineering maintainers

## Context

The academic environment provides Hadoop 3.5.0 inside Ubuntu WSL2
(`/home/ubuntu/bigdata/hadoop-3.5.0`), while the Flask backend runs on Windows.
Hadoop binaries, HDFS and YARN are therefore reachable only through `wsl.exe`.
Two failure modes must be avoided: pretending Hadoop ran when it did not, and
leaving daemons attached to a transient shell that receives `SIGHUP`.

## Decision

1. All Hadoop/HDFS/YARN commands are built and executed in
   `backend/integrations/hadoop/` using `wsl.exe` with an **argument array**
   (never a shell string).
2. Configuration is environment-first (`HADOOP_EXECUTION_MODE=wsl`,
   `WSL_HADOOP_HOME`, `WSL_JAVA_HOME`, `WSL_HADOOP_CONF_DIR`). `WSL_*` values
   are Linux paths only.
3. Availability is probed, never assumed. `/api/v1/system/status` reports
   `hadoop_available` from real probes.
4. When Hadoop is requested but unavailable, the job **records the fallback**
   (`mode` keeps the request, `execution_mode` records what ran, logs explain
   why) and executes the local pandas engine. Results are never fabricated.
5. Daemons are started with `scripts/hadoop_cluster.py`, which launches them
   with `setsid` and waits for ports 9000/9866/8032/8042.

## Consequences

- The application runs correctly with or without a cluster.
- Windows reserved ports 7879–8178 do not block backend-to-WSL probes or jobs;
  browser access to the YARN UI through WSL localhost forwarding is not part of
  the contract.
- Hadoop integration tests are environment-gated and skip when the cluster is
  absent, so the suite stays honest on a plain developer machine.
- The adapter is the only place allowed to spawn `wsl.exe`; this is enforced by
  an architecture test.

## Alternatives considered

| Alternative | Rejected because |
| --- | --- |
| Run Flask inside WSL too | Breaks the documented Windows development workflow and file paths |
| Shell strings (`wsl bash -lc "..."`) | Injection risk and quoting fragility |
| Assume Hadoop is available | Would produce false status and fake success |
