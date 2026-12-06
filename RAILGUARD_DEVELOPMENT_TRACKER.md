# RailGuard Development Tracker

> Sequential implementation of the approved 20-feature roadmap.
> Statuses: `PENDING` · `IN PROGRESS` · `IMPLEMENTED` · `TESTING` · `VERIFIED` · `BLOCKED`

## Project Snapshot (baseline before Feature 01)

- **Architecture**: Flask application factory (`backend/app/factory.py`) + SQLite (`backend/core/database.py`) + service layer (`backend/services`), Vite/React 19 SPA (`frontend/src`). Frontend proxies `/api/v1` to port 5000.
- **Storage**: `storage/raw`, `storage/processed`, `storage/quarantine`, `artifacts/reports`.
- **Existing APIs**: health, system status, uploads, datasets, cleaning, jobs, analytics, reports, pages.
- **Existing tests**: `tests/conftest.py` only (no test modules at baseline).
- **Startup**: backend `python serve.py` (port 5000), frontend `npm run dev -- --host 127.0.0.1 --port 3000`.
- **Technical debt observed**: legacy root-level one-off scripts; duplicated frontend trees (`frontend` is the active one, `frontend-react` is legacy); no profiling persistence table at baseline.

## Feature Status

| # | Feature | Status | Notes |
|---|---------|--------|-------|
| 01 | Intelligent Data Profiling | VERIFIED | Real column-level profiling engine, persisted profiles, API + UI + tests |
| 02 | Advanced Data Quality Rules Engine | VERIFIED | Persisted rule CRUD, built-in railway checks, real evaluation engine, weighted scoring, API + UI + tests |
| 03 | AI-Powered Anomaly Detection | VERIFIED | NumPy Isolation Forest + robust statistics, reason attribution, persisted runs, API + UI + tests |
| 04 | Data Lineage and Processing History | VERIFIED | Derived from real datasets/jobs/profiles/evaluations/anomaly runs/reports, layered graph, timeline, JSON/CSV export, API + UI + tests |
| 05 | Before vs After Quality Comparison | VERIFIED | Real persisted before/after quality snapshots, metric + issue + column deltas, run selector, API + UI + tests |
| 06 | Real Hadoop Distributed Processing | VERIFIED | Genuine Hadoop Streaming submission with real counters/YARN id/HDFS staging persisted, readiness + fallback honesty, API + UI + tests |
| 07 | Hadoop Cluster Monitoring | PENDING | |
| 08 | Advanced Job Orchestration | PENDING | |
| 09 | Real-Time Data Pipeline with Kafka | PENDING | |
| 10 | Visual ETL Pipeline Builder | PENDING | |
| 11 | Railway Network Intelligence Map | PENDING | |
| 12 | Railway Performance Analytics | PENDING | |
| 13 | Passenger Demand Forecasting | PENDING | |
| 14 | Operational Risk Intelligence | PENDING | |
| 15 | Role-Based Access Control | PENDING | |
| 16 | Audit Logs and Activity Tracking | PENDING | |
| 17 | Professional PDF and Excel Report Generator | PENDING | |
| 18 | Notification and Alert Center | PENDING | |
| 19 | Premium Enterprise Design System | PENDING | |
| 20 | Developer Infrastructure, API Documentation, Docker, Testing and CI/CD | PENDING | |

## Feature 01 — Intelligent Data Profiling

### Scope
- Genuine column-level profiling engine computed from the uploaded CSV.
- Type detection, missing analysis, duplicates, unique statistics, numeric statistics, IQR outliers, distributions.
- Persisted profiles (`dataset_profiles`) with file-mtime based cache invalidation.
- REST endpoint `GET /api/v1/datasets/<id>/profile`.
- React profiling UI integrated into the Datasets workspace.
- Automated tests.

### Implementation
- **Backend engine** `backend/services/profiling_service.py`:
  - Type detection: `integer`, `float`, `datetime`, `boolean`, `categorical`, `text`, `empty`, with railway schema hints (date/numeric/status/station/train_name).
  - Missing values reuse the shared null semantics from `quality_service.missing_mask`.
  - Duplicate rows via full-row equality; unique rows and per-column duplicate counts.
  - Numeric statistics: count, invalid, zeros, negatives, min, q1, median, mean, q3, max, std, IQR, skewness, kurtosis.
  - Outliers: 1.5 × IQR fences with bounds and sample values.
  - Distributions: numeric histograms, datetime month buckets, categorical/text top values.
  - Dataset summary: missing %, duplicates, unique rows, memory, type counts, warnings.
  - 250,000-row deterministic sampling cap with an explicit `sampled` flag and warning.
  - Profiles persisted per `(dataset_id, source)` and invalidated by file mtime.
- **API** `backend/api/v1/routes/profiling.py` (registered in the app factory):
  - `GET /api/v1/datasets/<dataset_id>/profile?source=original|cleaned&refresh=1`
  - 400 for invalid source, 404 for unknown dataset / missing cleaned output.
- **Database** `backend/core/database.py`:
  - New `dataset_profiles` table + index.
  - `dataset_service.delete_dataset` removes profile rows to respect the FK.
