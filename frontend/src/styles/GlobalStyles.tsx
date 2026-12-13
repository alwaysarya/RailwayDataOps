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
.card-head :is(h2, h3) { font-size: 14px; font-weight: 600; letter-spacing: -0.012em; }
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
.callout.danger { border-color: color-mix(in srgb, var(--danger) 35%, var(--border)); background: color-mix(in srgb, var(--danger) 7%, var(--surface)); color: var(--danger); }
.callout.danger > svg { color: var(--danger); }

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
.empty :is(h2, h3) { font-size: 15px; margin-bottom: 4px; }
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

/* =========================================================================
   REFINEMENT LAYER — premium pass
   Adds depth, type scale and shared primitives without replacing the
   original tokens. Kept additive so every existing page keeps working.
   ========================================================================= */

:root {
  --r-2xl: 22px;
  --r-3xl: 28px;

  --ease-expo: cubic-bezier(0.16, 1, 0.3, 1);
  --ease-smooth: cubic-bezier(0.4, 0, 0.2, 1);

  --shadow-hair: 0 1px 0 rgba(255, 255, 255, 0.6) inset;
  --shadow-float: 0 1px 2px rgba(0, 0, 0, 0.05), 0 10px 30px -18px rgba(0, 0, 0, 0.35);
  --shadow-hero: 0 30px 80px -50px rgba(0, 0, 0, 0.55);

  --tracking-tight: -0.028em;
  --tracking-tighter: -0.038em;
}

[data-theme='light'] {
  --surface-raised: #ffffff;
  --surface-sunken: #eef0f3;
  --ink-1: #1d1d1f;
  --ink-2: #55555b;
  --ink-3: #8a8a8f;
  --hairline: rgba(0, 0, 0, 0.07);
  --accent-wash: rgba(0, 113, 227, 0.07);
  --hero-glow: radial-gradient(760px 340px at 88% -30%, rgba(0, 113, 227, 0.14), transparent 68%);
}

[data-theme='dark'] {
  --surface-raised: #232326;
  --surface-sunken: #101012;
  --ink-2: #b4b4ba;
  --ink-3: #7a7a80;
  --hairline: rgba(255, 255, 255, 0.08);
  --accent-wash: rgba(10, 132, 255, 0.14);
  --hero-glow: radial-gradient(760px 360px at 86% -20%, rgba(10, 132, 255, 0.26), transparent 70%);
  --shadow-hair: 0 1px 0 rgba(255, 255, 255, 0.05) inset;
  --shadow-float: 0 1px 0 rgba(255, 255, 255, 0.04) inset, 0 18px 40px -26px rgba(0, 0, 0, 0.9);
  --shadow-hero: 0 40px 120px -70px rgba(0, 0, 0, 1);
}

body {
  font-feature-settings: 'cv02', 'cv03', 'cv04', 'cv11', 'ss01';
  font-variant-ligatures: contextual;
  letter-spacing: -0.003em;
}

h1, h2, h3, h4, h5 { text-wrap: balance; }
p { text-wrap: pretty; }

.content {
  max-width: 1280px;
  padding: 30px 36px 72px;
}

/* Page entrance is owned by GSAP now; avoid a double animation. */
.page { animation: none; }

.page-head {
  align-items: flex-end;
  gap: 24px;
  margin-bottom: 26px;
}
.page-head h1 {
  font-size: clamp(26px, 2.4vw, 31px);
  font-weight: 650;
  letter-spacing: var(--tracking-tight);
}
.page-head .sub {
  margin-top: 7px;
  max-width: 680px;
  font-size: 14px;
  line-height: 1.55;
  color: var(--muted);
}
.page-head .eyebrow {
  margin-bottom: 9px;
  font-size: 10.5px;
  letter-spacing: 0.11em;
  font-weight: 650;
}

/* ------------------------------ Surfaces -------------------------------- */
.card {
  border-radius: 16px;
  background: var(--surface);
  box-shadow: var(--shadow-sm);
}
[data-theme='dark'] .card {
  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.045) inset, 0 10px 34px -26px rgba(0, 0, 0, 0.9);
}
.card.hover:hover,
.kpi:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-float);
  border-color: color-mix(in srgb, var(--accent) 22%, var(--border-strong));
}
.card-head { margin-bottom: 18px; }
.card-head :is(h2, h3) { font-size: 14.5px; font-weight: 620; letter-spacing: -0.014em; }
.card-head .sub { font-size: 12px; line-height: 1.45; }
.card-ico {
  border-radius: 9px;
  background: var(--accent-wash);
}

/* --------------------------- Section headers ---------------------------- */
.section-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin: 34px 2px 14px;
  flex-wrap: wrap;
}
.section-head:first-child { margin-top: 0; }
.section-head h2 {
  font-size: 17px;
  font-weight: 620;
  letter-spacing: -0.02em;
}
.section-head .sub {
  margin-top: 3px;
  font-size: 12.5px;
  color: var(--muted);
}
.section-head .eyebrow-mini {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 10.5px;
  font-weight: 650;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--subtle);
  margin-bottom: 5px;
}

/* ------------------------------ KPI cards ------------------------------- */
.grid-kpi { gap: 14px; }
.kpi { padding: 19px 20px 18px; }
.kpi-label { font-size: 11.5px; letter-spacing: 0.005em; }
.kpi-ico {
  border-radius: 9px;
  background: var(--surface-2);
  color: var(--ink-2);
}
.kpi-value { font-size: 32px; letter-spacing: -0.035em; margin-top: 13px; }
.kpi-delta { border-radius: 7px; font-weight: 600; }

