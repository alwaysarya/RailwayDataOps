# RailGuard — Visual Upgrade Tracker

> Living document for the premium visual transformation. Updated at the end of every milestone.

Last updated: Milestone 20 (twenty-step pass complete)

---

## 1. Detected Technology Stack

| Layer | Detected |
| --- | --- |
| Frontend framework | React 19.3 (`react`, `react-dom`) with TypeScript 5.6 |
| Build tool | Vite 8.4 (`@vitejs/plugin-react` 6.3) |
| Package manager | npm (single `frontend/package-lock.json`) |
| Active frontend | `frontend/` — served by Vite on port 3000, proxying `/api`, `/health`, `/ready`, `/live` to `http://127.0.0.1:5000` |
| Legacy frontend | `frontend-react/` — CRA app; **not** wired into `serve.py` or the Vite proxy. Left untouched. |
| Backend | Flask + Waitress (`serve.py` → `backend.app.factory.create_app`), pandas, SQLite |
| Styling | Single injected stylesheet (`src/styles/GlobalStyles.tsx`) + inline style props. No Tailwind/CSS-in-JS library. |
| Charts | Hand-built SVG components in `src/components/ui.tsx` (`AreaChart`, `BarChart`, `Donut`, `Sparkline`, `ProgressRing`) |
| Animation (before) | IntersectionObserver `Reveal`, CSS keyframes, `useCountUp` RAF hook. No GSAP/Lenis/Three.js. |
| Routing | Hash-based page switch in `AppContext` + `PAGES` map in `App.tsx` (no react-router) |
| Icons | Custom inline SVG set in `src/components/Icons.tsx` |

## 2. Existing Architecture

```
frontend/
  index.html
  src/
    index.tsx                 # entry, StrictMode → <App/>
    App.tsx                   # PAGES map + Shell (sidebar, topbar, content)
    context/AppContext.tsx    # page/theme/toasts/user/search/palette state
    services/api.ts           # typed API client (fetch), 20s default timeout
    styles/
      GlobalStyles.tsx        # full design system stylesheet
      theme.ts                # nav items, page ids, base tokens
      charts.ts               # shared chart palette
    components/
      Sidebar.tsx Topbar.tsx Background.tsx Toasts.tsx CommandPalette.tsx
      ui.tsx (Button/Card/CardHead/Pill/StatCard/Modal/Progress*/charts)
      Icons.tsx DataProfile.tsx ActivityTimeline.tsx
      HadoopClusterMonitor.tsx MapReduceVisualizer.tsx
    hooks/ Reveal.tsx useCountUp.ts
    pages/
      DashboardPage AnalyticsPage UploadPage DatasetsPage CleaningPage
      RulesPage AnomalyPage LineagePage ComparisonPage JobsPage ReportsPage
      SettingsPage AboutPage
```

### Routes / pages (all preserved)

| Page id | Label | Group |
| --- | --- | --- |
| dashboard | Dashboard | Overview |
| analytics | Analytics | Overview |
| upload | Upload Data | Workspace |
| datasets | Datasets | Workspace |
| cleaning | Data Cleaning | Workspace |
| rules | Quality Rules | Workspace |
| anomalies | Anomaly Detection | Workspace |
| lineage | Data Lineage | Workspace |
| comparison | Before & After | Workspace |
| jobs | Jobs | Workspace |
| reports | Reports | Workspace |
| mapreduce | MapReduce | Workspace |
| hadoop | Hadoop | System |
| timeline | Activity | System |
| settings | Settings | System |
| about | About | System |
| commands | Commands | System |

### Data flow

`pages → services/api.ts → /api/v1/* (Vite proxy → Flask)`. The client unwraps `{data}` envelopes and normalises list payloads. All figures are real backend values; no mock data except theme/user placeholders in `AppContext`.

## 3. Existing Features Verified