- **Frontend**:
  - `frontend/src/components/DataProfile.tsx` — summary chips, type badges, column browser, per-column statistics, distributions, outliers and warnings; loading, error/retry and empty states; original/cleaned toggle.
  - `frontend/src/services/api.ts` — profile types + `getDatasetProfile`.
  - `frontend/src/pages/DatasetsPage.tsx` — profile action in the dataset row and details modal, wide profile modal.
  - `frontend/src/components/ui.tsx` + `GlobalStyles.tsx` — reusable wide modal + `.profile-grid` layout.

### Files Created
- `backend/services/profiling_service.py`
- `backend/api/v1/routes/profiling.py`
- `frontend/src/components/DataProfile.tsx`
- `tests/test_profiling.py`

### Files Modified
- `backend/core/database.py`
- `backend/services/quality_service.py` (public `missing_mask` alias)
- `backend/services/dataset_service.py` (profile cleanup on delete)
- `backend/app/factory.py` (blueprint registration)
- `frontend/src/services/api.ts`
- `frontend/src/pages/DatasetsPage.tsx`
- `frontend/src/components/ui.tsx`
- `frontend/src/styles/GlobalStyles.tsx`
- `tests/conftest.py` (clean the new table between tests)
- `RAILGUARD_DEVELOPMENT_TRACKER.md`

### API Changes
- Added `GET /api/v1/datasets/<dataset_id>/profile` (new, additive; no existing route changed).

### Database Changes
- Added `dataset_profiles` table and `idx_profiles_dataset` index. Additive only; existing tables untouched.

### Tests & Results
- `tests/test_profiling.py` — 8 tests: real metrics, numeric stats + IQR outliers, cache/refresh, cleaned source, error handling, persistence + cascade delete, type detection, pure JSON-safe engine.
- Command: `python -m pytest -q`
- Result: **108 passed, 1 skipped** (the skip is the pre-existing Hadoop-integration test).
- Frontend: `npx tsc --noEmit` clean; `npm run build` succeeded (43 modules).

### End-to-End Verification
- Direct API on a real stored dataset: `200`, real row/column/missing/duplicate metrics and type counts.
- Proxy through Vite (`:3000`): `200` with `refresh=1`.
- Existing endpoints re-checked: `/health`, `/system/status`, `/datasets`, `/jobs`, `/analytics/overview`, `/reports` all `200`.
- Startup checks pass on ports 5000 and 3000.

### Known Limitations
- Profiles cap analysis at 250,000 rows (deterministic sample, clearly flagged) to protect request workers on very large uploads.
- Categorical vs. free-text detection is heuristic; railway schema hints improve accuracy for known columns.
- Outlier detection is IQR-based only in this feature (extended anomaly methods belong to Feature 03).

### Next
- Feature 02 — Advanced Data Quality Rules Engine (completed below).

---

## Feature 02 — Advanced Data Quality Rules Engine

### Scope
- Persisted, configurable rule definitions (built-in railway checks plus user-defined rules).
- Real evaluation of every enabled rule against the dataset contents.
- Six quality dimensions, severity-weighted scoring, per-rule violation samples.
- CRUD REST API, evaluation + history endpoints, and a dedicated Rules workspace in the UI.
- Automated tests.

### Implementation
- **Backend engine** `backend/services/quality_rules_service.py`:
  - Closed whitelist of rule types: `not_null`, `unique`, `numeric`, `allowed_values`, `regex`, `date`, `row_count_min`, `required_columns`, `duplicate_rows`, `comparison`.
  - Built-in catalogue seeded from `configs/quality_rules.yaml` (13 rules: row count, required columns, duplicate rows, not-null fields, status values, numeric fields, date fields, departure >= arrival).
  - Rule validation and sanitisation: dimensions, severities, tolerances, numeric ranges, allowed values, compiled regex patterns, date bounds, comparison columns/operators/modes.
  - Evaluation uses shared `quality_service.missing_mask` semantics; skips columns that are absent instead of failing them.
  - Real violation counts, percentages, offending-row samples, rule details and human-readable messages.
  - Severity weighting (`critical` 4 → `low` 1), per-dimension scores, severity counts, top failures and an overall weighted score.
  - Evaluations persisted in `rule_evaluations`; cache invalidated by source-file mtime or rule signature (rule ids, params, update timestamps); `refresh=1` forces recompute.
  - Built-in rules are editable for severity/tolerance/params/enabled but cannot be deleted or structurally rewritten.
- **API** `backend/api/v1/routes/quality_rules.py` (registered in the app factory):
  - `GET /api/v1/rules`, `GET /api/v1/rules/meta`, `POST /api/v1/rules`.
  - `GET|PUT|DELETE /api/v1/rules/<rule_id>`.
  - `GET /api/v1/datasets/<id>/rules/evaluation?source=original|cleaned&refresh=1`.
  - `GET /api/v1/datasets/<id>/rules/history?limit=N`.
- **Database** `backend/core/database.py`:
  - New `quality_rules` and `rule_evaluations` tables plus indexes.
  - `dataset_service.delete_dataset` removes evaluations for the dataset.
  - App factory seeds built-in rules once at startup.