/* ------------------------------- Hero ---------------------------------- */
.hero {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(300px, 0.92fr);
  gap: 26px;
  padding: 26px 28px;
  border: 1px solid var(--border);
  border-radius: var(--r-2xl);
  background: var(--surface);
  box-shadow: var(--shadow-hero);
  overflow: hidden;
  isolation: isolate;
}
.hero::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  background: var(--hero-glow);
  pointer-events: none;
}
.hero::after {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  background-image:
    linear-gradient(to right, color-mix(in srgb, var(--border) 55%, transparent) 1px, transparent 1px),
    linear-gradient(to bottom, color-mix(in srgb, var(--border) 55%, transparent) 1px, transparent 1px);
  background-size: 46px 46px;
  mask-image: radial-gradient(620px 360px at 82% 20%, rgba(0, 0, 0, 0.55), transparent 72%);
  opacity: 0.5;
}
.hero-main { display: flex; flex-direction: column; min-width: 0; }
.hero-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 12px;
  font-size: 10.5px;
  font-weight: 650;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--accent);
}
.hero-title {
  font-size: clamp(27px, 3.1vw, 39px);
  font-weight: 640;
  line-height: 1.06;
  letter-spacing: var(--tracking-tighter);
  max-width: 15ch;
}
.hero-title .muted-name { color: var(--ink-3); font-weight: 560; }
.hero-sub {
  margin-top: 12px;
  max-width: 52ch;
  font-size: 14px;
  line-height: 1.55;
  color: var(--muted);
}
.hero-actions { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; margin-top: 20px; }
.hero-foot {
  display: flex;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
  margin-top: auto;
  padding-top: 22px;
}
.hero-stat { display: flex; flex-direction: column; gap: 2px; }
.hero-stat .hv {
  font-family: var(--font-display);
  font-size: 19px;
  font-weight: 640;
  letter-spacing: -0.025em;
  font-variant-numeric: tabular-nums;
}
.hero-stat .hl { font-size: 11px; color: var(--subtle); letter-spacing: 0.02em; }
.hero-divider { width: 1px; height: 30px; background: var(--border); }

.hero-visual {
  position: relative;
  min-height: 300px;
  border-radius: 16px;
  overflow: hidden;
  border: 1px solid var(--border);
  background:
    radial-gradient(120% 110% at 70% 10%, var(--accent-wash), transparent 62%),
    var(--surface-2);
}
.rail-network {
  position: absolute;
  inset: 0;
  color: var(--accent);
}
.rail-network canvas { position: absolute; inset: 0; }
.rail-network-fallback {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  color: var(--accent);
}
.hero-visual-meta {
  position: absolute;
  z-index: 2;
  left: 16px;
  right: 16px;
  bottom: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: color-mix(in srgb, var(--surface-solid) 78%, transparent);
  backdrop-filter: blur(18px) saturate(160%);
  -webkit-backdrop-filter: blur(18px) saturate(160%);
}
.hero-visual-meta .hm-label {
  font-size: 10.5px;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--subtle);
  font-weight: 620;
}
.hero-visual-meta .hm-value { font-size: 13px; font-weight: 600; }
.hero-visual-badge {
  position: absolute;
  z-index: 2;
  top: 14px;
  left: 14px;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 5px 10px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: color-mix(in srgb, var(--surface-solid) 76%, transparent);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  font-size: 11px;
  font-weight: 600;
  color: var(--muted);
}
.hero-visual-badge .live-dot {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--success);
  box-shadow: 0 0 0 3px var(--success-soft);
}

/* Score block inside a hero or card */
.score-block { display: flex; align-items: center; gap: 18px; }
.score-meta { display: flex; flex-direction: column; gap: 3px; }
.score-meta .sv { font-size: 15px; font-weight: 620; letter-spacing: -0.02em; }
.score-meta .sl { font-size: 11.5px; color: var(--subtle); }

/* ---------------------------- Metric strips ----------------------------- */
.metric-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 1px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: var(--border);
  overflow: hidden;
}
.metric {
  padding: 14px 16px;
  background: var(--surface);
}
.metric .m-label {
  font-size: 11px;
  font-weight: 550;
  color: var(--subtle);
  letter-spacing: 0.01em;
}
.metric .m-value {
  margin-top: 5px;
  font-family: var(--font-display);
  font-size: 21px;
  font-weight: 640;
  letter-spacing: -0.03em;
  font-variant-numeric: tabular-nums;
}
.metric .m-foot { margin-top: 3px; font-size: 11px; color: var(--subtle); }
.metric .m-value.up { color: var(--success); }
.metric .m-value.down { color: var(--danger); }

/* Before → after comparison */
.diff {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 12px;
}
.diff-cell {
  padding: 16px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: var(--surface-2);
}
.diff-cell .dc-label { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.09em; color: var(--subtle); font-weight: 620; }
.diff-cell .dc-value { margin-top: 4px; font-family: var(--font-display); font-size: 24px; font-weight: 660; letter-spacing: -0.03em; }
.diff-cell.after { background: color-mix(in srgb, var(--success) 7%, var(--surface)); border-color: color-mix(in srgb, var(--success) 28%, var(--border)); }
.diff-arrow { color: var(--subtle); display: grid; place-items: center; }

/* ------------------------------ Controls -------------------------------- */
.btn { height: 36px; padding: 0 15px; border-radius: 9px; font-weight: 600; letter-spacing: -0.005em; }
.btn-sm { height: 29px; padding: 0 11px; border-radius: 7px; }
.btn-primary { box-shadow: 0 1px 2px rgba(0, 0, 0, 0.14), 0 6px 16px -10px var(--accent); }
.btn-primary:hover { box-shadow: 0 1px 2px rgba(0, 0, 0, 0.14), 0 10px 22px -12px var(--accent); }
.btn-ghost { background: var(--surface-2); }
.btn-quiet {
  color: var(--muted);
  background: transparent;
  border-color: transparent;
}
.btn-quiet:hover { color: var(--text); background: var(--elevate); }
.input, .select, textarea.input { height: 38px; border-radius: 9px; }
.input:focus, .select:focus { box-shadow: 0 0 0 3.5px var(--accent-wash); }