- CSV upload + server-side validation and profiling (`/uploads`).
- Dataset listing, preview, profile, delete, original/cleaned download.
- Cleaning preview + job launch (local/Hadoop fallback) (`/cleaning/preview`, `/jobs`).
- Quality rules CRUD + evaluation.
- Anomaly detection (hybrid / isolation forest / statistical).
- Data lineage graph + history + export.
- Before/after comparison.
- Job monitoring, cancel, logs, output download.
- Reports generation + download (JSON/CSV/PDF).
- MapReduce stage visualisation derived from live job progress.
- Hadoop/HDFS/YARN/WSL status probing with honest fallback reporting.
- Activity timeline, settings diagnostics, about capabilities, command palette, toasts, theme toggle, hash routing, mobile nav.

## 4. Existing Design Problems

1. Visual system is good but flat: one shadow scale, one card style, limited hierarchy; dense pages read as uniform grids.
2. Dashboard is a long stack of equal-weight cards; no hero, no focal point, weak narrative.
3. Motion is limited to CSS fade-ins and a page fade; no orchestrated entrance, no scroll choreography, no motion tokens.
4. Charts are static SVG with no interaction (hover tooltips, focus states) and limited legend clarity.
5. Upload has no real progress (indeterminate bar only), no per-file validation summary.
6. Empty/loading states are functional but generic; error handling is inconsistent across pages.
7. Jobs/Reports/MapReduce share table styling but lack detail hierarchy and stage visuals.
8. Sidebar/topbar are competent but lack active affordance refinement, keyboard hints, and system context.
9. Some pages use ad-hoc inline styles instead of design-system primitives.
10. No 3D/immersive focal element; `Background` is a single gradient div.
11. Accessibility gaps: some icon-only buttons lack `aria-label`; modals lack focus trap/Escape; tables lack captions/scope.
12. No reduced-motion-aware JS animation layer (CSS-only).

## 5. Dependency Installation Plan

| Package | Why | Notes |
| --- | --- | --- |
| `three` | Selective railway-network hero + network visuals | Plain three.js, self-contained canvas component with cleanup, DPR clamp, visibility pause, WebGL fallback |
| `gsap` | Page/section/card motion, ScrollTrigger, timeline utilities | Centralised `motion.ts`; contexts cleaned on unmount |
| `lenis` | Smooth window scrolling | Integrated with ScrollTrigger, `data-lenis-prevent` on nested scrollers, disabled on reduced motion |

Decision: **not** installing `@react-three/fiber` / `@react-three/drei`. The only 3D surface is a single hero scene; a small imperative component is lighter, avoids React-renderer/three version coupling, and gives precise disposal control. Documented rather than silently skipped.

Commands (npm, existing lockfile preserved):

```
npm install three gsap lenis
npm install -D @types/three
```

## 6. Implementation Milestones

| # | Milestone | Status |
| --- | --- | --- |
| 01 | Complete project and architecture audit | ✅ complete |
| 02 | Technology compatibility evaluation (20 tools) | ✅ complete — see `RAILGUARD_TECHNOLOGY_DECISIONS.md` |
| 03 | Visual asset audit and asset manifest | ✅ complete — see `RAILGUARD_VISUAL_ASSET_MANIFEST.md` |
| 04 | Dependency installation and animation architecture | ✅ complete |
| 05 | Global design system | ✅ complete |
| 06 | Global application shell | ✅ complete |
| 07 | Dashboard | ✅ complete |
| 08 | Analytics | ✅ complete |
| 09 | Upload Data and Datasets | ✅ complete |
| 10 | Data Cleaning | ✅ complete |
| 11 | Jobs and Reports | ✅ complete |
| 12 | MapReduce and Hadoop | ✅ complete |
| 13 | Settings, Activity and About | ✅ complete |
| 14 | 3D signature experiences | ✅ complete |
| 15 | Motion design and scroll experiences | ✅ complete |
| 16 | Image and illustration integration | ✅ complete — original SVG artwork shipped; raster generation unavailable |
| 17 | Responsive design and accessibility | ✅ complete |
| 18 | Performance optimization | ✅ complete |
| 19 | Full regression testing | ✅ complete |
| 20 | Final visual refinement | ✅ complete |