- **Frontend**:
  - `frontend/src/pages/RulesPage.tsx` — dataset/source selector, run/re-run evaluation, score KPIs, dimension score bars, severity counts, full result table, result-detail modal with offending rows, recent-run history, dimension-filtered rule cards with enable/edit/delete actions.
  - Rule editor modal with type-aware parameter fields (numeric range, allowed values, regex, dates, row count, required columns, comparison).
  - `frontend/src/services/api.ts` — rule/evaluation types and API methods.
  - `frontend/src/styles/theme.ts` + `App.tsx` — new `Quality Rules` workspace route and navigation entry.
  - Loading, error/retry, empty and built-in-protection states throughout.

### Files Created
- `backend/services/quality_rules_service.py`
- `backend/api/v1/routes/quality_rules.py`
- `frontend/src/pages/RulesPage.tsx`
- `tests/test_advanced_rules_engine.py`

### Files Modified
- `backend/core/database.py`
- `backend/app/factory.py`
- `backend/services/dataset_service.py`
- `frontend/src/services/api.ts`
- `frontend/src/styles/theme.ts`
- `frontend/src/App.tsx`
- `tests/conftest.py`
- `RAILGUARD_DEVELOPMENT_TRACKER.md`

### API Changes
- Added the rule CRUD, metadata, evaluation and history endpoints listed above. Additive only; no existing route changed.

### Database Changes
- Added `quality_rules` and `rule_evaluations` tables with `idx_rules_dimension` and `idx_rule_evaluations_dataset` indexes (additive only).

### Tests & Results
- `tests/test_advanced_rules_engine.py` — 10 tests: built-in seeding, real violation counts, caching/refresh, custom rule CRUD changing evaluation outcomes, validation errors, built-in protection, missing-column skipping, persisted history, cleaned-source routing, parameter typing.
- Command: `python -m pytest -q`
- Result: **118 passed, 1 skipped** (pre-existing Hadoop integration skip).
- Frontend: `npx tsc --noEmit` clean; `npm run build` succeeded (44 modules).

### End-to-End Verification
- Real database: `13` built-in rules seeded and returned by `/api/v1/rules` (`200`).
- Real stored dataset (`railway_sample_dataset`, 20 rows): evaluation `200`, score `98.86`, 10 passed, 3 failed, 13 results, 6 dimension summaries.
- Vite proxy (`:3000`) evaluation with `refresh=1` and history both `200`.
- Live CRUD through the API: create `201`, update `200`, delete `200`, list returned to 13; unknown rule `404`; built-in delete `400`.
- Existing endpoints re-checked: `/health`, `/system/status`, `/datasets`, `/jobs`, `/analytics/overview`, `/reports` all `200`.

### Known Limitations
- Evaluation reads the complete source file; there is no sampling cap (profiling keeps its own 250k-row cap). Very large files make manual evaluation slower.
- Built-in definitions are seeded once; editing `configs/quality_rules.yaml` later does not rewrite already-seeded rows (their parameters remain user-tunable).
- Scheduled/continuous rule monitoring, alerting and notifications belong to later features (08/18).
- New rule types require code changes by design; custom SQL/expressions are intentionally not supported.

### Next
- Feature 03 — AI-Powered Anomaly Detection (completed below).

---

## Feature 03 — AI-Powered Anomaly Detection

### Scope
- A genuine per-row anomaly detector built on the actual dataset contents.
- Dependency-free NumPy Isolation Forest plus robust univariate signals.
- Explainable output: every flagged row lists the columns and values that triggered it.
- Persisted, cacheable analysis runs with history.
- REST API, dedicated Anomaly Detection workspace, and automated tests.

### Implementation
- **Detection engine** `backend/services/anomaly_service.py`:
  - NumPy Isolation Forest (100 trees, 256-row subsample, deterministic seed) with standard path-length scoring. No scikit-learn/scipy dependency was added.
  - Robust univariate signals: modified z-scores (MAD/IQR/std fallbacks) for numeric and timestamp columns, invalid numeric/date values, rare categorical categories, and missing values in otherwise-complete columns.
  - Three selectable methods: `hybrid` (default), `isolation_forest`, `statistical`; three sensitivities (`low`, `medium`, `high`) controlling contamination, z threshold, rarity and missingness tolerance.
  - Honest fallback: below 8 rows or without varying numeric/date columns the hybrid run reports `method_used = statistical`; `isolation_forest` alone returns a clear `400` instead of pretending to run.
  - Deterministic 50,000-row analysis cap for large files, with sampled runs reported explicitly.
  - Per-row risk score, Isolation Forest score, reasons with scores, and a feature-level signal summary.
  - Analysis runs persist in `anomaly_runs`; cache signature = source file mtime + method + sensitivity, and `refresh=1` recomputes.
  - Dataset deletion removes its stored anomaly runs.
- **API** `backend/api/v1/routes/anomalies.py` (registered in the app factory):
  - `GET /api/v1/anomalies/meta`
  - `GET /api/v1/datasets/<id>/anomalies?source=original|cleaned&method=...&sensitivity=...&refresh=1`
  - `GET /api/v1/datasets/<id>/anomalies/history?limit=N`
- **Database** `backend/core/database.py`:
  - New `anomaly_runs` table plus `idx_anomaly_runs_dataset` index (additive only).