.kbd {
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
  font-weight: 550;
}
.search-hint {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: 4px;
  flex: 0 0 auto;
}
.searchbox { min-width: 250px; height: 34px; border-radius: 9px; }
.topbar-right { gap: 8px; }
.palette-trigger {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 34px;
  padding: 0 9px 0 11px;
  border: 1px solid var(--border);
  border-radius: 9px;
  background: var(--surface-2);
  color: var(--muted);
  font: inherit;
  font-size: 12px;
  font-weight: 550;
  cursor: pointer;
  transition: border-color 140ms ease, background-color 140ms ease, color 140ms ease;
}
.palette-trigger:hover {
  color: var(--text);
  border-color: var(--border-strong);
  background: var(--elevate);
}
.palette-trigger .kbd { height: 19px; font-size: 10px; }

/* Segmented + tabs */
.seg { border-radius: 11px; }
.seg-btn.on { border-radius: 8px; }
.tabs {
  display: flex;
  gap: 2px;
  border-bottom: 1px solid var(--border);
  margin-bottom: 18px;
  overflow-x: auto;
  scrollbar-width: none;
}
.tabs::-webkit-scrollbar { display: none; }
.tab {
  position: relative;
  padding: 9px 12px 11px;
  border: none;
  background: none;
  color: var(--muted);
  font: inherit;
  font-size: 12.5px;
  font-weight: 550;
  white-space: nowrap;
  cursor: pointer;
  transition: color 140ms ease;
}
.tab:hover { color: var(--text); }
.tab.on { color: var(--text); }
.tab.on::after {
  content: '';
  position: absolute;
  left: 10px;
  right: 10px;
  bottom: -1px;
  height: 2px;
  border-radius: 2px;
  background: var(--accent);
}

/* ------------------------------- Sidebar -------------------------------- */
.sidebar { padding: 16px 12px 12px; }
.brand { padding: 4px 8px 16px; margin-bottom: 2px; }
.brand-mark {
  border-radius: 9px;
  background: linear-gradient(160deg, var(--accent-hover), var(--accent));
  box-shadow: 0 6px 16px -8px var(--accent), var(--shadow-hair);
}
.brand-title { font-size: 15.5px; font-weight: 650; letter-spacing: -0.028em; }
.brand-sub { font-size: 10.5px; letter-spacing: 0.06em; text-transform: uppercase; }
.nav-scroll { padding: 6px 2px 10px; }
.nav-group-label { padding: 16px 10px 6px; font-size: 9.8px; letter-spacing: 0.1em; }
.nav-item {
  height: 35px;
  border-radius: 8px;
  font-size: 13px;
  letter-spacing: -0.003em;
}
.nav-item::before {
  content: '';
  position: absolute;
  left: 3px;
  top: 50%;
  width: 2.5px;
  height: 0;
  border-radius: 2px;
  background: var(--accent);
  transform: translateY(-50%);
  transition: height 180ms var(--ease);
}
.nav-item.active::before { height: 15px; }
.nav-item.active { font-weight: 600; }
.sidebar-footer { padding-top: 10px; }
.status-mini { border-radius: 8px; transition: background-color 140ms ease; }
.status-mini:hover { background: var(--elevate); }
.status-mini .txt { font-size: 11px; }

/* -------------------------------- Topbar -------------------------------- */
.topbar {
  height: 60px;
  padding: 0 28px;
  gap: 14px;
}
.topbar-title { font-size: 13.5px; font-weight: 620; letter-spacing: -0.015em; }
.topbar-crumb { font-size: 10.5px; letter-spacing: 0.01em; margin-top: 2px; }
.icon-btn { width: 34px; height: 34px; border-radius: 9px; }
.avatar {
  width: 30px; height: 30px;
  background: linear-gradient(150deg, var(--surface-2), var(--surface-raised));
  font-size: 11px;
}
@media (min-width: 821px) {
  .topbar { position: sticky; }
}

/* ------------------------------- Charts --------------------------------- */
.chart-svg { overflow: visible; }
.bar-chart { gap: 12px; }
.bar-col { position: relative; }
.bar-fill {
  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.22) inset;
  transition: filter 140ms ease, transform 140ms ease;
}
.bar-col:hover .bar-fill { filter: brightness(1.1); }
.bar-col .bar-tip {
  position: absolute;
  top: 0;
  left: 50%;
  z-index: 4;
  transform: translate(-50%, -8px);
  padding: 5px 8px;
  border: 1px solid var(--border);
  border-radius: 7px;
  background: var(--surface-solid);
  box-shadow: var(--shadow-pop);
  color: var(--text);
  font-size: 11px;
  font-weight: 550;
  white-space: nowrap;
  opacity: 0;
  pointer-events: none;
  transition: opacity 130ms ease, transform 130ms ease;
}
.bar-col:hover .bar-tip {
  opacity: 1;
  transform: translate(-50%, -2px);
}
.bar-label { font-variant-numeric: tabular-nums; }
.chart-legend { gap: 14px; }
.chart-legend .lg { font-size: 11.5px; }
.ring-fill { transition: stroke-dashoffset 900ms var(--ease-expo); }

/* Donut legend rows become interactive-looking */
.donut-legend { display: flex; flex-direction: column; gap: 8px; }
.donut-legend-row { display: flex; align-items: center; gap: 9px; font-size: 12.5px; }
.donut-legend-row .sw { width: 9px; height: 9px; border-radius: 3px; flex: 0 0 9px; }
.donut-legend-row .dl-label { color: var(--muted); min-width: 72px; }
.donut-legend-row .dl-value { margin-left: auto; font-weight: 620; font-variant-numeric: tabular-nums; }
.donut-legend-row .dl-pct { color: var(--subtle); font-size: 11px; min-width: 38px; text-align: right; font-variant-numeric: tabular-nums; }

/* ------------------------------- Tables --------------------------------- */
.table-wrap { border-radius: 14px; }
table.tbl { font-size: 12.8px; }
table.tbl thead th {
  padding: 11px 16px;
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  background: color-mix(in srgb, var(--surface-2) 55%, var(--surface));
}
table.tbl tbody td { padding: 13px 16px; }
table.tbl tbody tr:hover { background: var(--accent-wash); }

