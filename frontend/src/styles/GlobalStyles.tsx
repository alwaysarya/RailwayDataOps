const css = String.raw`
/* =========================================================================
   RailGuard Design System
   A restrained, Apple-inspired interface: neutral surfaces, hairline
   separation, one clear accent, typography-led hierarchy and quiet motion.
   ========================================================================= */

*, *::before, *::after { box-sizing: border-box; }

:root {
  --font-sans: -apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Inter',
    'Segoe UI Variable', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  --font-display: var(--font-sans);
  --font-mono: 'SF Mono', ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace;

  --ease: cubic-bezier(0.32, 0.72, 0, 1);
  --ease-out: cubic-bezier(0.16, 1, 0.3, 1);
  --dur: 260ms;

  --r-xs: 6px;
  --r-sm: 8px;
  --r-md: 10px;
  --r-lg: 14px;
  --r-xl: 18px;

  --sidebar-w: 252px;
  --sidebar-w-collapsed: 72px;
  --topbar-h: 56px;
}

/* ----------------------------- Color: light ----------------------------- */
[data-theme='light'] {
  --bg: #f5f5f7;
  --bg-2: #ffffff;
  --surface: #ffffff;
  --surface-solid: #ffffff;
  --surface-2: #f5f5f7;
  --elevate: rgba(0, 0, 0, 0.035);
  --material: rgba(255, 255, 255, 0.72);

  --border: rgba(0, 0, 0, 0.08);
  --border-strong: rgba(0, 0, 0, 0.16);

  --text: #1d1d1f;
  --muted: #6e6e73;
  --subtle: #86868b;

  --accent: #0071e3;
  --accent-hover: #0077ed;
  --accent-soft: rgba(0, 113, 227, 0.10);

  --success: #248a3d;
  --success-soft: rgba(36, 138, 61, 0.12);
  --warning: #a05a00;
  --warning-soft: rgba(255, 149, 0, 0.14);
  --danger: #d70015;
  --danger-soft: rgba(215, 0, 21, 0.10);
  --info: #0071e3;
  --info-soft: rgba(0, 113, 227, 0.10);

  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.04), 0 6px 20px -14px rgba(0, 0, 0, 0.14);
  --shadow: 0 2px 8px rgba(0, 0, 0, 0.05), 0 24px 56px -28px rgba(0, 0, 0, 0.28);
  --shadow-pop: 0 12px 32px -12px rgba(0, 0, 0, 0.24), 0 2px 8px rgba(0, 0, 0, 0.08);

  --chart-grid: rgba(0, 0, 0, 0.07);
  --scrim: rgba(0, 0, 0, 0.28);
  color-scheme: light;
}

/* ----------------------------- Color: dark ------------------------------ */
[data-theme='dark'] {
  --bg: #000000;
  --bg-2: #0a0a0a;
  --surface: #1c1c1e;
  --surface-solid: #1c1c1e;
  --surface-2: #2c2c2e;
  --elevate: rgba(255, 255, 255, 0.06);
  --material: rgba(22, 22, 23, 0.76);

  --border: rgba(255, 255, 255, 0.10);
  --border-strong: rgba(255, 255, 255, 0.20);

  --text: #f5f5f7;
  --muted: #a1a1a6;
  --subtle: #6e6e73;

  --accent: #0a84ff;
  --accent-hover: #409cff;
  --accent-soft: rgba(10, 132, 255, 0.18);

  --success: #30d158;
  --success-soft: rgba(48, 209, 88, 0.16);
  --warning: #ff9f0a;
  --warning-soft: rgba(255, 159, 10, 0.16);
  --danger: #ff453a;
  --danger-soft: rgba(255, 69, 58, 0.16);
  --info: #0a84ff;
  --info-soft: rgba(10, 132, 255, 0.16);

  --shadow-sm: 0 1px 0 rgba(255, 255, 255, 0.03) inset, 0 8px 24px -18px rgba(0, 0, 0, 0.9);
  --shadow: 0 2px 10px rgba(0, 0, 0, 0.5), 0 24px 60px -28px rgba(0, 0, 0, 0.9);
  --shadow-pop: 0 16px 40px -16px rgba(0, 0, 0, 0.8), 0 2px 8px rgba(0, 0, 0, 0.5);

  --chart-grid: rgba(255, 255, 255, 0.07);
  --scrim: rgba(0, 0, 0, 0.55);
  color-scheme: dark;
}

/* ------------------------------- Base ---------------------------------- */
html, body, #root { height: 100%; }

body {
  margin: 0;
  font-family: var(--font-sans);
  font-size: 14px;
  line-height: 1.5;
  background: var(--bg);
  color: var(--text);
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-rendering: optimizeLegibility;
  overflow-x: hidden;
}

h1, h2, h3, h4, h5 {
  margin: 0;
  font-family: var(--font-display);
  font-weight: 600;
  line-height: 1.2;
  letter-spacing: -0.021em;
}

p { margin: 0; }
a { color: inherit; text-decoration: none; }
button, input, select, textarea { font-family: inherit; }
button { -webkit-tap-highlight-color: transparent; }

::selection { background: var(--accent-soft); color: var(--text); }

::-webkit-scrollbar { width: 9px; height: 9px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb {
  background: var(--border-strong);
  border-radius: 999px;
  border: 2px solid transparent;
  background-clip: padding-box;
}
::-webkit-scrollbar-thumb:hover { background: var(--subtle); background-clip: padding-box; }

:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

/* --------------------------- Backdrop ---------------------------------- */
.bg-atmosphere {
  position: fixed;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background:
    linear-gradient(180deg, color-mix(in srgb, var(--surface-2) 55%, var(--bg)) 0%, var(--bg) 320px);
}
[data-theme='dark'] .bg-atmosphere {
  background:
    radial-gradient(1200px 500px at 50% -10%, rgba(255, 255, 255, 0.045), transparent 70%),
    var(--bg);
}

/* ------------------------------ Shell ---------------------------------- */
.app-shell {
  position: relative;
  z-index: 1;
  display: flex;
  min-height: 100vh;
}

/* ----------------------------- Sidebar --------------------------------- */
.sidebar {
  position: fixed;
  inset: 0 auto 0 0;
  width: var(--sidebar-w);
  padding: 18px 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  background: var(--material);
  border-right: 1px solid var(--border);
  backdrop-filter: blur(30px) saturate(180%);
  -webkit-backdrop-filter: blur(30px) saturate(180%);
  overflow: hidden;
  z-index: 60;
  transition:
    width var(--dur) var(--ease),
    padding var(--dur) var(--ease),
    transform var(--dur) var(--ease);
}
.sidebar.collapsed {
  width: var(--sidebar-w-collapsed);
  padding-inline: 10px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 2px 8px 16px;
  margin-bottom: 4px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
.brand-mark {
  width: 32px;
  height: 32px;
  flex: 0 0 32px;
  display: grid;
  place-items: center;
  border-radius: var(--r-sm);
  background: var(--accent);
  color: #fff;
}
.brand-text { display: flex; flex-direction: column; overflow: hidden; transition: opacity 160ms ease; }
.brand-title { font-size: 15px; font-weight: 600; letter-spacing: -0.02em; }
.brand-sub { font-size: 11px; font-weight: 500; color: var(--subtle); letter-spacing: 0.01em; }
.sidebar.collapsed .brand-text { opacity: 0; width: 0; }

.nav-scroll { flex: 1; overflow-y: auto; overflow-x: hidden; padding: 4px 2px; }

.nav-group-label {
  padding: 18px 10px 6px;
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--subtle);
  transition: opacity 160ms ease;
}
.sidebar.collapsed .nav-group-label { opacity: 0; height: 20px; padding: 12px 0 0; }

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  height: 34px;
  padding: 0 10px;
  margin-bottom: 1px;
  border-radius: var(--r-sm);
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
  border: none;
  background: transparent;
  transition: background-color 140ms ease, color 140ms ease;
}
.nav-item .nav-icon {
  display: grid;
  place-items: center;
  flex: 0 0 20px;
  color: inherit;
}
.nav-item:hover { color: var(--text); background: var(--elevate); }
.nav-item.active { color: var(--accent); background: var(--accent-soft); }
.nav-item.active .nav-icon { color: var(--accent); }
.nav-item .nav-badge {
  margin-left: auto;
  padding: 1px 6px;
  border-radius: var(--r-xs);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--accent);
  background: var(--accent-soft);
}
.sidebar.collapsed .nav-label,
.sidebar.collapsed .nav-badge { opacity: 0; width: 0; overflow: hidden; }
.sidebar.collapsed .nav-item { justify-content: center; padding: 0; gap: 0; }

.sidebar-footer {
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--border);
}
.status-mini {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: var(--r-sm);
  color: var(--muted);
}
.status-mini .dot {
  width: 7px;
  height: 7px;
  flex: 0 0 7px;
  border-radius: 50%;
  background: var(--success);
}
.status-mini .txt { font-size: 11.5px; font-weight: 500; white-space: nowrap; }
.sidebar.collapsed .status-mini { justify-content: center; padding: 8px 0; }
.sidebar.collapsed .status-mini .txt { display: none; }

/* ------------------------------ Main ----------------------------------- */
.main-area {
  flex: 1;
  min-width: 0;
  margin-left: var(--sidebar-w);
  display: flex;
  flex-direction: column;
  transition: margin-left var(--dur) var(--ease);
}
.main-area.collapsed { margin-left: var(--sidebar-w-collapsed); }

.topbar {
  position: sticky;
  top: 0;
  z-index: 50;
  display: flex;
  align-items: center;
  gap: 12px;
  height: var(--topbar-h);
  padding: 0 24px;
  background: var(--material);
  border-bottom: 1px solid var(--border);
  backdrop-filter: blur(30px) saturate(180%);
  -webkit-backdrop-filter: blur(30px) saturate(180%);
}
.topbar-left { display: flex; align-items: center; gap: 12px; min-width: 0; }
.topbar-title { font-size: 15px; font-weight: 600; letter-spacing: -0.015em; }
.topbar-crumb { margin-top: 1px; font-size: 11.5px; color: var(--subtle); }
.topbar-crumb b { color: var(--muted); font-weight: 500; }
.topbar-right { margin-left: auto; display: flex; align-items: center; gap: 6px; }

.searchbox {
  display: flex;
  align-items: center;
  gap: 7px;
  height: 32px;
  min-width: 220px;
  padding: 0 10px;
  border: 1px solid var(--border);
  border-radius: var(--r-sm);
  background: var(--surface-2);
  color: var(--subtle);
  transition: border-color 150ms ease, box-shadow 150ms ease, background-color 150ms ease;
}
.searchbox:focus-within {
  background: var(--surface-solid);
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}
.searchbox input {
  width: 100%;
  border: none;
  outline: none;
  background: transparent;
  color: var(--text);
  font-size: 13px;
}
.searchbox input::placeholder { color: var(--subtle); }

.icon-btn {
  position: relative;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  padding: 0;
  border: none;
  border-radius: var(--r-sm);
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  transition: background-color 140ms ease, color 140ms ease;
}
.icon-btn:hover { background: var(--elevate); color: var(--text); }
.icon-btn:active { background: var(--border); }
.icon-btn .ping {
  position: absolute;
  top: 7px;
  right: 7px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--danger);
  box-shadow: 0 0 0 2px var(--material);
}

.avatar {
  width: 28px;
  height: 28px;
  display: grid;
  place-items: center;
  margin-left: 2px;
  border-radius: 50%;
  background: var(--surface-2);
  border: 1px solid var(--border);
  color: var(--muted);
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
  transition: border-color 140ms ease, color 140ms ease;
}
.avatar:hover { border-color: var(--border-strong); color: var(--text); }

.content {
  width: 100%;
  max-width: 1240px;
  margin: 0 auto;
  padding: 28px 32px 48px;
}

/* --------------------------- Page header ------------------------------- */
.page { animation: pageIn 340ms var(--ease-out) both; }

.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 24px;
  flex-wrap: wrap;
}
.page-head h1 {
  font-size: 28px;
  font-weight: 600;
  letter-spacing: -0.026em;
}
.page-head .sub {
  margin-top: 6px;
  max-width: 640px;
  font-size: 14px;
  color: var(--muted);
}
.page-head .eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--accent);
}

/* ------------------------------ Grids ---------------------------------- */
.grid { display: grid; gap: 16px; }
.grid-kpi { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; }
.grid-main { grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr); gap: 20px; }
.grid-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.profile-grid { display: grid; grid-template-columns: minmax(230px, 300px) minmax(0, 1fr); gap: 18px; align-items: start; }

/* ------------------------------ Cards ---------------------------------- */
.card {
  position: relative;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--r-lg);
  box-shadow: var(--shadow-sm);
  transition: box-shadow var(--dur) var(--ease), border-color var(--dur) ease, transform var(--dur) var(--ease);
  overflow: hidden;
}
.card.pad { padding: 20px; }
.card.hover:hover,
.kpi:hover {
  transform: translateY(-1px);
  box-shadow: var(--shadow);
  border-color: var(--border-strong);
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}
/* Headers inside unpadded cards still need breathing room. */
.card:not(.pad) > .card-head { padding: 18px 20px 0; }
.card:not(.pad) > .grid { padding: 0 20px 20px; }
.card:not(.pad) > .empty { padding: 36px 20px; }
.card-head h3 { font-size: 14px; font-weight: 600; letter-spacing: -0.012em; }
.card-head .sub { margin-top: 2px; font-size: 12px; color: var(--muted); }
.card-title { display: flex; align-items: center; gap: 10px; }
.card-ico {
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  display: grid;
  place-items: center;
  border-radius: var(--r-sm);
  background: var(--accent-soft);
  color: var(--accent);
}

/* ------------------------------- KPI ----------------------------------- */
.kpi { padding: 18px 20px; }
.kpi-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.kpi-label { font-size: 12px; font-weight: 500; color: var(--muted); }
.kpi-ico {
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  border-radius: var(--r-sm);
  background: var(--surface-2);
  color: var(--subtle);
}
.kpi-value {
  margin-top: 12px;
  font-family: var(--font-display);
  font-size: 30px;
  font-weight: 600;
  line-height: 1.05;
  letter-spacing: -0.03em;
  font-variant-numeric: tabular-nums;
}
.kpi-delta {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 10px;
  padding: 2px 7px;
  border-radius: var(--r-xs);
  font-size: 11.5px;
  font-weight: 600;
}
.kpi-delta.up { color: var(--success); background: var(--success-soft); }
.kpi-delta.down { color: var(--danger); background: var(--danger-soft); }
.kpi-delta.flat { color: var(--muted); background: var(--elevate); }
.kpi-spark { margin-top: 14px; height: 40px; }

/* ------------------------------ Buttons -------------------------------- */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 14px;
  border: 1px solid transparent;
  border-radius: var(--r-sm);
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
  transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease, box-shadow 140ms ease, transform 90ms ease;
}
.btn:active:not(:disabled) { transform: scale(0.98); }
.btn-primary {
  color: #fff;
  background: var(--accent);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.12);
}
.btn-primary:hover { background: var(--accent-hover); }
.btn-ghost {
  color: var(--text);
  background: var(--surface-2);
  border-color: var(--border);
}
.btn-ghost:hover { background: var(--elevate); border-color: var(--border-strong); }
.btn-danger { color: #fff; background: var(--danger); }
.btn-danger:hover { filter: brightness(1.06); }
.btn-sm { height: 28px; padding: 0 10px; font-size: 12px; border-radius: var(--r-xs); }
.btn-block { width: 100%; }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }

/* ------------------------------- Pills --------------------------------- */
.pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: var(--r-xs);
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.005em;
  text-transform: capitalize;
  white-space: nowrap;
}
.pill .pdot { width: 5px; height: 5px; flex: 0 0 5px; border-radius: 50%; background: currentColor; }
.pill.success { color: var(--success); background: var(--success-soft); }
.pill.warning { color: var(--warning); background: var(--warning-soft); }
.pill.danger  { color: var(--danger);  background: var(--danger-soft); }
.pill.info    { color: var(--info);    background: var(--info-soft); }
.pill.muted   { color: var(--muted);   background: var(--elevate); }
.pill.running { color: var(--accent);  background: var(--accent-soft); }
.pill.running .pdot { animation: dot-pulse 1.8s ease-in-out infinite; }

/* ------------------------------ Tables --------------------------------- */
.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--border);
  border-radius: var(--r-lg);
  background: var(--surface);
}
table.tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
table.tbl thead th {
  padding: 10px 16px;
  text-align: left;
  font-size: 11.5px;
  font-weight: 500;
  color: var(--subtle);
  white-space: nowrap;
  border-bottom: 1px solid var(--border);
}
table.tbl tbody td {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  vertical-align: middle;
}
table.tbl tbody tr { transition: background-color 120ms ease; }
table.tbl tbody tr:hover { background: var(--elevate); }
table.tbl tbody tr:last-child td { border-bottom: none; }

.td-strong { font-weight: 500; color: var(--text); }
.td-muted { font-size: 12px; color: var(--subtle); }
.mono { font-family: var(--font-mono); font-size: 12px; font-variant-numeric: tabular-nums; }
.row-actions { display: flex; gap: 6px; justify-content: flex-end; }

/* ------------------------------- Forms --------------------------------- */
.field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 16px; }
.field > label { font-size: 12px; font-weight: 500; color: var(--muted); }
.input, .select, textarea.input {
  width: 100%;
  height: 36px;
  padding: 0 11px;
  border: 1px solid var(--border);
  border-radius: var(--r-sm);
  background: var(--surface-solid);
  color: var(--text);
  font-size: 13.5px;
  outline: none;
  transition: border-color 140ms ease, box-shadow 140ms ease;
}
textarea.input { height: auto; padding: 10px 11px; resize: vertical; }
.input::placeholder { color: var(--subtle); }
.input:hover, .select:hover { border-color: var(--border-strong); }
.input:focus, .select:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}
.select {
  appearance: none;
  cursor: pointer;
  padding-right: 34px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%2386868b' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 11px center;
}
.select-wrap { display: flex; align-items: center; gap: 8px; }

/* Switch */
.switch { position: relative; display: inline-flex; align-items: center; gap: 10px; cursor: pointer; user-select: none; }
.switch input { position: absolute; opacity: 0; width: 0; height: 0; }
.switch .track {
  position: relative;
  width: 40px;
  height: 24px;
  flex: 0 0 40px;
  border-radius: 999px;
  background: var(--border-strong);
  transition: background-color 200ms ease;
}
.switch .track::after {
  content: '';
  position: absolute;
  top: 2px;
  left: 2px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.24);
  transition: transform 220ms var(--ease);
}
.switch input:checked + .track { background: var(--accent); }
.switch input:checked + .track::after { transform: translateX(16px); }
.switch .sw-label { font-size: 13px; font-weight: 500; }

/* Selectable rule cards */
.rule-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.rule {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 12px;
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--surface);
  cursor: pointer;
  transition: border-color 140ms ease, background-color 140ms ease;
}
.rule:hover { border-color: var(--border-strong); }
.rule.on { border-color: var(--accent); background: var(--accent-soft); }
.rule .check {
  width: 18px;
  height: 18px;
  flex: 0 0 18px;
  display: grid;
  place-items: center;
  border: 1px solid var(--border-strong);
  border-radius: var(--r-xs);
  color: #fff;
  transition: background-color 140ms ease, border-color 140ms ease;
}
.rule.on .check { background: var(--accent); border-color: var(--accent); }
.rule .rule-name { font-size: 13px; font-weight: 500; }
.rule .rule-desc { font-size: 11.5px; color: var(--subtle); }
button.rule { color: var(--text); font: inherit; text-align: left; }
button.rule .rule-name { font-weight: 500; }

/* Compact summary chips */
.stat-strip { display: flex; flex-wrap: wrap; gap: 10px; }
.stat-chip {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--surface);
  box-shadow: var(--shadow-sm);
}
.stat-chip .stat-value {
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 600;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
}
.stage-step {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 11px;
  font-weight: 600;
}

/* Inline status banner */
.callout {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px 16px;
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--surface);
  color: var(--muted);
}
.callout > div { flex: 1; min-width: 0; }
.callout strong { display: block; color: var(--text); font-size: 14px; font-weight: 600; }
.callout p { margin: 2px 0 0; }
.callout.ok { border-color: color-mix(in srgb, var(--success) 35%, var(--border)); background: color-mix(in srgb, var(--success) 7%, var(--surface)); }
.callout.ok > svg { color: var(--success); }
.callout.warn { border-color: color-mix(in srgb, var(--warning) 35%, var(--border)); background: color-mix(in srgb, var(--warning) 7%, var(--surface)); }
.callout.warn > svg { color: var(--warning); }

/* Component health rows */
.component-row { display: flex; align-items: flex-start; gap: 12px; padding: 14px 16px; }
.component-ico {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  border-radius: var(--r-sm);
  background: var(--surface-2);
  color: var(--muted);
}
.component-detail {
  margin-top: 4px;
  font-size: 11.5px;
  color: var(--subtle);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Segmented control */
.seg {
  display: inline-flex;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--surface-2);
}
.seg-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: none;
  border-radius: calc(var(--r-md) - 2px);
  background: transparent;
  color: var(--muted);
  font: inherit;
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
  transition: background 160ms var(--ease), color 160ms var(--ease);
}
.seg-btn:hover { color: var(--text); }
.seg-btn.on {
  background: var(--surface-solid);
  color: var(--text);
  box-shadow: var(--shadow-sm);
}
.seg-count {
  min-width: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--elevate);
  color: var(--subtle);
  font-size: 10.5px;
  font-weight: 600;
  text-align: center;
}
.seg-btn.on .seg-count { background: var(--accent-soft); color: var(--accent); }

/* Activity timeline */
.timeline { display: flex; flex-direction: column; }
.timeline-item {
  position: relative;
  display: flex;
  gap: 14px;
  padding: 12px 0;
}
.timeline-item + .timeline-item { border-top: 1px solid var(--border); }
.timeline-dot {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  border-radius: 50%;
  background: var(--surface-2);
  color: var(--muted);
}
.timeline-dot.dataset { background: var(--accent-soft); color: var(--accent); }
.timeline-dot.job { background: var(--warning-soft); color: var(--warning); }
.timeline-dot.report { background: var(--success-soft); color: var(--success); }
.timeline-body { flex: 1; min-width: 0; }

/* ------------------------------ Lineage -------------------------------- */
.lineage-canvas {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  overflow-x: auto;
  padding: 4px 2px 12px;
}
.lineage-column {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 226px;
  flex: 1 1 226px;
}
.lineage-column-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 2px 8px;
  border-bottom: 1px solid var(--border);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--subtle);
  white-space: nowrap;
}
.lineage-column-head .dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex: 0 0 7px;
  background: var(--accent);
}
.lineage-node {
  display: flex;
  flex-direction: column;
  width: 100%;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--surface-solid);
  color: var(--text);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 150ms var(--ease), box-shadow 150ms var(--ease), transform 150ms var(--ease);
}
.lineage-node:hover {
  border-color: var(--border-strong);
  box-shadow: var(--shadow-sm);
  transform: translateY(-1px);
}
.lineage-node-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.lineage-node-ico {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: var(--r-xs);
  background: var(--surface-2);
  color: var(--muted);
}
.lineage-node-ico.source_file { background: var(--accent-soft); color: var(--accent); }
.lineage-node-ico.job { background: var(--warning-soft); color: var(--warning); }
.lineage-node-ico.cleaned_file { background: var(--success-soft); color: var(--success); }
.lineage-node-ico.quarantine_file { background: var(--danger-soft); color: var(--danger); }
.lineage-node-ico.analysis { background: var(--info-soft); color: var(--info); }
.lineage-node-ico.report { background: var(--success-soft); color: var(--success); }
.lineage-node-label {
  font-size: 13px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.lineage-node-sub { font-size: 11.5px; color: var(--muted); margin-top: 2px; }
.lineage-parents {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed var(--border);
  font-size: 11px;
  color: var(--subtle);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.lineage-node-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--border);
}

/* ------------------------------ Dropzone ------------------------------- */
.dropzone {
  position: relative;
  padding: 48px 24px;
  text-align: center;
  border: 1.5px dashed var(--border-strong);
  border-radius: var(--r-xl);
  background: var(--surface);
  cursor: pointer;
  transition: border-color 160ms ease, background-color 160ms ease;
}
.dropzone:hover,
.dropzone.drag { border-color: var(--accent); background: var(--accent-soft); }
.dz-icon {
  width: 56px;
  height: 56px;
  margin: 0 auto 16px;
  display: grid;
  place-items: center;
  border-radius: var(--r-lg);
  background: var(--accent-soft);
  color: var(--accent);
}
.dz-title { font-size: 16px; font-weight: 600; margin-bottom: 4px; }
.dz-sub { font-size: 13px; color: var(--muted); }
.dz-hint { margin-top: 12px; font-size: 12px; color: var(--subtle); }

/* ------------------------------ Progress ------------------------------- */
.progress {
  height: 5px;
  border-radius: 999px;
  background: var(--elevate);
  overflow: hidden;
}
.progress .bar {
  height: 100%;
  border-radius: 999px;
  background: var(--accent);
  transition: width 500ms var(--ease);
}
.progress .bar.indeterminate {
  width: 34%;
  animation: indeterminate 1.4s var(--ease) infinite;
}

/* ------------------------------- Toasts -------------------------------- */
.toast-stack {
  position: fixed;
  top: 18px;
  right: 18px;
  z-index: 9999;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-width: 360px;
}
.toast {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--surface-solid);
  box-shadow: var(--shadow-pop);
  font-size: 13px;
  animation: toastIn 300ms var(--ease-out);
}
.toast .t-ico { flex: 0 0 18px; margin-top: 1px; }
.toast.success .t-ico { color: var(--success); }
.toast.error .t-ico { color: var(--danger); }
.toast.warning .t-ico { color: var(--warning); }
.toast.info .t-ico { color: var(--info); }
.toast .t-body { flex: 1; }
.toast .t-close {
  padding: 0 2px;
  border: none;
  background: none;
  color: var(--subtle);
  font-size: 15px;
  line-height: 1;
  cursor: pointer;
}
.toast .t-close:hover { color: var(--text); }

/* ------------------------------- Modal --------------------------------- */
.modal-overlay {
  position: fixed;
  inset: 0;
  z-index: 500;
  display: grid;
  place-items: center;
  padding: 20px;
  background: var(--scrim);
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  animation: fadeIn 200ms ease;
}
.modal {
  width: min(460px, 94vw);
  max-height: 88vh;
  overflow-y: auto;
  padding: 24px;
  border: 1px solid var(--border);
  border-radius: var(--r-lg);
  background: var(--surface-solid);
  box-shadow: var(--shadow-pop);
  animation: modalIn 260ms var(--ease-out);
}
.modal.modal-wide { width: min(1060px, 96vw); }
.modal h3 { font-size: 17px; margin-bottom: 6px; }
.modal p { margin: 0 0 20px; font-size: 13.5px; color: var(--muted); }
.modal-actions { display: flex; gap: 8px; justify-content: flex-end; }

/* --------------------------- Command palette --------------------------- */
.palette-overlay {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: min(14vh, 120px) 16px 32px;
  background: var(--scrim);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  animation: fadeIn 160ms ease;
}
.palette {
  display: flex;
  flex-direction: column;
  width: min(620px, 96vw);
  max-height: 72vh;
  overflow: hidden;
  border: 1px solid var(--border-strong);
  border-radius: var(--r-lg);
  background: var(--surface-solid);
  box-shadow: var(--shadow-pop);
  animation: paletteIn 220ms var(--ease-out);
}
.palette-search {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px 18px;
  border-bottom: 1px solid var(--border);
  color: var(--subtle);
}
.palette-search input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  color: var(--text);
  font-size: 16px;
  letter-spacing: -0.01em;
}
.palette-search input::placeholder { color: var(--subtle); }
.palette-kbd,
.palette-footer kbd {
  display: inline-grid;
  place-items: center;
  min-width: 20px;
  height: 20px;
  padding: 0 5px;
  border: 1px solid var(--border);
  border-radius: 5px;
  background: var(--surface-2);
  color: var(--subtle);
  font-family: var(--font-sans);
  font-size: 10.5px;
  font-weight: 500;
}
.palette-results {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}
.palette-group + .palette-group { margin-top: 6px; }
.palette-group-label {
  padding: 8px 10px 4px;
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: var(--subtle);
}
.palette-item {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 9px 10px;
  border: none;
  border-radius: var(--r-sm);
  background: transparent;
  color: var(--text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.palette-item.selected { background: var(--accent-soft); }
.palette-item-icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  border-radius: var(--r-xs);
  background: var(--surface-2);
  color: var(--muted);
}
.palette-item.selected .palette-item-icon { background: var(--surface-solid); color: var(--accent); }
.palette-item-text { display: flex; flex-direction: column; min-width: 0; flex: 1; }
.palette-item-label {
  font-size: 13.5px;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.palette-item-desc {
  font-size: 11.5px;
  color: var(--subtle);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.palette-item-arrow { color: var(--subtle); opacity: 0; transition: opacity 120ms ease; }
.palette-item.selected .palette-item-arrow { opacity: 1; color: var(--accent); }
.palette-empty {
  display: grid;
  place-items: center;
  gap: 8px;
  padding: 44px 20px;
  color: var(--subtle);
  font-size: 13px;
  text-align: center;
}
.palette-footer {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  padding: 10px 16px;
  border-top: 1px solid var(--border);
  background: var(--surface-2);
  color: var(--subtle);
  font-size: 11.5px;
}
.palette-footer span { display: inline-flex; align-items: center; gap: 5px; }

/* ------------------------------- Charts -------------------------------- */
.chart-svg { display: block; width: 100%; overflow: visible; }
.chart-line { fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.chart-legend { display: flex; flex-wrap: wrap; gap: 16px; margin-top: 4px; }
.chart-legend .lg { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); }
.chart-legend .sw { width: 9px; height: 9px; border-radius: 2px; }
.ring-track { stroke: var(--elevate); }
.ring-fill { transition: stroke-dashoffset 800ms var(--ease); }

/* Bars: solid, quiet, no glow */
.bar-chart { display: flex; width: 100%; }
.bar-col { display: flex; flex-direction: column; min-width: 0; }
.bar-fill:hover { filter: brightness(1.06); }
.bar-label {
  display: block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* --------------------------- Empty / loading --------------------------- */
.empty { padding: 52px 24px; text-align: center; color: var(--muted); }
.empty .e-ico {
  width: 56px;
  height: 56px;
  margin: 0 auto 14px;
  display: grid;
  place-items: center;
  border-radius: var(--r-lg);
  background: var(--surface-2);
  color: var(--subtle);
}
.empty h3 { font-size: 15px; margin-bottom: 4px; }
.empty p { font-size: 13px; }

.skeleton { position: relative; overflow: hidden; background: var(--elevate); border-radius: var(--r-xs); }
.skeleton::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent, var(--surface-2), transparent);
  animation: shimmer 1.6s ease-in-out infinite;
}
.sk-line { height: 11px; margin-bottom: 9px; }
.sk-line.w60 { width: 60%; }
.sk-line.w40 { width: 40%; }

.spinner {
  display: inline-block;
  width: 16px;
  height: 16px;
  border: 2px solid var(--border-strong);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}

/* ------------------------------ Utility -------------------------------- */
.muted { color: var(--muted); }
.subtle { color: var(--subtle); }
.gradient-text { color: inherit; background: none; -webkit-text-fill-color: currentColor; }
.font-medium { font-weight: 500; }
.text-sm { font-size: 12.5px; }
.text-lg { font-size: 16px; }
.text-center { text-align: center; }
.text-right { text-align: right; }
.nowrap { white-space: nowrap; }
.truncate { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.stack { display: flex; flex-direction: column; gap: 18px; }
.row { display: flex; align-items: center; gap: 10px; }
.row.between { justify-content: space-between; }
.wrap { flex-wrap: wrap; }
.grow { flex: 1; min-width: 0; }
.right { margin-left: auto; }

.mt-0 { margin-top: 0; } .mt-1 { margin-top: 8px; } .mt-2 { margin-top: 16px; } .mt-3 { margin-top: 24px; } .mt-4 { margin-top: 32px; }
.mb-0 { margin-bottom: 0; } .mb-1 { margin-bottom: 8px; } .mb-2 { margin-bottom: 16px; } .mb-3 { margin-bottom: 24px; }
.ml-2 { margin-left: 8px; }

/* Reveal on scroll */
.reveal {
  opacity: 0;
  transform: translateY(10px);
  transition: opacity 420ms var(--ease-out), transform 420ms var(--ease-out);
}
.reveal.in { opacity: 1; transform: none; }

/* ------------------------------ Tooltip -------------------------------- */
.tooltip { position: relative; display: inline-flex; align-items: center; gap: 6px; cursor: help; }
.tooltip .tooltip-text {
  position: absolute;
  bottom: calc(100% + 8px);
  left: 50%;
  z-index: 9999;
  width: 220px;
  margin-left: -110px;
  padding: 7px 10px;
  border: 1px solid var(--border);
  border-radius: var(--r-sm);
  background: var(--surface-solid);
  box-shadow: var(--shadow-pop);
  color: var(--text);
  font-size: 12px;
  text-align: center;
  visibility: hidden;
  opacity: 0;
  transition: opacity 140ms ease;
}
.tooltip:hover .tooltip-text { visibility: visible; opacity: 1; }

/* ---------------------------- Responsive ------------------------------- */
.mobile-scrim { display: none; }
.only-mobile { display: none; }

@media (max-width: 1180px) {
  .grid-kpi { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .grid-main { grid-template-columns: 1fr; }
  .grid-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .profile-grid { grid-template-columns: 1fr; }
}
@media (max-width: 900px) {
  .grid-3, .grid-2 { grid-template-columns: 1fr; }
  .searchbox { min-width: 0; }
  .content { padding: 24px 22px 40px; }
}
@media (max-width: 820px) {
  .sidebar { transform: translateX(-100%); width: 264px; padding-inline: 12px; }
  .sidebar.mobile-open { transform: none; box-shadow: var(--shadow); }
  .sidebar.collapsed { width: 264px; padding-inline: 12px; }
  .sidebar.collapsed .brand-text,
  .sidebar.collapsed .nav-label,
  .sidebar.collapsed .nav-group-label,
  .sidebar.collapsed .nav-badge,
  .sidebar.collapsed .status-mini .txt { opacity: 1; width: auto; }
  .sidebar.collapsed .nav-item { justify-content: flex-start; padding: 0 10px; gap: 10px; }
  .main-area, .main-area.collapsed { margin-left: 0; }
  .mobile-scrim {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 55;
    background: var(--scrim);
    backdrop-filter: blur(4px);
    -webkit-backdrop-filter: blur(4px);
    animation: fadeIn 180ms ease;
  }
  .only-mobile { display: grid; }
  .hide-mobile { display: none !important; }
  .topbar { padding: 0 16px; }
}
@media (max-width: 560px) {
  .grid-kpi { grid-template-columns: 1fr; }
  .rule-grid { grid-template-columns: 1fr; }
  .content { padding: 20px 16px 32px; }
  .page-head h1 { font-size: 24px; }
  .kpi-value { font-size: 28px; }
  .toast-stack { left: 16px; right: 16px; max-width: none; }
}

/* ---------------------------- Keyframes -------------------------------- */
@keyframes pageIn {
  from { opacity: 0; transform: translateY(8px) scale(0.998); }
  to { opacity: 1; transform: none; }
}
@keyframes toastIn {
  from { opacity: 0; transform: translateX(16px) scale(0.98); }
  to { opacity: 1; transform: none; }
}
@keyframes modalIn {
  from { opacity: 0; transform: translateY(8px) scale(0.98); }
  to { opacity: 1; transform: none; }
}
@keyframes paletteIn {
  from { opacity: 0; transform: translateY(8px) scale(0.98); }
  to { opacity: 1; transform: none; }
}
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
@keyframes shimmer {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(100%); }
}
@keyframes indeterminate {
  0% { transform: translateX(-120%); }
  100% { transform: translateX(320%); }
}
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes rise {
  from { transform: scaleY(0); transform-origin: bottom; }
  to { transform: scaleY(1); transform-origin: bottom; }
}
@keyframes dot-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
}

/* ---------------------- Respect reduced motion ------------------------- */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.001ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.001ms !important;
    scroll-behavior: auto !important;
  }
  .reveal { opacity: 1; transform: none; }
}
`;

export function GlobalStyles() {
  return <style dangerouslySetInnerHTML={{ __html: css }} />;
}
