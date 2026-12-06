# RailGuard Preservation Inventory

Audit date: 2026-12-06  
Scope: static, read-only source and Git review before the approved small documentation/configuration corrections. No tests or services had been run at the time of the audit. The regression checks recorded in this continuation were run after the corrections.

## Status key and evidence limits

- **COMPLETE** — implemented in the current source and supported by the existing project tracker. Unless explicitly stated in the current verification section, this is not a fresh end-to-end verification.
- **PARTIAL** — some implementation exists, but the full capability is not present or not demonstrated by this source review.
- **MISSING** — no implementation was found in the active project source or the existing development tracker marks it pending.
- **BROKEN** — a reproducible failure was confirmed. No runtime feature failure was established in the initial read-only audit.

Source presence, historical test results, and fresh test results are kept distinct throughout this inventory.

## Project architecture

| Area | Existing implementation |
|---|---|
| Active frontend | React 19 + TypeScript + Vite SPA under `frontend/`; Vite proxies API and health paths to Flask. |
| Legacy frontend | `frontend-react/` is a separate Create React App project with its own older dependency set; it is not the active app started by the project instructions. |
| Backend | Flask application factory in `backend/app/factory.py`, served through `serve.py`/Waitress. API handlers are organized as Flask blueprints. |
| Services and data processing | `backend/services/` contains application services; `data_engine/` contains ingestion, validation, cleaning, analytics, local/Hadoop engines, jobs, and MapReduce code. |
| Persistence | SQLite metadata through `backend/core/database.py`; file storage is organized under `storage/`, with reports under `artifacts/`. |
| Hadoop | HDFS/YARN integration under `backend/integrations/hadoop/`, with WSL execution mediated by `wsl_adapter.py`. Availability is probed and the app has a local processing path. |
| Other interfaces | Flask templates in `templates/` and legacy static assets in `static/` remain in the repository. They are separate from the active React SPA. |
| Tests and operations | Backend tests in `tests/`; project scripts, configuration, Docker assets, API documentation, and operational/security documentation are present. |

## Frontend routes and pages

Navigation uses hash routing through `AppContext` and the page map in `frontend/src/App.tsx`.

| Page id | Page/component | Existing capability | Status |
|---|---|---|---|
| `dashboard` | `DashboardPage` | Live overview, datasets, jobs, quality metrics, charts, quick actions, lazy railway-network visual. | COMPLETE |
| `analytics` | `AnalyticsPage` | Dataset/source selection and backend-derived analytics charts with empty states. | COMPLETE |
| `upload` | `UploadPage` | CSV drag/drop and picker, client checks, API upload, result/error states. Progress is indeterminate, not byte-level. | PARTIAL |
| `datasets` | `DatasetsPage`, `DataProfile` | Search/filter, dataset details and previews, profiling, deletion, original/cleaned downloads. | COMPLETE |
| `cleaning` | `CleaningPage` | Cleaning configuration, preview, before/after display, local/Hadoop job launch. | COMPLETE |
| `rules` | `RulesPage` | Rule list/editor, enable/edit/delete, real evaluation, history and samples. | COMPLETE |
| `anomalies` | `AnomalyPage` | Dataset analysis, method/sensitivity controls, results and history. | COMPLETE |
| `lineage` | `LineagePage` | Dataset lineage graph, history, filters and JSON/CSV export. | COMPLETE |
| `comparison` | `ComparisonPage` | Persisted run selection and before/after quality, dimension, column and issue comparisons. | COMPLETE |
| `jobs` | `JobsPage` | Job filtering, detail, cancellation, output download. | COMPLETE |
| `distributed` | `DistributedPage` | Readiness, distributed run details, HDFS inventory and Hadoop job launch. | COMPLETE |
| `cluster` | `ClusterPage` | Cluster overview, node and YARN application monitoring. | COMPLETE |
| `reports` | `ReportsPage` | Report creation, listing, detail and download. Formats are backend-supported formats; no Excel capability was established in this audit. | PARTIAL |
| `mapreduce` | `MapReduceVisualizer` | Mapper/shuffle/reducer visualization derived from job progress. | COMPLETE |
| `hadoop` | `HadoopClusterMonitor` | System-reported Hadoop/HDFS/YARN status and refresh. | COMPLETE |
| `timeline` | `ActivityTimeline` | Timeline assembled from dataset, job and report records. This is not a dedicated immutable audit-log subsystem. | PARTIAL |
| `settings` | `SettingsPage` | System and health diagnostics plus UI preferences such as theme. | COMPLETE |
| `about` | `AboutPage` | Product and architecture information with live system status. | COMPLETE |
| `commands` | `CommandsPage` in `App.tsx` | Keyboard shortcut help and navigation. | COMPLETE |