> The earlier 15-step plan maps onto these 20: audit = 01, dependency/animation = 02+04, design system = 05, shell = 06, page redesigns = 07–13, Three.js = 14, motion = 15, design/accessibility = 16–17, testing = 18–19, polish = 20.

## 7. Testing Strategy

- `npm run build` (Vite production build) after every milestone.
- `npx tsc --noEmit` type check (tsconfig exists).
- Backend `pytest -q` before declaring full completion (per AGENTS.md).
- Route smoke checks against running backend (`/health`, `/api/v1/system/status`, `/api/v1/datasets`, `/api/v1/jobs`, `/api/v1/reports`).
- Manual responsive checks at 1440 / 1024 / 768 / 390 widths.
- Reduced-motion and WebGL-disabled fallbacks verified by configuration toggles.
- Browser console checked for errors during dev server run.

## 8. Baseline Results

- `npm run build`: **PASS** (47 modules, 485.79 kB JS, built in 559ms).
- Backend `/health`: **200**. `/api/v1/system/status`: **200**. Frontend `:3000`: **200**.
- Pre-existing uncommitted backend/frontend changes were present; none were reverted.

## 9. Progress Log

### Milestone 01 — audit
Inspected project tree, both frontends, package manifests, Vite config, entry points, all page/component sources, API client, design tokens/stylesheet, and live service health. No files modified yet.

### Milestone 02 — dependencies and motion architecture
- Installed `three@0.187.0`, `gsap@3.15.1`, `lenis@1.3.30`, `@types/three@0.187.0` with the existing npm lockfile.
- Declined `@react-three/fiber`/`drei` (single imperative scene, precise disposal, avoids renderer version coupling).
- Added `src/lib/motion.ts` (GSAP + ScrollTrigger registration, `MOTION` easing/duration tokens, `prefersReducedMotion`, `onReducedMotionChange`, `fadeRise`, `staggerReveal`).
- Added `src/hooks/useSmoothScroll.ts` (window-level Lenis, `autoRaf:false`, GSAP ticker driver, ScrollTrigger update, reduced-motion skip, cleanup, `scrollToTop`/`getLenis`).
- Rewrote `src/hooks/Reveal.tsx` to GSAP ScrollTrigger (`once:true`) with static reduced-motion fallback.

### Milestone 03 — design system and shared components
- Appended an additive refinement layer to `src/styles/GlobalStyles.tsx`: new radii/easing/shadow/tracking tokens, light+dark `--surface-raised` / `--ink-*` / `--hero-glow`, hero, metric-grid, diff, kv, stage-rail/stage-card, topo, control/table/empty/dropzone/progress/chart/legend/sidebar/topbar, `.palette-trigger`, `.kbd`, `.sr-only`, responsive breakpoints and reduced-motion guards.
- `src/components/ui.tsx`: added `SectionHead`, `Kbd`, `Tooltip`, `Tabs`; `Modal` gained focus trap, Escape close, `role="dialog"`, `aria-modal`, `aria-labelledby`, focus restore, `data-lenis-prevent`; `ProgressRing`/`Donut`/`BarChart` gained aria labels, tooltips and refined styling.
- `src/components/Icons.tsx`: added `command`, `sparkles`, `arrow-up-right`, `external-link`.

### Milestone 04 — application shell and navigation
- `src/components/PageTransition.tsx` created (page fade + `.page-head` stagger, context revert on unmount).
- `App.tsx` wired `useSmoothScroll()` and `<PageTransition pageKey={page}>`; `AppContext.navigate` now calls `scrollToTop(false)`.
- `Sidebar.tsx` rewritten with grouped nav, active rail, backend status, collapse control, `data-lenis-prevent`, aria labels.
- `Topbar.tsx` rewritten with breadcrumb title, search input, `.palette-trigger` with `⌘K` hint, theme toggle, avatar and mobile palette button.

