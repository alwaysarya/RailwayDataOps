# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Staging release candidate: tenant isolation, PostgreSQL path, observability and
release gates.

### Added
- Per-dataset ownership (`datasets.owner_id`) enforced in the service layer for
  datasets, jobs, reports, profiles, evaluations, anomaly runs and lineage;
  cross-user access returns `404`, legacy rows are administrator-only, and every
  administrator override is written to the `railguard.audit` log.
- PostgreSQL migration pipeline (`0001_initial_schema.sql`, `scripts/migrate_database.py`)
  with transactional import, checksum verification and guarded rollback.
- Prometheus-compatible `/metrics` endpoint, JSON log format (`LOG_FORMAT=json`)
  and bounded limit/offset pagination on list endpoints.
- Graceful shutdown: `SIGTERM` drains HTTP requests and job threads, then closes
  the database pool.
- Playwright browser, responsive and structural accessibility suites; CI jobs for
  browser tests, PostgreSQL, container builds and image scans.
- Operations runbook and a disposable PostgreSQL acceptance procedure.

### Changed
- Container hardening: read-only root filesystems, `cap_drop: ALL`,
  `no-new-privileges`, resource limits and a loopback-only backend port.
- `pytest` moved out of the runtime requirements into `requirements-dev.txt`, so
  the production image no longer ships the test framework.

### Fixed
- Duplicate processing of a foreign dataset returned `500` instead of `404`.
- Card and empty-state headings now follow a valid document outline (`h1` → `h2`).

## [1.1.0] - 2024-01-15
### Added
- Hadoop YARN integration
- HDFS client operations
- Quality rule engine
- Analytics dashboard

### Changed
- Improved UI responsiveness
- Enhanced error handling
- Updated dependencies

### Fixed
- Memory leak in processing pipeline
- Race condition in job scheduler

## [1.0.0] - 2023-12-01
### Added
- Initial release
- CSV upload and validation
- Basic data cleaning
- Local processing engine
- Basic analytics dashboard

### Changed
- N/A

### Fixed
- N/A