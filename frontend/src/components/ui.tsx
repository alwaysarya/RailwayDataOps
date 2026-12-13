import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { Icon, type IconName } from './Icons';
import { useCountUp } from '../hooks/useCountUp';
import { CHART_PALETTE } from '../styles/charts';

export function Button({
  children,
  variant = 'ghost',
  size = 'md',
  icon,
  onClick,
  disabled,
  block,
  type = 'button',
  style,
}: {
  children?: ReactNode;
  variant?: 'primary' | 'ghost' | 'danger';
  size?: 'sm' | 'md';
  icon?: IconName;
  onClick?: () => void;
  disabled?: boolean;
  block?: boolean;
  type?: 'button' | 'submit';
  style?: React.CSSProperties;
}) {
  const cls = ['btn', `btn-${variant}`, size === 'sm' ? 'btn-sm' : '', block ? 'btn-block' : ''].join(' ');
  return (
    <button type={type} className={cls} onClick={onClick} disabled={disabled} style={style}>
      {icon && <Icon name={icon} size={size === 'sm' ? 15 : 17} />}
      {children}
    </button>
  );
}

export function Card({
  children,
  className = '',
  pad = true,
  hover = false,
  style,
}: {
  children: ReactNode;
  className?: string;
  pad?: boolean;
  hover?: boolean;
  style?: React.CSSProperties;
}) {
  return (
    <div className={`card ${pad ? 'pad' : ''} ${hover ? 'hover' : ''} ${className}`} style={style}>
      {children}
    </div>
  );
}

export function CardHead({
  title,
  sub,
  icon,
  action,
}: {
  title: string;
  sub?: string;
  icon?: IconName;
  action?: ReactNode;
}) {
  return (
    <div className="card-head">
      <div className="card-title">
        {icon && (
          <span className="card-ico">
            <Icon name={icon} size={19} />
          </span>
        )}
        <div>
          <h2>{title}</h2>
          {sub && <div className="sub">{sub}</div>}
        </div>
      </div>
      {action}
    </div>
  );
}

export type PillTone = 'success' | 'warning' | 'danger' | 'info' | 'muted' | 'running';

export function Pill({ tone = 'muted', children }: { tone?: PillTone; children: ReactNode }) {
  return (
    <span className={`pill ${tone}`}>
      <span className="pdot" />
      {children}
    </span>
  );
}