/* ------------------------------ Empty state ----------------------------- */
.empty { padding: 46px 24px; }
.empty .e-ico {
  width: 52px; height: 52px;
  border-radius: 14px;
  background: var(--surface-2);
  box-shadow: var(--shadow-hair);
}
.empty :is(h2, h3) { font-size: 14.5px; font-weight: 620; }
.empty p { font-size: 12.5px; max-width: 42ch; margin: 0 auto; }

/* ------------------------------ Dropzone -------------------------------- */
.dropzone {
  padding: 52px 26px;
  border-width: 1.5px;
  border-radius: var(--r-2xl);
  background:
    radial-gradient(420px 180px at 50% 0%, var(--accent-wash), transparent 70%),
    var(--surface);
  transition: border-color 180ms ease, background-color 180ms ease, box-shadow 180ms ease;
}
.dropzone:hover, .dropzone.drag {
  border-color: var(--accent);
  box-shadow: 0 0 0 4px var(--accent-wash);
}
.dropzone.drag { background-color: var(--accent-wash); }
.dz-icon {
  width: 58px; height: 58px;
  border-radius: 16px;
  box-shadow: var(--shadow-hair);
}
.dz-title { font-size: 16px; font-weight: 620; letter-spacing: -0.02em; }

/* ----------------------------- Progress -------------------------------- */
.progress { height: 6px; }
.progress .bar { background: linear-gradient(90deg, var(--accent), var(--accent-hover)); }

/* -------------------------- MapReduce stages ---------------------------- */
.stage-rail {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin: 4px 0 18px;
}
.stage-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px 15px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface-2);
  overflow: hidden;
}
.stage-card .sc-num {
  display: grid;
  place-items: center;
  width: 22px; height: 22px;
  border-radius: 50%;
  background: var(--surface-solid);
  border: 1px solid var(--border);
  color: var(--subtle);
  font-size: 10.5px;
  font-weight: 650;
}
.stage-card .sc-name { font-size: 12.5px; font-weight: 600; }
.stage-card .sc-desc { font-size: 11px; color: var(--subtle); line-height: 1.4; }
.stage-card::after {
  content: '';
  position: absolute;
  left: 0; right: 0; bottom: 0;
  height: 2px;
  background: var(--accent);
  transform: scaleX(0);
  transform-origin: left;
  transition: transform 600ms var(--ease-expo);
}
.stage-card.lit::after { transform: scaleX(1); }
.stage-card.lit { border-color: color-mix(in srgb, var(--accent) 30%, var(--border)); }
.stage-card.lit .sc-num { color: var(--accent); border-color: color-mix(in srgb, var(--accent) 35%, var(--border)); }

/* --------------------------- Cluster topology --------------------------- */
.topo { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.topo-node {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 15px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface-2);
}
.topo-node .tn-ico {
  display: grid; place-items: center;
  width: 32px; height: 32px;
  border-radius: 9px;
  background: var(--surface-solid);
  color: var(--muted);
  border: 1px solid var(--border);
}
.topo-node.up .tn-ico { color: var(--success); background: var(--success-soft); border-color: color-mix(in srgb, var(--success) 28%, var(--border)); }
.topo-node.down .tn-ico { color: var(--subtle); }
.topo-node .tn-name { font-size: 12.5px; font-weight: 600; }
.topo-node .tn-status { font-size: 11px; color: var(--subtle); }
.topo-link {
  height: 1px;
  margin: 2px 8px;
  background: repeating-linear-gradient(90deg, var(--border-strong) 0 4px, transparent 4px 8px);
}

/* --------------------------- Key-value rows ----------------------------- */
.kv { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 8px 0; }
.kv + .kv { border-top: 1px solid color-mix(in srgb, var(--border) 55%, transparent); }
.kv .k { font-size: 12.5px; color: var(--muted); }
.kv .v { font-size: 12.5px; font-weight: 550; text-align: right; }

/* ------------------------------ Tooltip -------------------------------- */
.tooltip .tooltip-text { border-radius: 8px; padding: 8px 10px; line-height: 1.4; }