Existing shell components include `Sidebar`, `Topbar`, `CommandPalette`, `PageTransition`, `Toasts`, `Background`, and shared `ui.tsx` controls. Context state includes hash navigation, theme, toasts, user-shaped local state, sidebar/mobile navigation, search, and command-palette state. The stored/default user state is not evidence of backend authentication.

## Backend API route inventory

The Flask factory registers the following route groups. These are route families, not a replacement API contract; the existing response envelopes and service behavior are to be preserved.

| Route family | Existing endpoints / functions |
|---|---|
| Health | `/health`, `/ready`, `/live` |
| System | `/api/v1/system/status`, `/api/v1/system/overview` |
| Uploads | `POST /api/v1/uploads` |
| Datasets | `/api/v1/datasets`, dataset detail/quality/preview, original and cleaned downloads, delete, profile |
| Cleaning | `POST /api/v1/cleaning/preview` |
| Jobs | list/create, detail, cancel, output download under `/api/v1/jobs` |
| Analytics | `/api/v1/analytics/overview`, `/api/v1/analytics/charts` |
| Reports | create/list/detail/download under `/api/v1/reports` |
| Quality rules | rule list/meta/create/detail/update/delete; dataset evaluation/history under `/api/v1` |
| Anomalies | metadata, dataset runs and history under `/api/v1` |
| Lineage | metadata, dataset graph/history/export and global history under `/api/v1` |
| Comparison | metadata and dataset comparison/run history under `/api/v1` |
| Distributed processing | metadata, readiness, run list/detail and HDFS inventory under `/api/v1` |
| Cluster monitoring | metadata, overview, nodes and applications under `/api/v1/cluster` |
| Legacy page routes | Flask-rendered root, dashboard, upload, datasets, cleaning, jobs, analytics, reports, settings, about and detail pages |

## Components, design, animation, charts, and assets

- Shared UI primitives and SVG charts are in `frontend/src/components/ui.tsx`; icons are hand-authored inline SVGs in `Icons.tsx`.
- Styling and tokens are in `GlobalStyles.tsx`, `theme.ts`, and `charts.ts`; both light and dark themes and responsive layouts exist.
- GSAP/ScrollTrigger are centralized in `src/lib/motion.ts`; `PageTransition` and `Reveal` use GSAP. Lenis is integrated by `useSmoothScroll.ts` and disabled for reduced motion. CSS also has reduced-motion rules.
- Three.js is used by `components/three/RailNetwork.tsx`, lazy-loaded from the dashboard, with a static fallback and lifecycle cleanup paths in source.
- Existing diagrams are the five original SVG files in `frontend/public/assets/`: `distributed-flow.svg`, `quality-rings.svg`, `rail-network-map.svg`, `station-architecture.svg`, and `tracks-perspective.svg`. Current page references are recorded in `RAILGUARD_VISUAL_ASSET_MANIFEST.md`.
- No raster photography was found. The previous asset manifest records an image-generation attempt that did not produce raster assets.

## Dependencies