- **Frontend**:
  - `frontend/src/pages/AnomalyPage.tsx` — dataset/source selector, method and sensitivity controls, run/re-run, KPI cards (anomalies, analysed rows, mean/max risk, model actually used), detection notes, contributing-column chips, flagged-record table, and a detail modal showing every signal plus the full row.
  - Persisted recent-run history with method, sensitivity, row counts, anomaly counts and rates.
  - `frontend/src/services/api.ts` — anomaly types and API methods.
  - `frontend/src/styles/theme.ts` + `App.tsx` — new `Anomaly Detection` workspace route and navigation entry.
  - Loading, error/retry, empty, cached/fresh and stale-settings states.

### Files Created
- `backend/services/anomaly_service.py`
- `backend/api/v1/routes/anomalies.py`
- `frontend/src/pages/AnomalyPage.tsx`
- `tests/test_anomaly_engine.py`

### Files Modified
- `backend/core/database.py`
- `backend/app/factory.py`
- `backend/services/dataset_service.py`
- `frontend/src/services/api.ts`
- `frontend/src/styles/theme.ts`
- `frontend/src/App.tsx`
- `tests/conftest.py`
- `RAILGUARD_DEVELOPMENT_TRACKER.md`

### API Changes
- Added the anomaly metadata, detection and history endpoints listed above. Additive only; no existing route changed.

### Database Changes
- Added the `anomaly_runs` table and `idx_anomaly_runs_dataset` index (additive only). Test cleanup now clears anomaly runs between tests.

### Tests & Results
- `tests/test_anomaly_engine.py` — 8 tests: metadata, injected-outlier detection with real reasons, honest statistical fallback on the 4-row fixture, rare-category and missing-value signals, cache vs `refresh=1` vs sensitivity change, persisted history, cleaned-source routing and honest 404, and validation errors (source/method/sensitivity/unknown dataset/Isolation Forest minimum).
- Command: `python -m pytest -q`
- Result: **126 passed, 1 skipped** (pre-existing Hadoop integration skip).
- Frontend: `npx tsc --noEmit` clean; `npm run build` succeeded (45 modules).

### End-to-End Verification
- Real database: `/api/v1/anomalies/meta` returned methods, sensitivities and the 8-row Isolation Forest minimum.
- Real stored dataset (`railway_sample_dataset`, 20 rows): direct run `200`, method `hybrid`, model fitted, 6 anomalies (30%), mean risk 58.33, max risk 100; top row carried extreme-timestamp, invalid-value and passenger-count reasons.
- Vite proxy (`:3000`): detection with `refresh=1` `200`; history `200` with 2 persisted runs; `statistical`/`high` run `200` with its own results.
- Existing endpoints re-checked: `/health`, `/system/status`, `/datasets`, `/jobs`, `/analytics/overview`, `/reports`, `/rules`, `/rules/meta` all `200`; frontend root and the new page module served `200`.

### Known Limitations
- Isolation Forest needs at least 8 rows and a varying numeric/date column; small files fall back to robust statistics (reported honestly).
- Contamination is a fraction of rows, so the model-only flag count on very small datasets can round to zero; statistical signals still surface problems.
- Reasons explain the triggering signals (extreme value, rare category, invalid/missing cell, model isolation); they are not SHAP-style feature attributions.
- Analysis is capped at 50,000 rows for responsiveness; sampled runs are labelled and counts refer to the analysed sample.
- No deep-learning/GPU model or external ML service was introduced, to keep the stack dependency-free and reproducible.

### Next
- Feature 04 — Data Lineage and Processing History (completed below).

---

## Feature 04 — Data Lineage and Processing History

### Status
**VERIFIED**

### Scope
- Trace every dataset from its original upload through cleaning runs, analyses and reports.
- Show a layered lineage graph, a full processing timeline, file inventory and transformation details.
- Derive everything from records the application already persists; never invent events.
- REST API, dedicated Data Lineage workspace, JSON/CSV export and automated tests.

### Implementation
- **Lineage engine** `backend/services/lineage_service.py`:
  - Derives the graph from the authoritative `datasets`, `jobs`, `dataset_profiles`, `rule_evaluations`, `anomaly_runs` and `reports` tables plus real files on disk. No parallel events table was added, so the history cannot drift from what actually happened and existing datasets get lineage without a backfill.
  - Node graph: original source file → cleaning job → cleaned output and/or quarantine file → profile/rules/anomaly analysis nodes → report nodes. Each node carries `depth`, type, status, timestamp and metadata.
  - Analyses attach to the cleaned output that existed when they ran (by timestamp) or to the original source; reports attach to their job's output when available, otherwise to the latest output/source.
  - Transformations report rows in/out, rows removed, duplicates, missing/invalid handling, quarantine counts, operations applied, quality before/after and delta, execution mode, Hadoop app id and errors.
  - Events cover upload, job queued/started/completed/failed/cancelled, profile generated, rules evaluated, anomaly run and report generated, newest first.
  - Files expose only basenames, sizes, mtimes, row/column counts and existence; server paths never leave the backend.
  - Honest handling of missing job outputs/files and datasets whose cleaned file has no matching job record.
  - `meta()`, `get_lineage()`, `get_history()`, `global_history()`, `export_lineage()`.