/* ------------------------------ Utility -------------------------------- */
.text-xs { font-size: 11.5px; }
.text-md { font-size: 13.5px; }
.display { font-family: var(--font-display); letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }
.sr-only {
  position: absolute;
  width: 1px; height: 1px;
  padding: 0; margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
.stack-sm { display: flex; flex-direction: column; gap: 10px; }
.stack-lg { display: flex; flex-direction: column; gap: 24px; }

/* --------------------------- Responsive -------------------------------- */
@media (max-width: 1180px) {
  .hero { grid-template-columns: 1fr; }
  .hero-visual { min-height: 260px; }
  .hero-title { max-width: 20ch; }
}
@media (max-width: 900px) {
  .content { padding: 24px 22px 52px; }
  .topbar { padding: 0 20px; }
  .hero { padding: 22px; }
}
@media (max-width: 820px) {
  .topbar { padding: 0 16px; }
  .content { padding: 22px 18px 46px; }
}
@media (max-width: 560px) {
  .content { padding: 20px 14px 40px; }
  .page-head h1 { font-size: 24px; }
  .hero { padding: 18px 16px; border-radius: 18px; }
  .hero-title { font-size: 27px; }
  .hero-actions .btn { flex: 1; justify-content: center; }
  .hero-visual { min-height: 220px; }
  .metric-grid { grid-template-columns: 1fr 1fr; }
  .diff { grid-template-columns: 1fr; }
  .diff-arrow { transform: rotate(90deg); }
  .stage-rail, .topo { grid-template-columns: 1fr; }
  .kpi-value { font-size: 29px; }
}

@media (prefers-reduced-motion: reduce) {
  .reveal { opacity: 1 !important; transform: none !important; }
  .rail-network * { animation: none !important; }
}

/* ---------------------- Editorial visual bands -------------------------- */
.visual-band {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: end;
  gap: 24px;
  min-height: 280px;
  padding: 34px 36px;
  margin: 4px 0 24px;
  border-radius: var(--r-2xl);
  border: 1px solid color-mix(in srgb, #ffffff 12%, transparent);
  overflow: hidden;
  isolation: isolate;
  box-shadow: 0 24px 60px -32px rgba(0, 0, 0, 0.65);
}
.visual-band .vb-img {
  position: absolute;
  inset: 0;
  z-index: -3;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: var(--vb-pos, center);
  transform: scale(1.02);
}
.visual-band .vb-scrim {
  position: absolute;
  inset: 0;
  z-index: -2;
  background:
    linear-gradient(96deg, rgba(7, 13, 21, 0.94) 0%, rgba(7, 13, 21, 0.78) 38%, rgba(7, 13, 21, 0.28) 74%, rgba(7, 13, 21, 0.18) 100%),
    linear-gradient(0deg, rgba(7, 13, 21, 0.55), transparent 60%);
}
.visual-band .vb-grid {
  position: absolute;
  inset: 0;
  z-index: -1;
  opacity: 0.35;
  pointer-events: none;
  background-image:
    linear-gradient(to right, rgba(255, 255, 255, 0.06) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255, 255, 255, 0.06) 1px, transparent 1px);
  background-size: 54px 54px;
  mask-image: radial-gradient(520px 320px at 88% 30%, #000, transparent 72%);
}
.vb-body { max-width: 620px; min-width: 0; }
.vb-tag {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 12px;
  font-size: 10.5px;
  font-weight: 650;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: #7fe9d6;
}
.vb-tag::before {
  content: '';
  width: 18px;
  height: 1.5px;
  border-radius: 2px;
  background: currentColor;
  opacity: 0.7;
}
.vb-title {
  font-family: var(--font-display);
  font-size: clamp(26px, 3.4vw, 38px);
  font-weight: 640;
  line-height: 1.05;
  letter-spacing: var(--tracking-tighter);
  color: #f4f9fd;
  max-width: 20ch;
  text-wrap: balance;
}
.vb-text {
  margin-top: 12px;
  max-width: 54ch;
  font-size: 14px;
  line-height: 1.6;
  color: rgba(215, 231, 243, 0.78);
}
.vb-actions { display: flex; flex-wrap: wrap; gap: 9px; margin-top: 20px; }
.vb-aside { align-self: end; min-width: 0; }
.vb-stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(96px, 1fr));
  gap: 1px;
  overflow: hidden;
  border-radius: 14px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.1);
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
}
.vb-stat { padding: 14px 16px; background: rgba(9, 17, 27, 0.55); }
.vb-stat .vs-label {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: rgba(190, 212, 228, 0.65);
}
.vb-stat .vs-value {
  margin-top: 4px;
  font-family: var(--font-display);
  font-size: 22px;
  font-weight: 640;
  letter-spacing: -0.02em;
  color: #f2f8fd;
  font-variant-numeric: tabular-nums;
}

/* Light theme keeps the band dark on purpose: it is an editorial break. */
[data-theme='light'] .visual-band { border-color: rgba(9, 17, 27, 0.2); }

/* ------------------------- Artwork figures ------------------------------ */
.asset-figure {
  position: relative;
  margin: 0;
  border-radius: var(--r-lg);
  overflow: hidden;
  border: 1px solid var(--border);
  background: var(--surface-2);
  aspect-ratio: 16 / 9;
}
.asset-figure img { width: 100%; height: 100%; object-fit: cover; display: block; }
.asset-figure figcaption {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 24px 14px 10px;
  font-size: 11.5px;
  color: rgba(226, 238, 248, 0.8);
  background: linear-gradient(0deg, rgba(6, 11, 18, 0.82), transparent);
}

/* --------------------------- Visual tiles ------------------------------- */
.visual-tile {
  position: relative;
  min-height: 96px;
  border-radius: 13px;
  overflow: hidden;
  border: 1px solid var(--border);
  isolation: isolate;
  display: flex;
  align-items: flex-end;
}
.visual-tile img {
  position: absolute;
  inset: 0;
  z-index: -2;
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0.55;
}
.visual-tile .vt-scrim {
  position: absolute;
  inset: 0;
  z-index: -1;
  background: linear-gradient(90deg, rgba(7, 13, 21, 0.85), rgba(7, 13, 21, 0.32));
}
.visual-tile.tone-success .vt-scrim { background: linear-gradient(90deg, rgba(7, 13, 21, 0.85), rgba(20, 90, 70, 0.45)); }
.visual-tile.tone-warning .vt-scrim { background: linear-gradient(90deg, rgba(7, 13, 21, 0.85), rgba(110, 80, 20, 0.45)); }
.visual-tile.tone-danger .vt-scrim { background: linear-gradient(90deg, rgba(7, 13, 21, 0.85), rgba(120, 35, 45, 0.45)); }
.visual-tile .vt-body { position: relative; padding: 12px 14px; }
.visual-tile .vt-label {
  display: block;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: rgba(198, 218, 233, 0.72);
}
.visual-tile .vt-value {
  display: block;
  margin-top: 3px;
  font-family: var(--font-display);
  font-size: 19px;
  font-weight: 640;
  letter-spacing: -0.02em;
  color: #f2f8fd;
  font-variant-numeric: tabular-nums;
}

/* ----------------------- Hero network backdrop -------------------------- */
.hero-visual .hero-visual-bg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0.5;
  mix-blend-mode: screen;
  pointer-events: none;
}
[data-theme='light'] .hero-visual .hero-visual-bg { opacity: 0.32; mix-blend-mode: normal; }