- Active frontend runtime dependencies: React, React DOM, Three.js, GSAP, and Lenis.
- Active frontend development dependencies: Vite, React plugin, TypeScript, React type packages, and Three.js type packages.
- The active app has no React Router, charting framework, Tailwind, or CSS-in-JS dependency; it uses hash routing, SVG charts and the existing stylesheet/primitives.
- The separate legacy CRA app has its own React 18, React Router, Chart.js, Axios, Bootstrap and react-scripts dependencies. Do not treat these as dependencies of the active app.
- Backend requirements include Flask, pandas, reportlab, PyYAML, Waitress and pytest; security and development requirements are separate files.

The 20 requested technology decisions remain documented in `RAILGUARD_TECHNOLOGY_DECISIONS.md`; this continuation did not add or remove packages.

## Functional feature classification

| Feature | Status | Audit note |
|---|---|---|
| CSV upload, server validation and dataset persistence | COMPLETE | Present in active UI/API/service source; fresh workflow verification is reported below. |
| Data profiling and dataset preview/download/delete | COMPLETE | UI and API/service implementation present. |
| Cleaning and quality calculations | COMPLETE | Existing processing pipeline and preview/job workflow present. |
| Duplicate, missing-value and date handling | COMPLETE | Existing data-engine transformations and validators are present. |
| Analytics, charts and dashboard metrics | COMPLETE | UI consumes API responses; no fake replacement metrics were introduced by this continuation. |
| Quality rule CRUD/evaluation and anomaly analysis | COMPLETE | Existing rule and anomaly services, API routes, pages, and tests are present. |
| Lineage and before/after comparison | COMPLETE | Existing persisted service/API/UI implementations are present. |
| Jobs, reports, MapReduce and distributed/Hadoop views | COMPLETE | Existing UI, API, services, and processing integrations are present; live Hadoop availability remains environment-dependent. |
| Theme, responsive shell, command palette and visual transitions | COMPLETE | Implemented in active frontend source. Browser appearance was not manually inspected in this continuation. |
| Authentication and authorization | PARTIAL | Frontend user state exists; no backend authentication/RBAC implementation was found in the registered API routes. |
| Upload transfer progress | PARTIAL | Upload state is shown, but the progress indicator is indeterminate rather than reporting transferred bytes. |
| Dedicated audit log | MISSING | The activity page aggregates persisted records; no distinct audit-log subsystem was identified. |
| Kafka streaming, visual ETL builder, forecasting, operational risk, RBAC and notification center | MISSING | These remain pending in the existing development tracker or were not found in active source. |
| Excel report export | MISSING | No Excel format was established in the current API/UI review. |

No feature was classified **BROKEN** solely from static inspection. A failure must be reproduced before using that status.

## Existing Git changes at audit start

The working tree was already dirty on branch `main` tracking `origin/main`. Exact path status from the initial audit:

