# Agent Instructions

## Starting the project / running all services

When the user asks to start the project or run all services, start **both**
services and verify both. Do not report success until every check below passes.

### 1. Backend (Flask + Waitress) - port 5000

- Python: `C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe`
- Working directory: project root
- Command: `serve.py` with `OPEN_BROWSER=false`
- Logs: `logs\backend.out.log` and `logs\backend.err.log`
- Health: `http://127.0.0.1:5000/health` must return 200

### 2. Frontend (Vite) - port 3000

- Working directory: `frontend\`
- Command: `npm run dev -- --host 127.0.0.1 --port 3000`
- Logs: `logs\frontend.out.log` and `logs\frontend.err.log`
- Root: `http://127.0.0.1:3000/` must return 200
- API proxy: `http://127.0.0.1:3000/api/v1/system/status` must return 200

Port 5173 is reserved by Windows (excluded range 5150-5249), so always use 3000.

### Verification checklist

- `http://127.0.0.1:5000/health` -> 200
- `http://127.0.0.1:5000/api/v1/system/status` -> 200
- `http://127.0.0.1:3000/` -> 200
- `http://127.0.0.1:3000/api/v1/system/status` -> 200

## Hadoop

Hadoop 3.5.0 is installed inside Ubuntu WSL2 at
`/home/ubuntu/bigdata/hadoop-3.5.0` (Java 17 at
`/usr/lib/jvm/java-17-openjdk-amd64`). The Flask backend runs on Windows, so all
Hadoop/HDFS/YARN commands are executed through
`backend/integrations/hadoop/wsl_adapter.py` using `wsl.exe` argument arrays.

Configuration lives in `configs/hadoop.yaml`, `.env` and `.env.example`
(`HADOOP_EXECUTION_MODE=wsl`, `WSL_HADOOP_HOME`, `WSL_JAVA_HOME`,
`WSL_HADOOP_CONF_DIR`). Never put a Windows path in a `WSL_*` variable.

The app reports the components it can actually reach. HDFS/YARN only show as
available when their daemons are running inside WSL. Never claim Hadoop is
running unless `/api/v1/system/status` reports `hadoop_available: true`; when it
is unavailable the app honestly uses the local pandas fallback.

Start, stop or inspect the daemons with the project helper (from the project
root):

```
C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe scripts\hadoop_cluster.py start
C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe scripts\hadoop_cluster.py status
C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe scripts\hadoop_cluster.py stop
```

Do **not** use `sbin/start-dfs.sh` / `sbin/start-yarn.sh` from a transient
`wsl.exe` call: the daemons inherit that session and receive `SIGHUP` when it
exits, leaving HDFS/YARN unreachable. The helper launches every daemon with
`setsid`, waits for ports 9000/9866/8032/8042 and leaves HDFS safe mode when a
single-node cluster is waiting for replicas.

Windows reserves TCP range 7879-8178, which covers YARN's default 8032/8088.
That only blocks browser access through WSL localhost forwarding; the backend
probes Hadoop and runs jobs inside WSL, where those ports are reachable.

## Tests

Run the full suite before claiming changes are complete:

```
C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe -m pytest -q
```