- **API** `backend/api/v1/routes/lineage.py` (registered in the app factory):
  - `GET /api/v1/lineage/meta`
  - `GET /api/v1/datasets/<id>/lineage`
  - `GET /api/v1/datasets/<id>/lineage/history?limit=N&category=...`
  - `GET /api/v1/lineage/history?limit=N&category=...&dataset_id=...`
  - `GET /api/v1/datasets/<id>/lineage/export?format=json|csv`
  - `limit` is validated to 1–200; unknown categories/formats return `400`; unknown or deleted datasets return `404`.
- **Database**: no schema change. Feature 04 is deliberately derived from existing tables.
- **Frontend**:
  - `frontend/src/pages/LineagePage.tsx` — dataset selector, refresh and JSON/CSV export, KPI cards (runs, row flow, analyses, quality change), layered lineage graph by stage with parent references, category-filtered processing timeline, transformation table with detail modal, file inventory and analyses/reports lists, node-detail modal showing upstream/downstream, and loading/error/empty states.
  - `frontend/src/services/api.ts` — lineage types and API methods (`getLineageMeta`, `getDatasetLineage`, `getLineageHistory`, `getGlobalLineageHistory`, export URL).
  - `frontend/src/styles/theme.ts`, `App.tsx`, `Icons.tsx` — `Data Lineage` workspace route, navigation entry and `git-branch` icon.
  - `frontend/src/styles/GlobalStyles.tsx` — lineage canvas, stage columns and node-card styles.

### Files Created
- `backend/services/lineage_service.py`
- `backend/api/v1/routes/lineage.py`
- `frontend/src/pages/LineagePage.tsx`
- `tests/test_lineage.py`

### Files Modified
- `backend/app/factory.py`
- `frontend/src/services/api.ts`
- `frontend/src/styles/theme.ts`
- `frontend/src/App.tsx`
- `frontend/src/components/Icons.tsx`
- `frontend/src/styles/GlobalStyles.tsx`
- `RAILGUARD_DEVELOPMENT_TRACKER.md`

### API Changes
- Added the five lineage/history/export endpoints above. Additive only; no existing route changed.

### Database Changes
- None. Lineage and history are derived from existing tables and real files; no migration or backfill required.

### Tests & Results
- `tests/test_lineage.py` — 8 tests: metadata; upload-only baseline with private-path leak check; cleaning graph (`source → job → cleaned/quarantine`) and transformation metrics; analysis/report attachment to the real cleaned output; scoped/global history with limit and category validation; honest failed-job recording; JSON/CSV export and invalid format; deleted-dataset 404.
- Command: `python -m pytest -q`
- Result: **134 passed, 1 skipped** (pre-existing Hadoop integration skip).
- Frontend: `npx tsc --noEmit` clean; `npm run build` succeeded (46 modules).

### End-to-End Verification
- Backend restarted with the lineage blueprint; `/health` and `/system/status` `200`.
- Direct (`:5000`) and Vite proxy (`:3000`): `/lineage/meta` `200`; per-dataset lineage, scoped history, global history and JSON/CSV exports all `200`.
- Real persisted dataset with 3 runs (`test_dataset`): 2 completed + 1 failed, 1 report, 11 events, 7 nodes, 6 edges, 3 files; event types included upload, queued/started/completed/failed and report generated; original and cleaned files reported as present with real sizes.
- Leak check over the real payload found no `raw_path`/`cleaned_path` keys or Windows server paths.
- Existing endpoints re-checked: `/anomalies/meta`, `/rules`, `/reports`, `/jobs`, `/analytics/overview` remain available; both dev servers serve `200`.

### Known Limitations
- Lineage is derived, so it can only show work the database actually recorded. Records deleted outside the app (or datasets processed before those tables existed) can only be displayed to the extent of remaining rows; nothing is reconstructed or faked.
- `dataset_profiles` keeps only the latest profile per `(dataset_id, source)`, so profile history is current-state only. Rule evaluations and anomaly runs retain full history.
- File existence, size and mtime are read at request time; files removed from disk show as `missing` rather than being hidden.
- The graph is dataset/artefact-level lineage (file and analysis nodes), not column-level provenance.
- Global history scans the 500 most recent datasets; per-dataset history is unbounded apart from the `limit` parameter.
- Analysts see basenames only; full server paths are intentionally withheld.

### Next
- Feature 05 — Before vs After Quality Comparison (next).

---

## Feature 05 — Before vs After Quality Comparison

### Status
**VERIFIED**

### Scope
- Compare the quality of the original upload with what a completed cleaning run actually produced.
- Show metric deltas (quality score, completeness, missing, duplicates, invalid dates/numeric/categorical, rows).
- Show per-column missing-value changes, resolved/introduced issues, applied operations and the real run metadata.
- Support choosing any completed run, not only the latest.
- REST API, dedicated Before & After workspace and automated tests.