/* ----------------------- Product finish and motion ---------------------- */
.page-head {
  position: relative;
  padding-bottom: 12px;
}
.page-head::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 1px;
  background: linear-gradient(90deg, color-mix(in srgb, var(--accent) 30%, var(--border)), var(--border) 38%, transparent 100%);
  transform-origin: left center;
}
.card {
  position: relative;
  border: 1px solid var(--border);
  background: linear-gradient(155deg, color-mix(in srgb, var(--surface) 96%, var(--accent) 4%), var(--surface) 46%);
  transition: transform 260ms var(--ease), border-color 260ms var(--ease), box-shadow 260ms var(--ease), background-color 260ms var(--ease);
}
.card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 18px;
  right: 18px;
  height: 1px;
  background: linear-gradient(90deg, transparent, color-mix(in srgb, var(--text) 14%, transparent), transparent);
  pointer-events: none;
}
.card.hover:hover,
.kpi:hover {
  transform: translateY(-3px);
  box-shadow: var(--shadow-float);
  border-color: color-mix(in srgb, var(--accent) 28%, var(--border-strong));
}
.kpi {
  background:
    radial-gradient(260px 100px at 100% 0%, color-mix(in srgb, var(--accent) 8%, transparent), transparent 75%),
    var(--surface);
  transition: transform 280ms var(--ease), border-color 280ms var(--ease), box-shadow 280ms var(--ease);
}
.btn {
  transition: transform 170ms var(--ease), box-shadow 220ms var(--ease), background-color 170ms var(--ease), border-color 170ms var(--ease), color 170ms var(--ease);
}
.btn:not(:disabled):active { transform: scale(0.975); }
.nav-item { transition: color 180ms var(--ease), background-color 180ms var(--ease), transform 180ms var(--ease); }
.nav-item:not(.active):hover { transform: translateX(2px); }
table.tbl tbody tr { transition: background-color 150ms ease; }
.visual-band { box-shadow: var(--shadow-sm); }
.empty .e-ico {
  position: relative;
  color: var(--accent);
  background: radial-gradient(circle at 50% 45%, color-mix(in srgb, var(--accent) 15%, var(--surface)), var(--surface-2) 74%);
  border: 1px solid color-mix(in srgb, var(--accent) 12%, var(--border));
}
.empty .e-ico::after {
  content: '';
  position: absolute;
  inset: -5px;
  border: 1px solid color-mix(in srgb, var(--accent) 20%, transparent);
  border-radius: 18px;
  opacity: 0;
  animation: signal-halo 2.8s var(--ease) infinite;
  pointer-events: none;
}
.hero-visual {
  background:
    radial-gradient(100% 110% at 72% 0%, rgba(22, 119, 196, 0.25), transparent 62%),
    #08131f;
  border-color: rgba(126, 176, 212, 0.22);
}
.hero-visual .hero-visual-bg,
[data-theme='light'] .hero-visual .hero-visual-bg {
  opacity: 0.86;
  mix-blend-mode: screen;
}
.hero-visual-meta {
  color: #f4f8fc;
  border-color: rgba(255, 255, 255, 0.16);
  background: rgba(9, 18, 29, 0.72);
}
.hero-visual-meta .hm-label { color: rgba(210, 224, 236, 0.68); }
.hero-visual-badge {
  color: #eef6fc;
  border-color: rgba(255, 255, 255, 0.16);
  background: rgba(9, 18, 29, 0.7);
}
.hero-visual-badge .live-dot { animation: live-signal 2.4s ease-in-out infinite; }

@keyframes signal-halo {
  0%, 100% { opacity: 0; transform: scale(0.96); }
  35% { opacity: 0.45; }
  72% { opacity: 0; transform: scale(1.08); }
}
@keyframes live-signal {
  0%, 100% { box-shadow: 0 0 0 3px var(--success-soft), 0 0 0 0 color-mix(in srgb, var(--success) 24%, transparent); }
  50% { box-shadow: 0 0 0 3px var(--success-soft), 0 0 0 6px transparent; }
}

@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .visual-band .vb-img,
  .asset-figure img { transition: transform 700ms var(--ease); }
  .visual-band:hover .vb-img,
  .asset-figure:hover img { transform: scale(1.025); }
}

@media (prefers-reduced-motion: reduce) {
  .empty .e-ico::after,
  .hero-visual-badge .live-dot { animation: none; }
  *, *::before, *::after {
    scroll-behavior: auto !important;
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
  }
}

@media (max-width: 820px) {
  .visual-band { grid-template-columns: 1fr; padding: 26px 22px; min-height: 240px; }
  .vb-aside { width: 100%; }
  .vb-stats { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 560px) {
  .visual-band { padding: 22px 18px; border-radius: 18px; }
  .vb-title { font-size: 25px; }
}

/* ------------------------------ Auth gate ------------------------------ */
.auth-shell {
  position: relative;
  z-index: 1;
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 40px 20px;
}
.auth-card {
  width: 100%;
  max-width: 430px;
  padding: 30px;
  border-radius: 20px;
  box-shadow: 0 24px 70px -32px rgba(0, 0, 0, 0.42);
}
.auth-brand {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 26px;
}
.auth-mark {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 13px;
  color: #fff;
  background: var(--accent);
  box-shadow: 0 8px 20px -10px var(--accent);
}
.auth-brand-name { font-weight: 700; font-size: 17px; letter-spacing: -0.02em; }
.auth-brand-sub { color: var(--muted); font-size: 12px; }
.auth-heading h1 { font-size: 25px; letter-spacing: -0.03em; margin-bottom: 4px; }
.auth-heading .sub { margin-bottom: 22px; }
.auth-note {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
  color: var(--muted);
  font-size: 12px;
  line-height: 1.55;
}
.auth-status { text-align: center; padding: 6px 0 2px; }
.auth-status-icon {
  display: inline-grid;
  place-items: center;
  width: 52px;
  height: 52px;
  margin-bottom: 16px;
  border-radius: 50%;
  color: var(--accent);
  background: var(--accent-wash, var(--surface-2));
}
.auth-status h1 { font-size: 22px; letter-spacing: -0.02em; margin-bottom: 10px; }
.auth-status-body { color: var(--muted); font-size: 13.5px; line-height: 1.6; }
.auth-status-body p + p { margin-top: 10px; }
.auth-status-body code {
  font-size: 12px;
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--surface-2);
  color: var(--text);
}
.auth-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
  margin-top: 22px;
  flex-wrap: wrap;
}
.auth-loading {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 22px 4px;
}
.auth-loading-title { font-weight: 600; margin-bottom: 3px; }
.auth-spinner {
  width: 34px;
  height: 34px;
  flex: none;
  border-radius: 50%;
  border: 3px solid var(--border);
  border-top-color: var(--accent);
  animation: authSpin 750ms linear infinite;
}
@keyframes authSpin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
  .auth-spinner { animation-duration: 2.4s; }
}