export function SectionHead({
  title,
  sub,
  eyebrow,
  action,
}: {
  title: string;
  sub?: string;
  eyebrow?: string;
  action?: ReactNode;
}) {
  return (
    <div className="section-head">
      <div>
        {eyebrow && <div className="eyebrow-mini">{eyebrow}</div>}
        <h2>{title}</h2>
        {sub && <div className="sub">{sub}</div>}
      </div>
      {action}
    </div>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="kbd">{children}</kbd>;
}

export function Tooltip({ label, children }: { label: string; children: ReactNode }) {
  const id = useId();
  return (
    <span className="tooltip" tabIndex={0} aria-describedby={id}>
      {children}
      <span role="tooltip" id={id} className="tooltip-text">
        {label}
      </span>
    </span>
  );
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
  ariaLabel,
}: {
  tabs: Array<{ id: T; label: string; count?: number }>;
  value: T;
  onChange: (id: T) => void;
  ariaLabel?: string;
}) {
  return (
    <div className="tabs" role="group" aria-label={ariaLabel}>
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          aria-pressed={value === tab.id}
          className={`tab ${value === tab.id ? 'on' : ''}`}
          onClick={() => onChange(tab.id)}
        >
          {tab.label}
          {tab.count != null && <span className="seg-count" style={{ marginLeft: 7 }}>{tab.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function statusTone(status?: string): PillTone {
  switch ((status || '').toLowerCase()) {
    case 'completed':
    case 'healthy':
    case 'available':
    case 'success':
      return 'success';
    case 'running':
    case 'processing':
      return 'running';
    case 'queued':
    case 'pending':
      return 'warning';
    case 'uploaded':
      return 'info';
    case 'warning':
      return 'warning';
    case 'failed':
    case 'error':
    case 'cancelled':
      return 'danger';
    default:
      return 'muted';
  }
}

export function progressTone(status?: string): PillTone {
  return statusTone(status);
}

export function StatCard({
  label,
  value,
  icon,
  delta,
  deltaDir = 'up',
  spark,
  suffix = '',
}: {
  label: string;
  value: number | string;
  icon: IconName;
  delta?: string;
  deltaDir?: 'up' | 'down' | 'flat';
  spark?: number[];
  suffix?: string;
}) {
  const numeric = typeof value === 'number';
  const animated = useCountUp(numeric ? value : 0);
  const display = numeric
    ? Number.isInteger(value)
      ? Math.round(animated).toLocaleString()
      : animated.toFixed(1)
    : value;
  return (
    <div className="card kpi hover">
      <div className="kpi-top">
        <span className="kpi-label">{label}</span>
        <span className="kpi-ico">
          <Icon name={icon} size={19} />
        </span>
      </div>
      <div className="kpi-value">
        {display}
        {suffix}
      </div>
      {delta && (
        <span className={`kpi-delta ${deltaDir}`}>
          <Icon name={deltaDir === 'down' ? 'trend-down' : deltaDir === 'flat' ? 'activity' : 'trend-up'} size={13} />
          {delta}
        </span>
      )}
      {spark && spark.length > 1 && (
        <div className="kpi-spark">
          <Sparkline data={spark} />
        </div>
      )}
    </div>
  );
}

export function EmptyState({
  icon = 'database',
  title,
  message,
  action,
}: {
  icon?: IconName;
  title: string;
  message?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="e-ico">
        <Icon name={icon} size={32} />
      </div>
      <h2>{title}</h2>
      {message && <p>{message}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div role="status" aria-label="Loading content">
      <span className="sr-only">Loading content…</span>
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} aria-hidden="true" className={`skeleton sk-line ${i % 2 ? 'w40' : 'w60'}`} />
      ))}
    </div>
  );
}

export function Modal({
  title,
  children,
  onClose,
  actions,
  wide = false,
}: {
  title: string;
  children?: ReactNode;
  onClose: () => void;
  actions?: ReactNode;
  wide?: boolean;
}) {
  const panelRef = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const panel = panelRef.current;
    const focusableSelector =
      'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';
    const visibleFocusable = () =>
      Array.from(panel?.querySelectorAll<HTMLElement>(focusableSelector) ?? []).filter(
        (element) => element.getClientRects().length > 0 && !element.hasAttribute('hidden'),
      );

    (visibleFocusable()[0] ?? panel)?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        closeRef.current();
        return;
      }
      if (event.key !== 'Tab' || !panel) return;
      const focusable = visibleFocusable();
      if (focusable.length === 0) {
        event.preventDefault();
        return;
      }
      const firstEl = focusable[0];
      const lastEl = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === firstEl) {
        event.preventDefault();
        lastEl.focus();
      } else if (!event.shiftKey && document.activeElement === lastEl) {
        event.preventDefault();
        firstEl.focus();
      }
    };

    document.addEventListener('keydown', onKeyDown);
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = originalOverflow;
      if (previous?.isConnected) previous.focus();
    };
  }, []);

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div
        ref={panelRef}
        className={`modal ${wide ? 'modal-wide' : ''}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        data-lenis-prevent
      >
        <h3 id={titleId}>{title}</h3>
        {children}
        {actions && <div className="modal-actions">{actions}</div>}
      </div>
    </div>
  );
}

export function ProgressRing({
  value,
  size = 120,
  stroke = 10,
  label,
  sublabel,
}: {
  value: number;
  size?: number;
  stroke?: number;
  label?: string;
  sublabel?: string;
}) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(100, value));
  const offset = c - (pct / 100) * c;
  return (
    <div
      style={{ position: 'relative', width: size, height: size }}
      role="img"
      aria-label={`${label ?? Math.round(pct)}${sublabel ? ` ${sublabel}` : ''}`}
    >
      <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }} aria-hidden="true">
        <circle className="ring-track" cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} />
        <circle
          className="ring-fill"
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="var(--accent)"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={offset}
        />
      </svg>
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'grid',
          placeItems: 'center',
          textAlign: 'center',
        }}
      >
        <div>
          <div
            className="display"
            style={{ fontWeight: 680, fontSize: size / 4.4, letterSpacing: '-0.04em' }}
          >
            {label ?? `${Math.round(pct)}%`}
          </div>
          {sublabel && (
            <div style={{ fontSize: 10, color: 'var(--subtle)', letterSpacing: '0.1em', textTransform: 'uppercase', fontWeight: 600 }}>
              {sublabel}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function ProgressBar({ value, label }: { value: number | null; label?: string }) {
  const indeterminate = value == null;
  const bounded = indeterminate ? null : Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;
  return (
    <div
      className="progress"
      role="progressbar"
      aria-label={label ?? (indeterminate ? 'Processing progress' : 'Job progress')}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={bounded ?? undefined}
      aria-valuetext={bounded == null ? 'In progress' : `${Math.round(bounded)}%`}
    >
      <div
        className={`bar ${indeterminate ? 'indeterminate' : ''}`}
        style={bounded == null ? undefined : { width: `${bounded}%` }}
      />
    </div>
  );
}

/* ------------------------- SVG chart graphics ------------------------- */

function buildPath(data: number[], w: number, h: number, pad = 6) {
  if (data.length === 0) return { line: '', area: '', points: [] as { x: number; y: number }[] };
  const max = Math.max(...data, 1);
  const min = Math.min(...data, 0);
  const range = max - min || 1;
  const stepX = data.length > 1 ? (w - pad * 2) / (data.length - 1) : 0;
  const points = data.map((d, i) => ({
    x: pad + i * stepX,
    y: pad + (1 - (d - min) / range) * (h - pad * 2),
  }));
  const line = points
    .map((p, i) => {
      if (i === 0) return `M ${p.x.toFixed(2)} ${p.y.toFixed(2)}`;
      const prev = points[i - 1];
      const cx = (prev.x + p.x) / 2;
      return `C ${cx.toFixed(2)} ${prev.y.toFixed(2)} ${cx.toFixed(2)} ${p.y.toFixed(2)} ${p.x.toFixed(2)} ${p.y.toFixed(2)}`;
    })
    .join(' ');
  const area = `${line} L ${points[points.length - 1].x.toFixed(2)} ${h} L ${points[0].x.toFixed(2)} ${h} Z`;
  return { line, area, points };
}

export function Sparkline({
  data,
  color = 'var(--accent)',
  height = 40,
}: {
  data: number[];
  color?: string;
  height?: number;
}) {
  const w = 200;
  const { line, area } = buildPath(data, w, height, 3);
  const rawId = useId();
  const gid = `spark-${rawId.replace(/[^a-zA-Z0-9_-]/g, '')}`;
  return (
    <svg viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none" style={{ width: '100%', height }} className="chart-svg">
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.28" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill={`url(#${gid})`} />
      <path d={line} fill="none" stroke={color} strokeWidth={2} strokeLinecap="round" />
    </svg>
  );
}

