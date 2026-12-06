# Frontend Architecture

## 1. Two UI surfaces

| Surface | Location | Status | Purpose |
| --- | --- | --- | --- |
| React SPA | `frontend/` | **Primary** | Full product experience served by Vite in development and as static assets behind nginx in production |
| Flask/Jinja screens | `templates/`, `static/` | **Legacy fallback** | Server-rendered screens served by Flask at `/`, `/dashboard`, `/datasets`, ... |

Both call the same `/api/v1` contract. Feature work goes to the SPA. The legacy
screens are kept because existing users and tests rely on them, and are not
deleted without a migration plan (ADR-0005).

## 2. SPA composition

```mermaid
flowchart TD
    Index[index.tsx] --> App[App.tsx]
    App --> Provider[AppProvider<br/>page, theme, toasts, user, sidebar]
    App --> Shell[Shell]
    Shell --> Styles[GlobalStyles + Background]
    Shell --> Sidebar
    Shell --> Topbar
    Shell --> Pages
    Shell --> Palette[CommandPalette]
    Shell --> Toasts
    Pages --> Dashboard
    Pages --> Analytics
    Pages --> Datasets
    Pages --> Upload
    Pages --> Cleaning
    Pages --> Rules
    Pages --> Anomalies
    Pages --> Jobs
    Pages --> Reports
    Pages --> Settings
    Pages --> About
    Pages --> Visualizers[MapReduce / Hadoop / Activity / Commands]
    Pages --> API[services/api.ts]
    API --> Backend[(Flask /api/v1)]
```

### State ownership

- `AppContext` owns navigation (`page`), theme, toasts, sidebar/mobile state,
  command palette, search query and a **placeholder** user object.
- Page components own server data with local `useState`/`useEffect`; there is no
  global server cache.
- `services/api.ts` is the single HTTP boundary: base URL, timeout, abort,
  JSON envelope unwrapping and `ApiError`.
- Navigation is hash-based (`#/datasets`); no React Router dependency.

### Authentication

`AppContext.tsx` owns the Supabase session lifecycle. Signed-out visitors see the
login screen; a valid session is verified against `GET /api/v1/auth/me` before
the application shell renders. `signed-out`, `checking`, `ready`, `denied`,
`error` and `unconfigured` are explicit states, and every API call attaches
`Authorization: Bearer <access token>`. `api.download()` uses the same token so
file downloads stay protected. See
[Authentication](../security/authentication.md).

## 3. Page responsibilities

| Page | API calls |
| --- | --- |
| Dashboard | `/analytics/overview`, `/system/status` |
| Analytics | `/analytics/overview`, `/analytics/charts` |
| Datasets | `/datasets`, `/datasets/{id}`, delete, preview, downloads |
| Upload | `POST /uploads`, `/datasets` |
| Cleaning | `/cleaning/preview`, `POST /jobs`, `/jobs/{id}` |
| Rules | `/rules`, `/rules/meta`, `/rules/{id}`, `/datasets/{id}/rules/*` |
| Anomalies | `/anomalies/meta`, `/datasets/{id}/anomalies*` |
| Jobs | `/jobs`, `/jobs/{id}`, cancel, output download |
| Reports | `/reports`, `POST /reports`, download |
| Settings | `/system/status`, `/health` |
| Hadoop | `/system/status` |
| Activity | `/jobs`, `/datasets`, `/reports` |

## 4. Build and serving

```mermaid
flowchart LR
    TS[TypeScript + React] --> Vite[Vite build]
    Vite --> Dist[frontend/dist]
    Dist --> Nginx[nginx static root]
    Nginx --> Browser
    Browser -- /api/* --> Proxy[nginx proxy] --> Flask[Waitress :5000]
```

- Development: `vite --host 127.0.0.1 --port 3000`; Vite proxies `/api`,
  `/health`, `/ready`, `/live` to `http://127.0.0.1:5000`.
- Production (Docker Compose): nginx serves the SPA and proxies API requests.
- `base: './'` allows the bundle to be hosted under a sub-path.

## 5. Design system

- Global CSS in `styles/GlobalStyles.tsx`; theme tokens in `styles/theme.ts`.
- CSS variables switch between light and dark themes (`data-theme` on `<html>`).
- Shared primitives (`Button`, `Card`, `CardHead`, badges, tables) in
  `components/ui.tsx`.
- Icons are inline SVG components to avoid an icon-font dependency.
- Charts are custom SVG/CSS components; no charting library ships in the SPA.

## 6. Quality gaps and plans

| Gap | Consequence | Milestone |
| --- | --- | --- |
| `strict: false`, `noUnusedLocals: false` | Type errors can hide | M8 |
| No ESLint/Prettier | Inconsistent style; no CI guard | M8 |
| No component/unit tests | Regressions only caught manually | M8 |
| Fabricated user state | Resolved: state comes from Supabase and `/auth/me` | Done |
| No protected routes | Resolved: shell renders only for authorised sessions | Done |
| No code splitting | One bundle for all pages | M8 |
| No accessibility test harness | WCAG status unknown | M8 |
| API polling in pages | Duplicate polling logic | M8 (TanStack Query considered) |