### Milestone 05 — dashboard
- `DashboardPage.tsx` rebuilt around a full-width hero with lazy `RailNetwork`, live badge/meta, hero stats, KPI grid, `SectionHead` sections; all original datasets/quality/system/jobs/quick-action blocks retained.

### Milestone 06 — analytics
- `AnalyticsPage.tsx`: `SectionHead` sections, `aria-label` on dataset/source selects, `InfoRow` migrated to `.kv`.

### Milestone 07 — upload and datasets
- `UploadPage.tsx`: 3-step pipeline stepper (`.stage-rail`/`.stage-card`), `MiniStat` → `.metric`.
- `DatasetsPage.tsx`: aria labels on search/status filter, table `<caption>`/`scope="col"`, aria labels on row actions, preview table caption + `data-lenis-prevent`.

### Milestone 08 — data cleaning
- `CleaningPage.tsx`: `aria-label` on dataset/mode selects, before/after `.diff` block, `PreviewRow`/`InfoRow` migrated from ad-hoc rows to `.kv`.

### Milestone 09 — jobs and reports
- `JobsPage.tsx`: status filters replaced with `Tabs`, table caption + `scope="col"`, aria labels on view/download/cancel actions.
- `ReportsPage.tsx`: `.stat-strip` report-type counter, table caption + `scope="col"`, `aria-label` on dataset/type/format selects.

### Milestone 10 — MapReduce and Hadoop
- `MapReduceVisualizer.tsx`: `.stage-rail` pipeline (Mapper → Shuffle → Reducer), table caption + `scope="col"`.
- `HadoopClusterMonitor.tsx`: new "Cluster topology" `.topo` grid showing every probed component's live state.
- `DistributedPage.tsx`: aria label on dataset select, table captions/`scope`, `data-lenis-prevent` on the HDFS scroller.

### Milestone 11 — rules, anomalies, lineage, comparison, settings, activity, about
- `RulesPage.tsx`: aria labels on evaluation selects and rule actions, source segmented control `aria-pressed`, captions/`scope` on evaluation history, rule results and offending-row tables.
- `AnomalyPage.tsx`: aria labels on dataset/method/sensitivity selects, source segmented control `aria-pressed`, captions/`scope` on history, row-contents and flagged-record tables, inspect action label.
- `LineagePage.tsx`: aria label on dataset select, captions on metadata/transformation/file/run tables, category segmented control `aria-pressed`, run-detail action label.
- `ComparisonPage.tsx`: aria labels on dataset/run selects, captions/`scope` on runs, dimensions, columns, run totals and issues tables.
- `SettingsPage.tsx`: `.stat-strip` health summary, `InfoRow` migrated to `.kv`.
- `ActivityTimeline.tsx`: segmented filter group `role="group"` + `aria-pressed`.
- `AboutPage.tsx`: architecture steps converted to `.stage-rail` cards.
- `npx tsc --noEmit` clean; `npm run build` passes (61 modules; index ~684 kB, RailNetwork ~543 kB lazy chunk).

### Milestone 12 — Three.js integration
- `src/components/three/RailNetwork.tsx`: restrained node/edge/route/pulse scene; theme-aware palette, pointer parallax, `ResizeObserver`, `visibilitychange`/IntersectionObserver pause, WebGL failure fallback SVG, full geometry/material/texture/renderer disposal, reduced-motion static frame.
- Lazy-loaded from `DashboardPage` via `React.lazy` + `Suspense`; emits a separate `RailNetwork` chunk so the initial bundle is unaffected when the hero is off-screen.

### Milestone 13 — motion refinement
- GSAP owns page entry (`PageTransition`), scroll reveals (`Reveal`) and the hero sequence; contexts and ScrollTriggers revert on unmount.
- Lenis runs window-level with `autoRaf:false`, driven by the GSAP ticker, syncing `ScrollTrigger.update`; disabled under reduced motion.
- `data-lenis-prevent` applied to sidebar nav, modal bodies, command palette results, data-preview, HDFS inventory and other nested scrollers.
- Reduced-motion guards in both the JS helpers and the stylesheet.

