# Railway Data Quality System

## Overview

A comprehensive enterprise platform for railway data quality management, cleaning, and analytics. The system processes CSV datasets through MapReduce pipelines or local processing fallbacks, providing data quality insights, cleaning operations, and railway-specific analytics.

## Features

### Data Processing
- CSV file upload and validation
- Hadoop MapReduce integration via YARN/HDFS
- Local processing fallback with pandas
- Deduplication and duplicate detection
- Missing value imputation and handling
- Date format validation and normalization
- Data type conversion and outlier detection

### Quality Analytics
- Missing value analysis and reporting
- Duplicate record detection and removal
- Date format validation
- Data type consistency checks
- Quality scoring and metrics

### Railway Analytics
- Average delay analysis by train
- Passenger distribution by station
- Platform utilization analysis
- Train status distribution
- Temporal patterns and trends

### Reporting & Export
- Quality reports in multiple formats
- CSV export of cleaned data
- Visual charts and graphs
- Historical processing records

## Architecture

The system is a **modular monolith** with enforced layers:

1. **Frontend**: React 19 + Vite single-page app (the legacy Jinja screens remain available)
2. **Backend**: Flask application factory with REST `/api/v1`, services, and integrations
3. **Data Engine**: Hadoop Streaming through a WSL adapter, with an honest local pandas fallback

### Technology Stack
- **Backend**: Python 3.12, Flask 3, Waitress, pandas
- **Processing**: Hadoop 3.5 MapReduce/Streaming (optional), local pandas engine
- **Storage**: SQLite (WAL) for metadata, local filesystem for datasets and artefacts
- **Containerization**: Docker, Docker Compose
- **Testing**: pytest, architecture/contract tests

### Documentation
- [Enterprise readiness matrix](docs/engineering/master-checklist.md) — 25 categories with R/C/O/N classification
- [Transformation roadmap](docs/engineering/roadmap.md) — milestones and verification gates
- [Architecture](docs/architecture/system_architecture.md) — HLD, LLD, data flow, capacity, Hadoop design
- [API contract](docs/api/openapi.yaml) and [API reference](docs/api/api_reference.md)
- [Authentication and authorisation](docs/security/authentication.md)
- [Architecture decision records](docs/adr/README.md)
- [Milestone 1 report](docs/reports/M1-architecture.md)

> **Security note:** every `/api/v1` route requires a Supabase access token.
> Accounts must be on the backend allow-list; roles are server-derived. Configure
> Supabase before exposing the app — see
> [Authentication](docs/security/authentication.md). Local development and the
> private-LAN Docker deployment are supported, and production-like profiles
> refuse to start with an unsafe or incomplete auth configuration.

## Quick Start

### Saved Local State on Windows

Use the saved state when you want the project to start exactly as left:

```bat
START_PROJECT.bat
```

The launcher loads `.env`, reuses `database/railguard.db`, `storage/`, and `artifacts/reports/`, and opens `http://127.0.0.1:5000/`. Do not delete those paths, `templates/`, `static/`, or `configs/`.

To snapshot the current UI/data state, run `SAVE_STATE.bat`. To restore the saved snapshot, run `RESTORE_STATE.bat` and type `YES`.

### Prerequisites
- Python 3.11 or higher
- Docker (optional, for Hadoop integration)
- SQLite, which ships with Python - no separate database server is required

> **Database backend:** SQLite in WAL mode is the default for the local
> single-node deployment and is created automatically on first startup. A
> PostgreSQL metadata store is also implemented (ADR-0008): set `DATABASE_URL`
> and apply the versioned migrations with `python scripts/migrate_database.py`.
> See [DEPLOYMENT.md](DEPLOYMENT.md) and the
> [PostgreSQL migration guide](docs/operations/postgresql_migration.md).