**Modified:** `.env.example`; `.github/workflows/security-scan.yml`; `RAILGUARD_DEVELOPMENT_TRACKER.md`; `README.md`; `SECURITY.md`; `backend/api/v1/routes/datasets.py`; `backend/api/v1/routes/jobs.py`; `backend/app/extensions.py`; `backend/app/factory.py`; `backend/core/config.py`; `backend/core/database.py`; `backend/integrations/hadoop/hadoop_health.py`; `backend/integrations/hadoop/hadoop_runner.py`; `backend/integrations/hadoop/hdfs_client.py`; `backend/integrations/hadoop/wsl_adapter.py`; `backend/services/anomaly_service.py`; `backend/services/dataset_service.py`; `backend/services/job_service.py`; `backend/services/lineage_service.py`; `backend/services/quality_rules_service.py`; `backend/services/report_service.py`; `docs/api/api_reference.md`; `docs/api/openapi.yaml`; `docs/engineering/master-checklist.md`; `docs/engineering/roadmap.md`; `frontend/package-lock.json`; `frontend/package.json`; `frontend/src/App.tsx`; `frontend/src/components/ActivityTimeline.tsx`; `frontend/src/components/CommandPalette.tsx`; `frontend/src/components/HadoopClusterMonitor.tsx`; `frontend/src/components/Icons.tsx`; `frontend/src/components/MapReduceVisualizer.tsx`; `frontend/src/components/Sidebar.tsx`; `frontend/src/components/Topbar.tsx`; `frontend/src/components/ui.tsx`; `frontend/src/context/AppContext.tsx`; `frontend/src/hooks/Reveal.tsx`; `frontend/src/pages/AboutPage.tsx`; `frontend/src/pages/AnalyticsPage.tsx`; `frontend/src/pages/AnomalyPage.tsx`; `frontend/src/pages/CleaningPage.tsx`; `frontend/src/pages/DashboardPage.tsx`; `frontend/src/pages/DatasetsPage.tsx`; `frontend/src/pages/JobsPage.tsx`; `frontend/src/pages/LineagePage.tsx`; `frontend/src/pages/ReportsPage.tsx`; `frontend/src/pages/RulesPage.tsx`; `frontend/src/pages/SettingsPage.tsx`; `frontend/src/pages/UploadPage.tsx`; `frontend/src/services/api.ts`; `frontend/src/styles/GlobalStyles.tsx`; `frontend/src/styles/theme.ts`; `scripts/generate_sample_data.py`; `scripts/start_production.py`; `tests/security/test_security.py`.

**Deleted:** `.github/workflows/build.yml`; `.github/workflows/lint.yml`; `.github/workflows/tests.yml`.

**Untracked:** `.bandit`; `.github/dependabot.yml`; `RAILGUARD_TECHNOLOGY_DECISIONS.md`; `RAILGUARD_VISUAL_ASSET_MANIFEST.md`; `RAILGUARD_VISUAL_UPGRADE_TRACKER.md`; `backend/api/v1/downloads.py`; `backend/api/v1/routes/cluster.py`; `backend/api/v1/routes/comparison.py`; `backend/api/v1/routes/distributed.py`; `backend/core/csv_safety.py`; `backend/core/upload_validation.py`; `backend/integrations/hadoop/hadoop_command.py`; `backend/services/cluster_service.py`; `backend/services/distributed_service.py`; `docs/reports/M2-devsecops.md`; `docs/security/`; `frontend/public/`; `frontend/src/components/PageTransition.tsx`; `frontend/src/components/Visual.tsx`; `frontend/src/components/three/`; `frontend/src/hooks/useSmoothScroll.ts`; `frontend/src/lib/`; `frontend/src/pages/ClusterPage.tsx`; `frontend/src/pages/ComparisonPage.tsx`; `frontend/src/pages/DistributedPage.tsx`; `requirements-security.txt`; `scripts/security_scan.py`; `tests/security/test_config_validation.py`; `tests/security/test_csv_injection.py`; `tests/security/test_security_gates.py`; `tests/security/test_upload_content.py`; `tests/test_cluster.py`; `tests/test_comparison.py`; `tests/test_distributed.py`.

All listed work was preserved. This continuation additionally creates this inventory and modifies the Vite config and the existing visual-upgrade, technology-decision, and asset-manifest documents.

## Verified issue and approved minimal corrections

| Finding | Status | Correction |
|---|---|---|
| Vite dev server default was port 5173 despite project instructions specifying port 3000. | VERIFIED CONFIGURATION MISMATCH | Changed the Vite default to port 3000. Explicit CLI arguments still take precedence. |
| Visual asset manifest named a missing `pipeline-flow.svg`, omitted two present assets, and described hashed public URLs. | VERIFIED DOCUMENTATION DRIFT | Corrected the manifest table and serving description to match the five existing assets and actual page references. |

## Current regression verification

See the latest audit continuation entry in `RAILGUARD_VISUAL_UPGRADE_TRACKER.md` for commands and actual results. Tests and builds recorded in older tracker sections are historical results and are not presented here as fresh results.