export function AreaChart({
  data,
  labels,
  height = 240,
  color = 'var(--accent)',
  color2 = CHART_PALETTE[1],
  series2,
}: {
  data: number[];
  labels?: string[];
  height?: number;
  color?: string;
  color2?: string;
  series2?: number[];
}) {
  const w = 640;
  const pad = 10;
  const p1 = buildPath(data, w, height - 30, pad);
  const p2 = series2 ? buildPath(series2, w, height - 30, pad) : null;
  const rawId = useId();
  const gid = `area-${rawId.replace(/[^a-zA-Z0-9_-]/g, '')}`;
  return (
    <div>
      <svg viewBox={`0 0 ${w} ${height}`} className="chart-svg" preserveAspectRatio="none" style={{ height }}>
        <defs>
          <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.26" />
            <stop offset="100%" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1={pad} x2={w - pad} y1={(height - 30) * f} y2={(height - 30) * f} stroke="var(--chart-grid)" strokeWidth={1} />
        ))}
        <path d={p1.area} fill={`url(#${gid})`} />
        <path d={p1.line} className="chart-line" stroke={color} />
        {p2 && <path d={p2.line} className="chart-line" stroke={color2} strokeDasharray="6 6" />}
        {p1.points.map((pt, i) => (
          <circle key={i} cx={pt.x} cy={pt.y} r={3} fill={color} stroke="var(--surface)" strokeWidth={1.5} />
        ))}
      </svg>
      {labels && (
        <div className="row between" style={{ marginTop: 8, paddingInline: 6 }}>
          {labels.map((l) => (
            <span key={l} className="subtle" style={{ fontSize: 11 }}>
              {l}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function Donut({
  segments,
  size = 180,
  thickness = 24,
  centerLabel,
  centerSub,
}: {
  segments: { label: string; value: number; color: string }[];
  size?: number;
  thickness?: number;
  centerLabel?: string;
  centerSub?: string;
}) {
  const total = segments.reduce((s, x) => s + x.value, 0) || 1;
  const r = (size - thickness) / 2;
  const c = 2 * Math.PI * r;
  let acc = 0;
  const summary = segments.map((s) => `${s.label} ${s.value}`).join(', ');
  return (
    <div className="row" style={{ gap: 24, flexWrap: 'wrap', justifyContent: 'center' }}>
      <div
        style={{ position: 'relative', width: size, height: size, flex: '0 0 auto' }}
        role="img"
        aria-label={centerSub ? `${centerSub}: ${summary}` : summary}
      >
        <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }} aria-hidden="true">
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--elevate)" strokeWidth={thickness} />
          {segments.map((seg, i) => {
            const len = (seg.value / total) * c;
            const dash = `${len} ${c - len}`;
            const off = -acc;
            acc += len;
            return (
              <circle
                key={i}
                cx={size / 2}
                cy={size / 2}
                r={r}
                fill="none"
                stroke={seg.color}
                strokeWidth={thickness}
                strokeDasharray={dash}
                strokeDashoffset={off}
                strokeLinecap="butt"
                style={{ transition: 'stroke-dasharray 1s var(--ease)' }}
              />
            );
          })}
        </svg>
        <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', textAlign: 'center' }}>
          <div>
            <div className="display" style={{ fontSize: 26, fontWeight: 680, letterSpacing: '-0.04em' }}>{centerLabel}</div>
            {centerSub && <div className="subtle" style={{ fontSize: 10, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.1em' }}>{centerSub}</div>}
          </div>
        </div>
      </div>
      <div className="donut-legend">
        {segments.map((s) => {
          const pct = (s.value / total) * 100;
          return (
            <div key={s.label} className="donut-legend-row">
              <span className="sw" style={{ background: s.color }} />
              <span className="dl-label">{s.label}</span>
              <span className="dl-value">{s.value.toLocaleString()}</span>
              <span className="dl-pct">{pct >= 10 || pct === 0 ? pct.toFixed(0) : pct.toFixed(1)}%</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function BarChart({
  data,
  labels,
  height = 220,
  color = 'var(--accent)',
  formatValue,
  ariaLabel,
}: {
  data: number[];
  labels: string[];
  height?: number;
  color?: string;
  formatValue?: (value: number) => string;
  ariaLabel?: string;
}) {
  const max = Math.max(...data, 1);
  const label = ariaLabel ?? `Bar chart: ${labels.map((l, i) => `${l} ${data[i] ?? 0}`).join(', ')}`;
  return (
    <div
      className="row bar-chart"
      style={{ alignItems: 'flex-end', gap: 10, height, paddingTop: 24 }}
      role="img"
      aria-label={label}
    >
      {data.map((d, i) => (
        <div
          key={i}
          className="bar-col"
          style={{ flex: 1, alignItems: 'center', gap: 8, height: '100%', justifyContent: 'flex-end' }}
        >
          <span className="bar-tip">{`${labels[i]} · ${formatValue ? formatValue(d) : d.toLocaleString()}`}</span>
          <div
            className="bar-fill"
            style={{
              width: '100%',
              maxWidth: 42,
              height: `${Math.max(3, (d / max) * 100)}%`,
              borderRadius: '6px 6px 3px 3px',
              background: color,
              transition: 'height 0.7s var(--ease)',
              animation: 'rise 0.6s var(--ease) both',
              animationDelay: `${i * 45}ms`,
            }}
          />
          <span className="subtle nowrap bar-label" style={{ fontSize: 10.5 }} title={labels[i]}>
            {labels[i]}
          </span>
        </div>
      ))}
    </div>
  );
}