### Installation
```bash
# Clone the repository
git clone https://github.com/railway-data-quality/railway-dq-system.git

# Install dependencies
cd railway-data-quality-system
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env with your configuration

# Initialize the database
# SQLite schema is created automatically on first startup; no separate server

# Start the development server
flask run

# Access the application
# Frontend: http://localhost:5000
# API: http://localhost:5000/api/v1
```

### Docker Development
```bash
# Copy .env.example to .env and fill in the production values first.
docker compose build
docker compose up -d
# Access through nginx: http://localhost:8080 (HTTP_PORT; 80 if unset)
# Health: /health, readiness: /ready
```
The backend container listens on `127.0.0.1:5000` only; all external traffic
goes through nginx. Full steps, verification and rollback are in
[DEPLOYMENT.md](DEPLOYMENT.md).

### Hadoop Integration

On Windows the backend runs outside WSL while Hadoop runs inside WSL2. The
backend never calls Linux binaries directly; it uses the WSL adapter
(`backend/integrations/hadoop/wsl_adapter.py`) and the settings in
`configs/hadoop.yaml` / `.env`.

Default local configuration:

```dotenv
HADOOP_EXECUTION_MODE=wsl
WSL_DISTRO=Ubuntu
WSL_USER=ubuntu
WSL_HADOOP_HOME=/home/ubuntu/bigdata/hadoop-3.5.0
WSL_JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
WSL_HADOOP_CONF_DIR=/home/ubuntu/bigdata/hadoop-3.5.0/etc/hadoop
```

Start the daemons inside WSL with the project helper (the NameNode must be
formatted once):

```powershell
python scripts/hadoop_cluster.py start
python scripts/hadoop_cluster.py status
python scripts/hadoop_cluster.py stop
```

The helper starts NameNode, DataNode, ResourceManager and NodeManager with
`setsid` so they survive the launching `wsl.exe` session, waits for their RPC
ports, and leaves HDFS safe mode when a single-node cluster is waiting for
replicas. Starting them through `sbin/start-dfs.sh` / `sbin/start-yarn.sh` from
a transient WSL session is what caused the old `Connection refused` errors:
the daemons received `SIGHUP` and exited with the session.

Then start the application. Settings reports the real state of Hadoop, HDFS,
YARN and the Streaming jar; if HDFS/YARN are not reachable the app falls back to
local processing and records that in the job.

Windows reserves TCP ports 7879-8178, which includes YARN's default 8032/8088.
This only affects opening YARN's UI from a Windows browser through WSL
localhost forwarding; the backend probes and executes Hadoop inside WSL, where
the ports are reachable.

## API Usage

### Upload a Dataset
```bash
curl -X POST -F "file=@data.csv" http://localhost:5000/api/v1/uploads
```

### Start Processing
```bash
curl -X POST -H "Content-Type: application/json" \
  -d '{"mode": "local"}' http://localhost:5000/api/v1/processing/start
```

### Check Job Status
```bash
curl -X GET http://localhost:5000/api/v1/processing/{job_id}
```

### Download Cleaned Data
```bash
curl -X GET http://localhost:5000/api/v1/uploads/cleaned_dataset.csv
```

## Development

### Running Tests
```bash
pytest
pytest --cov=backend
```

### Code Style
```bash
black .
isort .
pylint backend/
```

### Docker Compose
```bash
docker-compose up --build
docker-compose down
```

## Contributing

Please read the [Contributing Guide](CONTRIBUTING.md) before making contributions.

### Development Setup
1. Fork the repository
2. Create a feature branch
3. Install dev dependencies: `pip install -r requirements-dev.txt`
4. Run tests: `pytest`
5. Code style: `black . && isort . && pylint backend/`
6. Commit with descriptive message
7. Push and create Pull Request

### Code of Conduct
This project follows the [Code of Conduct](CODE_OF_CONDUCT.md). Please review it before contributing.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Contact

- **Repository**: https://github.com/railway-data-quality/railway-dq-system
- **Issues**: https://github.com/railway-data-quality/railway-dq-system/issues
- **Documentation**: https://railway-dq-system.readthedocs.io