/* ----------------------- Unified product refinement --------------------- */
:root {
  --sidebar-w: 260px;
  --topbar-h: 64px;
  --space-1: 4px;
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-5: 20px;
  --space-6: 24px;
  --space-8: 32px;
  --radius-control: 9px;
  --radius-card: 17px;
  --motion-fast: 140ms;
  --motion-base: 220ms;
  --ease-ui: cubic-bezier(0.32, 0.72, 0, 1);
  --r-lg: 16px;
}

[data-theme='light'] {
  --bg: #f3f5f8;
  --bg-2: #f8f9fb;
  --surface-2: #f2f4f7;
  --material: rgba(248, 249, 251, 0.82);
  --border: rgba(26, 39, 57, 0.085);
  --border-strong: rgba(26, 39, 57, 0.16);
  --shadow-sm: 0 1px 2px rgba(23, 35, 52, 0.035), 0 5px 16px -12px rgba(23, 35, 52, 0.18);
  --shadow-float: 0 1px 2px rgba(23, 35, 52, 0.04), 0 16px 36px -24px rgba(23, 35, 52, 0.3);
}

[data-theme='dark'] {
  --bg: #101114;
  --bg-2: #151619;
  --surface: #1b1c20;
  --surface-solid: #1b1c20;
  --surface-2: #24262b;
  --material: rgba(20, 21, 24, 0.84);
  --accent: #64aaff;
  --accent-hover: #82bcff;
  --info: #64aaff;
  --info-soft: rgba(100, 170, 255, 0.16);
  --border: rgba(255, 255, 255, 0.085);
  --border-strong: rgba(255, 255, 255, 0.16);
}