### Implementation
- **Comparison engine** `backend/services/comparison_service.py`:
  - Uses the quality snapshot the app already computed at upload time (`dataset.quality_json`) and the after-cleaning snapshot persisted with each completed job (`job.summary.quality_after`). No re-analysis of possibly overwritten output files, so metrics cannot drift between what the run reported and what the comparison shows.
  - Falls back to analysing the stored file only when a snapshot is genuinely absent; a missing file then produces an honest `409` instead of a fabricated result.
  - `METRIC_DEFINITIONS` / `ISSUE_DEFINITIONS` drive both the `meta` endpoint and the payload so labels, units and "better" direction stay consistent.
  - Metric deltas, percent improvement (direction-aware, `neutral` for row counts), and `improved`/`worsened`/`unchanged`/`info` states. Zero-baseline cases are handled explicitly rather than dividing by zero.
  - Row flow uses `total_records + duplicate_records` (the analysed row count including duplicates) for before/after/removed and per-column percentages.
  - Per-column missing values, fixed/introduced counts, unique counts and status; resolved/introduced issue counts; applied operations from the job summary.
  - Run block exposes requested mode vs actual execution mode, timings, Hadoop app id, duplicates/missing/quarantine counts, output and quarantine existence/size.
  - File blocks expose basenames, sizes, mtimes, row/column/cell counts and quality — never server paths.
  - Honest verdict/headline computed from the real score delta; `unavailable` when a snapshot has no score.
  - `comparison_meta()`, `get_comparison(dataset_id, job_id=None)`, `list_runs(dataset_id, limit)`.
- **API** `backend/api/v1/routes/comparison.py` (registered in the app factory):
  - `GET /api/v1/comparison/meta`
  - `GET /api/v1/datasets/<id>/comparison?job_id=...`
  - `GET /api/v1/datasets/<id>/comparison/runs?limit=N`
  - Unknown dataset/job or a job belonging to another dataset → `404`; no completed run, a non-completed job or a missing after-snapshot → `409`; `limit` outside 1–50 → `400`.
- **Database**: no schema change. Feature 05 is derived from existing `datasets.quality_json` and `jobs.summary_json`.
- **Frontend**:
  - `frontend/src/pages/ComparisonPage.tsx` — dataset and run selectors with comparable-run count, before/after score KPI cards (change, rows removed), a verdict callout, quality-dimension table with delta/percent/verdict, column-level missing-value table (fixed/added/percent/unique), run details with operations and file presence, issues-resolved table, a full cleaning-run list with unavailable runs marked and explained, plus loading/error/empty states.
  - `frontend/src/services/api.ts` — comparison types and methods (`getComparisonMeta`, `getDatasetComparison`, `getComparisonRuns`).
  - `frontend/src/styles/theme.ts`, `App.tsx`, `Icons.tsx` — `Before & After` workspace route, nav entry and `git-compare` icon.

### Files Created
- `backend/services/comparison_service.py`
- `backend/api/v1/routes/comparison.py`
- `frontend/src/pages/ComparisonPage.tsx`
- `tests/test_comparison.py`

### Files Modified
- `backend/app/factory.py`
- `frontend/src/services/api.ts`
- `frontend/src/styles/theme.ts`
- `frontend/src/App.tsx`
- `frontend/src/components/Icons.tsx`
- `RAILGUARD_DEVELOPMENT_TRACKER.md`

### API Changes
- Added the three comparison endpoints above. Additive only; no existing route changed.

### Database Changes
- None. Comparison reads the existing upload and job quality snapshots; no migration or backfill required.

### Tests & Results
- `tests/test_comparison.py` — 6 tests: metadata and metric direction contract; `409` before any run plus runs listing, unknown dataset `404` and limit validation; real before/after values matched against the persisted dataset/job snapshots (row flow 4→3, duplicate 1→0, per-column status change, no path leaks); two-run listing, latest-by-default and explicit `job_id` selection; failed-job and cross-dataset job rejection; honest behaviour after the cleaned file is deleted (snapshot still shown, `exists: false`).
- Command: `C:\Users\aryan\AppData\Local\Programs\Python\Python312\python.exe -m pytest -q`
- Result: **186 passed** (0 failed, 0 skipped).
- Frontend: `npx tsc --noEmit` clean; `npm run build` succeeded (47 modules).

### End-to-End Verification
- Backend restarted with the comparison blueprint (port 5000); `/health` and `/system/status` `200`.
- Direct (`:5000`) and Vite proxy (`:3000`): `/comparison/meta` `200`; frontend root and `ComparisonPage.tsx` module served `200`.
- Real persisted dataset (`sample`): 2 completed runs; comparison returned verdict `improved`, headline "Quality score improved from 88.9 to 94.4 (+5.5 points)", rows 3→2, score 88.89→94.44, 8 metrics, 1 of 9 columns changed, 2 issues resolved, 0 introduced; original (251 B) and cleaned (198 B) files reported present with real sizes.
- Leak check over the real payload found no `raw_path`/`cleaned_path` keys and no Windows server paths.
- Existing endpoints re-checked: `/datasets`, `/jobs`, `/reports`, `/rules`, `/analytics/overview`, `/lineage/meta` all `200`; both dev servers serve `200`.

### Known Limitations
- Comparison is only available for completed cleaning runs whose job summary persisted an after snapshot; failed/incomplete runs are listed but honestly marked unavailable.
- The "before" side is the upload-time snapshot; later edits to the original file are not re-measured (the stored analysis is the source of truth). If no snapshot exists, the file is analysed on demand.
- Per-column detail covers missing values and uniqueness; it is not full column profiling (distributions/outliers live in Profiling and Anomaly Detection).
- Row-count changes include duplicate removal and quarantine, so "rows removed" is a net figure rather than a per-operation breakdown.
- Comparisons are point-to-point (one run vs the original), not a multi-run trend chart; the run list provides the history.
- Analysts see basenames only; full server paths are intentionally withheld.