### Milestone 14 — responsive and accessibility
- Global `:focus-visible` ring; `.sr-only` helper.
- Every `<table className="tbl">` now has a `<caption className="sr-only">` and `scope="col"` headers (verified by scan).
- Icon-only controls now expose `aria-label` (verified by scan); selects in filters and rule forms expose `aria-label`; segmented controls expose `role="group"` + `aria-pressed`.
- Mobile sidebar scrim, off-canvas nav and `only-mobile`/`hide-mobile` controls retained; tables scroll inside `.table-wrap` instead of overflowing the page.
- Responsive breakpoints at 1180 / 900 / 820 / 560 px for hero, grids, content padding and stage/topo rails.

### Milestone 15 — regression and final polish
- `npx tsc --noEmit`: **PASS**.
- `npm run build`: **PASS** — 61 modules, `index` ~683.8 kB (gzip 187 kB), lazy `RailNetwork` ~542.9 kB (gzip 135 kB); the >500 kB warning is expected from Three.js and is confined to the lazy chunk.
- Backend `pytest -q`: **230 passed, 1 skipped** (skip is the Hadoop integration path when a cluster is present); 4 pre-existing `utcnow()` deprecation warnings.
- Live checks: `/health` 200, `/api/v1/system/status` 200, frontend `:3000` 200, proxied `/api/v1/system/status` 200. Read-only smoke checks on datasets/jobs/reports/anomalies/lineage/comparison/rules meta all 200.
- `/api/v1/system/status` reported `hadoop_available: true` at verification time; when it is false the UI keeps using the local pandas fallback and says so.

### Milestone 16 — technology evaluation (20 tools)
- Wrote `RAILGUARD_TECHNOLOGY_DECISIONS.md` covering all 20 requested technologies with role, compatibility, overlap, decision and reason.
- Selected: Three.js + WebGL, GSAP + ScrollTrigger, Lenis, existing `ui.tsx` primitives, original SVG/CSS.
- Excluded: React Three Fiber, Babylon, OGL, PixiJS, p5, Motion, Anime.js, Theatre.js, Lottie, Spline, Rive, shadcn/ui.
- React Bits / Aceternity / Magic UI reviewed as inspiration only (Tailwind/Framer assumptions); shaders/GLSL deferred because no effect justifies them yet.

### Milestone 17 — visual assets
- Attempted AI image generation for three railway photographs; the service returned `Invalid credential`, so **no raster images exist**. This is recorded honestly, not worked around with fake stock.
- Authored five original SVGs in `frontend/public/assets/`: `rail-network-map.svg`, `tracks-perspective.svg`, `station-architecture.svg`, `distributed-flow.svg`, `quality-rings.svg`.
- Wrote `RAILGUARD_VISUAL_ASSET_MANIFEST.md` with path, intended page, alt text, provenance and licensing.
- Added `src/components/Visual.tsx` (`VisualBand`, `AssetFigure`, `VisualTile`) so artwork is paired with live HTML headings, alt text and graceful fallbacks.

### Milestone 18 — artwork integration and page differentiation
- Dashboard: network artwork sits behind the lazy Three.js hero (opacity + screen blend, theme-aware) so the hero is never empty while the canvas loads.
- About: full-width station-architecture editorial band with live runtime stats (version, status, database, Hadoop).
- Analytics: quality-rings band framing completeness/validity/uniqueness with live dataset/record/quality stats.
- Upload: tracks-perspective figure in the guidance column with descriptive caption.
- Distributed/Hadoop: distributed-flow band explaining map → shuffle → reduce, with live run counters.
- Lineage: rail-network-map band framing nodes/edges/transformations/reports.
- `GlobalStyles.tsx`: `.visual-band`, `.vb-*`, `.asset-figure`, `.visual-tile`, `.hero-visual-bg`, wide/mobile breakpoints.
- Every band uses a dark scrim so text contrast holds in both themes; artwork is decorative (`aria-hidden`) when the heading carries the meaning.