body {
  background-color: var(--bg);
  letter-spacing: -0.004em;
}
.bg-atmosphere {
  background:
    radial-gradient(900px 500px at 92% -16%, color-mix(in srgb, var(--accent) 7%, transparent), transparent 68%),
    linear-gradient(180deg, color-mix(in srgb, var(--surface-2) 46%, var(--bg)) 0%, var(--bg) 380px);
}
[data-theme='dark'] .bg-atmosphere {
  background:
    radial-gradient(1000px 560px at 90% -18%, color-mix(in srgb, var(--accent) 11%, transparent), transparent 68%),
    linear-gradient(180deg, #141519 0%, var(--bg) 480px);
}

.content {
  max-width: 1480px;
  padding: 34px clamp(var(--space-6), 3.2vw, 48px) 76px;
}
.topbar {
  min-height: var(--topbar-h);
  padding-inline: clamp(18px, 2.5vw, 36px);
  transition: background-color var(--motion-base) var(--ease-ui), border-color var(--motion-base) var(--ease-ui);
}
body, .sidebar, .card, .btn, .input, .select, .nav-item, .icon-btn, .pill {
  transition-timing-function: var(--ease-ui);
}
.sidebar {
  transition: width var(--dur) var(--ease-ui), padding var(--dur) var(--ease-ui), transform var(--dur) var(--ease-ui), background-color var(--motion-base) var(--ease-ui), border-color var(--motion-base) var(--ease-ui);
}
.sidebar {
  background: color-mix(in srgb, var(--material) 94%, var(--bg));
  box-shadow: 1px 0 0 color-mix(in srgb, var(--border) 70%, transparent);
}
.brand { padding-bottom: 18px; }
.brand-mark { border-radius: 10px; }
.nav-scroll { padding-top: 10px; }
.nav-group + .nav-group { margin-top: 3px; }
.nav-item { height: 37px; border-radius: var(--radius-control); }
.nav-item.active {
  background: color-mix(in srgb, var(--accent) 10%, var(--surface));
}
.nav-item.active::before { left: 2px; }

.page-head { margin-bottom: 30px; }
.page-head .sub { max-width: 62ch; }
.section-head { margin-top: 40px; margin-bottom: 16px; }
.section-head h2 { font-size: 18px; }
.card {
  border-radius: var(--radius-card);
  background: linear-gradient(145deg, color-mix(in srgb, var(--surface) 98%, var(--accent) 2%), var(--surface) 58%);
  transition: color var(--motion-base) var(--ease-ui), background-color var(--motion-base) var(--ease-ui), border-color var(--motion-base) var(--ease-ui), box-shadow var(--motion-base) var(--ease-ui), transform var(--motion-base) var(--ease-ui);
}
.card.pad { padding: 22px; }
.card-head { margin-bottom: 20px; }
.kpi { min-height: 136px; padding: 20px 21px; }
.kpi-value { font-size: clamp(28px, 2.2vw, 34px); }

.btn { min-height: 38px; }
.btn-sm { min-height: 30px; }
.btn-primary { background-image: linear-gradient(180deg, color-mix(in srgb, #fff 9%, var(--accent)), var(--accent)); }
[data-theme='dark'] .btn-primary { color: #09111d; }
.icon-btn:hover { transform: translateY(-1px); }
.input, .select { transition: color var(--motion-base) var(--ease-ui), background-color var(--motion-base) var(--ease-ui), border-color var(--motion-fast) var(--ease-ui), box-shadow var(--motion-fast) var(--ease-ui); }
.tooltip:focus-visible .tooltip-text { visibility: visible; opacity: 1; }
.dropzone:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
.toast-stack { pointer-events: none; }
.toast { pointer-events: auto; }
.modal-actions { flex-wrap: wrap; }
.mobile-scrim { border: 0; padding: 0; cursor: pointer; }
.input, .select, textarea.input {
  background-color: color-mix(in srgb, var(--surface-solid) 92%, var(--surface-2));
}
.field > label { color: var(--ink-2, var(--muted)); }

.table-wrap { box-shadow: inset 0 1px 0 color-mix(in srgb, var(--text) 2%, transparent); }
table.tbl tbody td { height: 54px; }
.pill { border: 1px solid color-mix(in srgb, currentColor 12%, transparent); }

@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .card.hover:hover, .kpi:hover { transform: translateY(-2px); }
  .btn:not(:disabled):hover { transform: translateY(-1px); }
}

@media (max-width: 1180px) {
  .content { max-width: 100%; }
  .hero { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 900px) {
  .content { padding: 26px 22px 56px; }
  .topbar { min-height: 60px; }
  .card.pad { padding: 19px; }
}
@media (max-width: 820px) {
  .sidebar { box-shadow: 18px 0 48px -30px rgba(0, 0, 0, 0.55); }
  .topbar { min-height: 58px; }
  .content { padding: 24px 20px 48px; }
}
@media (max-width: 560px) {
  .content { padding: 20px 16px 40px; }
  .page-head { align-items: flex-start; gap: 14px; margin-bottom: 22px; }
  .page-head h1 { font-size: 25px; }
  .section-head { margin-top: 32px; }
  .grid-kpi { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .kpi { min-height: 120px; padding: 15px; }
  .kpi-value { margin-top: 10px; font-size: 26px; }
  .kpi-ico { width: 28px; height: 28px; }
  .card.pad { padding: 16px; }
  .card-head { gap: 9px; }
  .hero-actions .btn { flex: 1 1 100%; }
  table.tbl thead th, table.tbl tbody td { padding-inline: 12px; }
}
@media (max-width: 380px) {
  .grid-kpi { grid-template-columns: 1fr; }
  .topbar { gap: 8px; padding-inline: 12px; }
  .topbar-crumb, .avatar { display: none; }
}
@media (max-width: 560px) {
  .page-head > .row { width: 100%; align-items: stretch; }
  .page-head > .row > select.select { width: auto !important; min-width: 0; flex: 1 1 100%; }
  .page-head > .row > .btn { flex: 1 1 auto; }
  .modal-overlay { padding: 12px; }
  .modal, .modal.modal-wide { width: 100%; max-height: 92dvh; padding: 20px; }
  .modal-actions > .btn { flex: 1 1 auto; }
  .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 360px) {
  .content { padding-inline: 12px; }
  .topbar { padding-inline: 10px; }
  .topbar-title { max-width: 15ch; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .modal, .modal.modal-wide { padding: 16px; }
}

/* ------------------------ Final quality pass ---------------------------- */
/* Keep the product chrome quiet; reserve expressive treatments for the hero. */
.page-head { padding-bottom: 0; }
.page-head::after { content: none; display: none; }
.card, .card.kpi {
  background: var(--surface);
}
.card::before { content: none; display: none; }
.hero-visual-badge .live-dot { animation: none; }
.hero-visual-badge .live-dot.is-live { animation: live-signal 2.4s ease-in-out infinite; }
.hero-visual-badge .live-dot.is-idle { background: var(--warning); box-shadow: 0 0 0 3px var(--warning-soft); }

/* Prevent long data labels and intrinsic grid widths from forcing page overflow. */
.page, .content, .page .grid, .page .stack, .page-head > *, .card-head > * {
  min-width: 0;
}
.page :where(h1, h2, h3, p, .td-strong, .td-muted, .subtle, .mono) {
  overflow-wrap: anywhere;
}
.table-wrap {
  max-width: 100%;
  overscroll-behavior-inline: contain;
  scrollbar-width: thin;
}
.modal, .palette { overscroll-behavior: contain; }

/* Compact the desktop chrome before the mobile navigation breakpoint. */
@media (max-width: 1100px) and (min-width: 821px) {
  .sidebar { width: 232px; }
  .sidebar.collapsed { width: var(--sidebar-w-collapsed); }
  .main-area { margin-left: 232px; }
  .main-area.collapsed { margin-left: var(--sidebar-w-collapsed); }
  .topbar { gap: 8px; padding-inline: 16px; }
  .topbar-right { gap: 4px; }
  .searchbox { min-width: 150px; }
  .palette-trigger { width: 36px; padding-inline: 0; justify-content: center; }
  .palette-trigger span, .palette-trigger .kbd { display: none; }
}

@media (max-width: 820px) {
  .sidebar { overscroll-behavior: contain; }
  .content { width: 100%; max-width: 100%; overflow-x: hidden; }
  .main-area { width: 100%; max-width: 100%; overflow-x: hidden; }
  .page { width: 100%; max-width: 100%; overflow-x: hidden; }
  .page-head { align-items: flex-start; }
  .page-head > * { max-width: 100%; }
  .table-wrap { -webkit-overflow-scrolling: touch; }
  .bar-chart { flex-wrap: wrap; min-width: 0; }
  .bar-col { flex: 1 1 56px !important; max-width: 84px; }
  .bar-tip { max-width: min(220px, 70vw); white-space: normal; }
}

@media (max-width: 560px) {
  html, body, #root, .app-shell { max-width: 100vw; overflow-x: hidden; }
  .card, .card-head, .grid, .row, .stack { min-width: 0; max-width: 100%; }
  .page-head > .row { flex-wrap: wrap; }
  .page-head > .row > .select,
  .page-head > .row > select.select { min-width: 0 !important; max-width: 100%; }
  .page-head > .row > .btn { min-width: 0; }
  .kv { align-items: flex-start; gap: 12px; }
  .kv .k { flex: 0 0 38%; }
  .kv .v { min-width: 0; overflow-wrap: anywhere; }
  .lineage-canvas { max-width: calc(100vw - 32px); }
  .visual-band { grid-template-columns: minmax(0, 1fr); }
  .vb-aside { width: 100%; }
  .vb-stats { width: 100%; }
  .dropdown-menu, .palette { max-width: calc(100vw - 24px); }
}

@media (max-width: 380px) {
  .grid-kpi { grid-template-columns: minmax(0, 1fr); }
  .metric-grid { grid-template-columns: minmax(0, 1fr); }
  .stat-strip { gap: 7px; }
  .stat-chip { min-width: 0; padding: 8px 10px; }
  .hero-foot { gap: 10px; }
  .hero-divider { height: 24px; }
  .topbar-title { max-width: 12ch; }
}

`;

export function GlobalStyles() {
  return <style dangerouslySetInnerHTML={{ __html: css }} />;
}