### Next
- Feature 06 — Real Hadoop Distributed Processing (next).

---

## Feature 06 — Real Hadoop Distributed Processing

### Status
**VERIFIED**

### Scope
- Run cleaning as a genuine Hadoop Streaming MapReduce job (HDFS input staging, YARN-scheduled map/reduce containers, merged output retrieved to the cleaned dataset) rather than a local simulation.
- Persist what the cluster actually reported: YARN application id, tracking URL, launched map/reduce tasks, MapReduce counters, input/output bytes and HDFS staging paths.
- Expose readiness (can this dataset run now, and why not), run history and per-run inspection through the API and a dedicated workspace.
- Keep local fallback explicit: a job that could not reach the cluster must say so and must never be shown as distributed.
- Preserve the existing Jobs/Cleaning flows and add no schema change.

### Implementation
- **Hadoop runner** `backend/integrations/hadoop/hadoop_runner.py`:
  - Parses the real counter table printed by `hadoop jar` (`Launched map tasks`, `Map input records`, `Bytes Read`, shuffle errors, CPU/memory counters, …) into normalised snake_case keys, plus the streaming tracking URL.
  - Returns a `hadoop_run`-shaped block containing `hadoop_job_id`, `tracking_url`, `configured_reducers`, `num_mappers`, `num_reducers`, `input_bytes`, `output_bytes`, `output_rows`, the HDFS namespace paths (`base`/`input`/`input_file`/`output`) and the full counters dict.
  - Nothing is inferred: counters come from stdout at submission time (job logs are capped, so re-reading later would lose them).
- **Job lifecycle** `backend/services/job_service.py`:
  - Persists the real block in `jobs.summary_json.hadoop_run` for completed Hadoop runs and keeps the summary fields the rest of the app already reads.
  - On `HadoopUnavailable`, records `fallback_reason` and a `hadoop_run` block with `executed: false`, `engine: local_pandas`, empty counters and no HDFS paths; respects `HADOOP_ALLOW_LOCAL_FALLBACK` (re-raises when fallback is disabled).
  - Adds an honest "Falling back to local mode: …" log line.
- **Service** `backend/services/distributed_service.py`:
  - `meta()` — engine/description, execution modes, live cluster probe (HDFS/YARN/Java/Hadoop/streaming jar), settings (integration, fallback, reducers, timeout, namespace), capabilities and counter labels.
  - `readiness(dataset_id)` — real blockers (integration disabled, cluster unreachable, original file missing, no columns, another active job) plus an input plan; mapper count is explicitly a 128 MB block-size estimate and the real count comes from counters.
  - `list_runs(dataset_id, limit)` — every job that requested Hadoop, with distributed vs fallback counts; limit 1–100.
  - `job_detail(job_id, live)` — run block, output file existence/size/quality, counter rows, recent cluster log, and optional live `hdfs dfs -ls -R` of the job directory.
  - `hdfs_inventory(path)` — read-only HDFS listing restricted to `/railguard`, returning real permissions/owner/replication/size and totals; unavailable clusters report a reason instead of failing silently.
  - Payloads expose HDFS namespace paths only; Windows/local server paths are withheld.
- **API** `backend/api/v1/routes/distributed.py` (registered in the app factory):
  - `GET /api/v1/distributed/meta`
  - `GET /api/v1/distributed/readiness?dataset_id=...`
  - `GET /api/v1/distributed/runs?dataset_id=...&limit=N`
  - `GET /api/v1/distributed/hdfs?path=/railguard/jobs`
  - `GET /api/v1/jobs/<job_id>/distributed?live=1`
  - Missing `dataset_id` → `400`; unknown dataset/job → `404`; invalid limit or a path outside `/railguard` → `400`.
- **Database**: no schema change. Real run metadata lives in the existing `jobs.summary_json`; readiness/HDFS are live probes.
- **Frontend**:
  - `frontend/src/pages/DistributedPage.tsx` — cluster/Hadoop-run/fallback/reducer KPIs, dataset selector, readiness callout with blockers, "Run with Hadoop" with persisted-job polling (honest success vs fallback toast), HDFS inventory browser, Hadoop run history, and a run detail with map/reduce counts, YARN application, counters, HDFS staging, live directory verification, output/quality/download, fallback explanation and log excerpt.
  - `frontend/src/services/api.ts` — distributed types and methods (`getDistributedMeta`, `getDistributedReadiness`, `getDistributedRuns`, `getDistributedJob`, `getHdfsInventory`).
  - `frontend/src/styles/theme.ts`, `App.tsx` — `Distributed Processing` workspace route and nav entry (`cpu` icon), distinct from the Hadoop system monitor.

### Files Created
- `backend/services/distributed_service.py`
- `backend/api/v1/routes/distributed.py`
- `frontend/src/pages/DistributedPage.tsx`
- `tests/test_distributed.py`