### Milestone 19 — regression after the twenty-step pass
- `npx tsc --noEmit`: **PASS**.
- `npm run build`: **PASS** — 63 modules, `index` ~716 kB (gzip 193 kB), lazy `RailNetwork` ~542.9 kB (gzip 135 kB); the five SVG assets are copied to `dist/assets/`.
- Backend `pytest -q` re-run after the pass: **230 passed, 1 skipped**; only the pre-existing `utcnow()` warnings.
- Live services re-checked: `/health` 200, `/api/v1/system/status` 200, frontend `:3000` 200, proxied status 200.

### Milestone 20 — final visual refinement
- Verified tables still have captions + `scope="col"`, icon buttons still have labels, selects still have `aria-label`, segmented controls still use `aria-pressed`.
- Confirmed `data-lenis-prevent` on nested scrollers reaches modal bodies, command palette, sidebar, data preview and HDFS panes.
- Confirmed no mock data replaced live API values; all new stats read from the same typed API responses.
- No commit, push, deploy or destructive git operation was performed.

## 10. Known Issues / Honest Notes

- **Raster imagery unavailable:** the image-generation tool returned `Invalid credential`; only original SVG artwork was shipped. No stock photo or fake screenshot was substituted.
- The production build emits Vite's >500 kB chunk warning. Three.js is isolated in the lazy `RailNetwork` chunk, but the initial `index` chunk is also now >500 kB after the full UI work; it is code-consistent with the app's size and was not degraded by loading 3D on every page.
- Automated checks cover build, types and backend tests; a human pass in a real browser at 1440 / 1024 / 768 / 390 px is still recommended to confirm visual rhythm and touch behaviour.
- `frontend-react/` remains the untouched legacy CRA app and is not part of the running product.
- Pre-existing uncommitted repository changes were left in place; no commits, pushes or destructive git operations were performed.

### Preservation audit continuation — 2026-12-06

- Added `RAILGUARD_PRESERVATION_INVENTORY.md` with the current architecture, active routes/pages, API route families, components, animation/chart/assets, dependencies, feature classifications and baseline Git-change summary. Static implementation status is distinguished from fresh runtime verification.
- Corrected the Vite dev-server default from 5173 to 3000 to match `AGENTS.md`; caller-supplied CLI ports remain supported.
- Reconciled `RAILGUARD_VISUAL_ASSET_MANIFEST.md` with the five existing public SVGs and current page references. No existing assets were overwritten or removed.
- Confirmed the 20 technology decisions against the current active frontend manifest and source; clarified that the Three.js scene is used on the Dashboard while Hadoop/cluster visuals use DOM/SVG. No packages were installed or removed.
- Regression checks for this continuation are recorded below only after execution.

#### Regression checks after the continuation

- `npx tsc --noEmit` from `frontend/`: **PASS** (exit code 0).
- `npm run build` from `frontend/`: **PASS** (63 modules). Vite reports the existing >500 kB minified chunk warning; the output contains a 542.90 kB lazy `RailNetwork` chunk and a 717.43 kB main chunk.
- Full backend suite using `C:\Users\aryan\AppData\Local\Programs\Python\Python312\python.exe -m pytest -q`: **241 passed, 1 skipped** in 96.32s. The Hadoop integration test skipped because it does not exercise cluster execution when Hadoop is available. Four existing `datetime.utcnow()` deprecation warnings were reported.
- Read-only HTTP checks: backend `/health` **200**, backend `/api/v1/system/status` **200**, frontend `/` **200**, frontend proxied `/api/v1/system/status` **200**. The status response reported `hadoop_available: true` at check time.
- No browser console, responsive-device, or interactive page-by-page manual checks were performed in this continuation.
- The project instruction's Python path under `C:\Users\user` does not exist on this machine; the installed Python 3.12 interpreter under `C:\Users\aryan` was used instead.
