import { useId, type ReactNode } from 'react';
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
          <h3>{title}</h3>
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
      <h3>{title}</h3>
      {message && <p>{message}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div>
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className={`skeleton sk-line ${i % 2 ? 'w40' : 'w60'}`} />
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
  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className={`modal ${wide ? 'modal-wide' : ''}`} onClick={(e) => e.stopPropagation()}>
        <h3>{title}</h3>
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
    <div style={{ position: 'relative', width: size, height: size }}>
      <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }}>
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
          <div style={{ fontFamily: 'var(--font-display)', fontWeight: 700, fontSize: size / 4.4 }}>
            {label ?? `${Math.round(pct)}%`}
          </div>
          {sublabel && (
            <div style={{ fontSize: 10.5, color: 'var(--subtle)', letterSpacing: '0.08em', textTransform: 'uppercase' }}>
              {sublabel}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function ProgressBar({ value }: { value: number | null }) {
  const indeterminate = value == null;
  return (
    <div className="progress">
      <div
        className={`bar ${indeterminate ? 'indeterminate' : ''}`}
        style={indeterminate ? undefined : { width: `${Math.max(0, Math.min(100, value))}%` }}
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
  return (
    <div className="row" style={{ gap: 22, flexWrap: 'wrap', justifyContent: 'center' }}>
      <div style={{ position: 'relative', width: size, height: size }}>
        <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }}>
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
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 26, fontWeight: 700 }}>{centerLabel}</div>
            {centerSub && <div className="subtle" style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.08em' }}>{centerSub}</div>}
          </div>
        </div>
      </div>
      <div className="stack" style={{ gap: 10 }}>
        {segments.map((s) => (
          <div key={s.label} className="row" style={{ gap: 10 }}>
            <span style={{ width: 10, height: 10, borderRadius: 3, background: s.color, flex: '0 0 10px' }} />
            <span style={{ fontSize: 13, color: 'var(--muted)', minWidth: 90 }}>{s.label}</span>
            <span style={{ fontSize: 13, fontWeight: 700, marginLeft: 'auto' }}>{s.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function BarChart({
  data,
  labels,
  height = 220,
  color = 'var(--accent)',
}: {
  data: number[];
  labels: string[];
  height?: number;
  color?: string;
}) {
  const max = Math.max(...data, 1);
  return (
    <div className="row bar-chart" style={{ alignItems: 'flex-end', gap: 10, height, paddingTop: 10 }}>
      {data.map((d, i) => (
        <div
          key={i}
          className="bar-col"
          style={{ flex: 1, alignItems: 'center', gap: 8, height: '100%', justifyContent: 'flex-end' }}
        >
          <div
            title={`${labels[i]}: ${d.toLocaleString()}`}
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