### Files Modified
- `backend/integrations/hadoop/hadoop_runner.py`
- `backend/services/job_service.py`
- `backend/app/factory.py`
- `frontend/src/services/api.ts`
- `frontend/src/styles/theme.ts`
- `frontend/src/App.tsx`
- `frontend/src/pages/JobsPage.tsx` (typed the existing `Tabs` filter callback)
- `docs/api/openapi.yaml`
- `docs/api/api_reference.md`
- `RAILGUARD_DEVELOPMENT_TRACKER.md`

### API Changes
- Added the five distributed/hdfs/run-detail endpoints above. Additive only; existing job, cleaning and dataset routes are unchanged.

### Database Changes
- None. `jobs.summary_json` gains a `hadoop_run` block (and `fallback_reason` for fallbacks) on new jobs; existing rows remain readable without backfill.

### Tests & Results
- `tests/test_distributed.py` — 6 tests:
  - Counter/tracking parser against the exact `hadoop jar` text (map/reduce, records, bytes, CPU, shuffle errors; non-counter lines excluded).
  - Metadata contract and live cluster probe honesty.
  - Readiness with real dataset values and a monkeypatched unreachable cluster (blocker surfaced), missing/unknown dataset handling.
  - Run-limit validation, dataset-scoped empty history, HDFS namespace guard and inventory shape.
  - Local-fallback honesty (forced `HadoopUnavailable`): `executed: false`, `local_pandas`, reason persisted, empty counters, local job distinction, unknown job `404`.
  - Real Hadoop Streaming end-to-end (skipped only when HDFS/YARN are genuinely unreachable): readiness ready, completed Hadoop job, YARN id, counters, HDFS input/output, live listing, run listing, no path leaks.
- Command: `C:\Users\aryan\AppData\Local\Programs\Python\Python312\python.exe -m pytest -q`
- Result: **230 passed, 1 skipped** (the skip is the pre-existing honest "cluster is available" integration skip; the real-Hadoop test in `test_distributed.py` ran).
- Frontend: `npx tsc --noEmit` clean; `npm run build` succeeded (61 modules).

### End-to-End Verification
- Hadoop 3.5.0 cluster started via `scripts/hadoop_cluster.py start`; `/api/v1/system/status?refresh=1` reported `hadoop_available: true` before the run.
- Backend restarted with the distributed blueprint; frontend dev server on 3000.
- Real API run on persisted dataset `80777f3173f6400197108daf9b32fbbf`: job `c4aca153848f43b98e57045cade06115` completed in **100.556 s** with `execution_mode=hadoop`, YARN `job_1796534817978_0004`, 2 map / 2 reduce tasks, 377 B read / 99 B written, 55 counter rows, output 194 B with quality 88.89, tracking URL persisted; live HDFS listed the input file, `_SUCCESS` and both `part-*` outputs.
- `/distributed/runs` reported 3 Hadoop runs (3 distributed, 0 fallback); `/distributed/hdfs` listed 78 entries / 43 files / 26,182 B.
- Leak check: no `raw_path`/`cleaned_path` keys and no Windows paths in the payload.
- Direct (`:5000`) and Vite proxy (`:3000`): distributed meta/readiness/runs/job-detail all `200`; root and `DistributedPage.tsx` module `200`.
- Existing endpoints re-checked direct and proxied: `/datasets`, `/jobs`, `/reports`, `/rules`, `/analytics/overview`, `/lineage/meta` all `200`.

### Known Limitations
- Runs created before this feature do not have persisted counters/YARN metadata; they are still listed honestly with whatever the job row recorded. No backfill is attempted.
- The mapper count in readiness is an estimate from the default 128 MB block size; the real split/task count comes from the cluster counters after submission.
- HDFS browsing is read-only and restricted to `/railguard`; it does not expose the whole filesystem.
- The YARN tracking URL is stored as reported by the cluster (e.g. `host:8088`); Windows reserves 7879–8178, so a browser on the Windows host may not open it even though the job ran inside WSL.
- Single-node local cluster: "distributed" means genuine HDFS + YARN MapReduce execution, not multi-machine parallelism.
- No live cross-process cancel of a running `hadoop jar`; cancellation behaviour remains the existing job-level semantics.

### Next
- Feature 07 — Hadoop Cluster Monitoring (next).

---

## Regression Log

- **Feature 01**: full suite `108 passed, 1 skipped`; all existing API endpoints verified `200`. No regressions detected.
- **Feature 02**: full suite `118 passed, 1 skipped`; existing endpoints and both dev servers verified `200`. No regressions detected.
- **Feature 03**: full suite `126 passed, 1 skipped`; existing endpoints, both dev servers and the new anomaly endpoints verified `200`. No regressions detected.
- **Feature 04**: full suite `134 passed, 1 skipped`; existing endpoints, both dev servers and all lineage/history/export endpoints verified `200`. No regressions detected.
- **Feature 05**: full suite `186 passed`; existing endpoints, both dev servers and all comparison endpoints verified `200`. No regressions detected.
- **Feature 06**: full suite `230 passed, 1 skipped` (real Hadoop test executed); a real Hadoop Streaming job completed through the API with counters/YARN id/HDFS verified, distributed endpoints `200` direct and proxied, existing endpoints `200`. No regressions detected.

