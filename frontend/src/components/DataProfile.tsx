import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, type ColumnProfile, type DatasetProfile } from '../services/api';
import { useApp } from '../context/AppContext';
import { Icon } from './Icons';
import { Button, EmptyState, Pill, Skeleton, type PillTone } from './ui';

const TYPE_TONE: Record<string, PillTone> = {
  integer: 'info',
  float: 'info',
  datetime: 'success',
  boolean: 'warning',
  categorical: 'running',
  text: 'muted',
  empty: 'danger',
};

const NUMERIC_KEYS = [
  'count', 'min', 'q1', 'median', 'mean', 'q3', 'max', 'std', 'iqr',
  'skewness', 'kurtosis', 'zeros', 'negative', 'invalid',
];
const DATETIME_KEYS = ['count', 'earliest', 'latest', 'span_days', 'invalid'];
const TEXT_KEYS = ['count', 'min_length', 'max_length', 'avg_length', 'most_common'];

const STAT_LABELS: Record<string, string> = {
  count: 'Parsed values',
  invalid: 'Invalid values',
  min: 'Minimum',
  max: 'Maximum',
  mean: 'Mean',
  median: 'Median',
  std: 'Std. deviation',
  q1: 'Q1 (25%)',
  q3: 'Q3 (75%)',
  iqr: 'IQR',
  skewness: 'Skewness',
  kurtosis: 'Kurtosis',
  zeros: 'Zeros',
  negative: 'Negative values',
  min_length: 'Min length',
  max_length: 'Max length',
  avg_length: 'Avg. length',
  most_common: 'Most common',
  earliest: 'Earliest',
  latest: 'Latest',
  span_days: 'Span (days)',
};

function formatValue(value: number | string | null): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'number') {
    return Number.isInteger(value)
      ? value.toLocaleString()
      : value.toLocaleString(undefined, { maximumFractionDigits: 4 });
  }
  return String(value);
}

function formatBytes(bytes: number): string {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / 1024 ** i).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}

function missingTone(pct: number): PillTone {
  if (pct >= 25) return 'danger';
  if (pct >= 5) return 'warning';
  return 'success';
}

function duplicateTone(pct: number): PillTone {
  if (pct >= 10) return 'danger';
  if (pct > 0) return 'warning';
  return 'success';
}

function DistributionBars({ column }: { column: ColumnProfile }) {
  const bins = column.distribution.bins;
  if (bins.length === 0) {
    return <p className="subtle text-sm">No distribution data available for this column.</p>;
  }
  const max = Math.max(...bins.map((b) => b.count), 1);
  return (
    <div className="stack" style={{ gap: 10 }}>
      {bins.map((bin, i) => (
        <div key={`${bin.label}-${i}`}>
          <div className="row between" style={{ gap: 12 }}>
            <span className="text-sm truncate" style={{ maxWidth: '72%' }} title={bin.label}>
              {bin.label}
            </span>
            <span className="text-sm mono subtle">
              {bin.count.toLocaleString()} · {bin.percentage}%
            </span>
          </div>
          <div className="progress" style={{ height: 7, marginTop: 5 }}>
            <div className="bar" style={{ width: `${Math.max(1, (bin.count / max) * 100)}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}

function TopValues({ column }: { column: ColumnProfile }) {
  if (column.top_values.length === 0) {
    return <p className="subtle text-sm">No values available for this column.</p>;
  }
  const max = Math.max(...column.top_values.map((v) => v.count), 1);
  return (
    <div className="stack" style={{ gap: 10 }}>
      {column.top_values.map((item, i) => (
        <div key={`${item.value}-${i}`}>
          <div className="row between" style={{ gap: 12 }}>
            <span className="text-sm truncate" style={{ maxWidth: '72%' }} title={item.value}>
              {item.value || '(empty)'}
            </span>
            <span className="text-sm mono subtle">
              {item.count.toLocaleString()} · {item.percentage}%
            </span>
          </div>
          <div className="progress" style={{ height: 7, marginTop: 5 }}>
            <div
              className="bar"
              style={{ width: `${Math.max(1, (item.count / max) * 100)}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

function ColumnDetails({ column }: { column: ColumnProfile }) {
  const keys =
    column.type === 'integer' || column.type === 'float'
      ? NUMERIC_KEYS
      : column.type === 'datetime'
        ? DATETIME_KEYS
        : TEXT_KEYS;
  const stats = keys.filter((key) => column.stats[key] !== undefined);

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row wrap between" style={{ gap: 12 }}>
        <div>
          <div className="row" style={{ gap: 8 }}>
            <strong style={{ fontSize: 15 }}>{column.name}</strong>
            <Pill tone={TYPE_TONE[column.type] ?? 'muted'}>{column.type}</Pill>
            {column.semantic_type && (
              <span className="subtle text-sm">railway field: {column.semantic_type}</span>
            )}
          </div>
          <div className="subtle text-sm" style={{ marginTop: 4 }}>
            {column.present.toLocaleString()} present · {column.unique.toLocaleString()} unique (
            {column.unique_percentage}%) · {column.missing.toLocaleString()} missing
          </div>
        </div>
        <Pill tone={missingTone(column.missing_percentage)}>
          {column.missing_percentage}% missing
        </Pill>
      </div>

      <div className="grid grid-3" style={{ gap: 10 }}>
        {stats.map((key) => (
          <div
            key={key}
            className="stat-chip"
            style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 3 }}
          >
            <span className="subtle" style={{ fontSize: 10.5, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
              {STAT_LABELS[key] ?? key}
            </span>
            <span className="td-strong text-sm mono" style={{ wordBreak: 'break-word' }}>
              {formatValue(column.stats[key])}
            </span>
          </div>
        ))}
      </div>

      {column.type === 'integer' || column.type === 'float' ? (
        <>
          <div>
            <div className="td-strong text-sm" style={{ marginBottom: 10 }}>
              Distribution
            </div>
            <DistributionBars column={column} />
          </div>

          {column.outliers && column.outliers.count > 0 && (
            <div
              style={{
                border: '1px solid color-mix(in srgb, var(--warning) 40%, var(--border))',
                background: 'color-mix(in srgb, var(--warning) 7%, var(--surface))',
                borderRadius: 'var(--r-md)',
                padding: 14,
              }}
            >
              <div className="row between wrap" style={{ gap: 10 }}>
                <div className="row" style={{ gap: 8 }}>
                  <Icon name="alert" size={16} />
                  <span className="td-strong text-sm">IQR outliers</span>
                </div>
                <Pill tone="warning">
                  {column.outliers.count.toLocaleString()} values ({column.outliers.percentage}%)
                </Pill>
              </div>
              <div className="subtle text-sm" style={{ marginTop: 8 }}>
                Expected range {formatValue(column.outliers.lower_bound)} –{' '}
                {formatValue(column.outliers.upper_bound)} · 1.5 × IQR fences
              </div>
              {column.outliers.samples.length > 0 && (
                <div className="row wrap" style={{ gap: 6, marginTop: 8 }}>
                  {column.outliers.samples.map((sample) => (
                    <span key={String(sample)} className="pill muted">
                      {formatValue(sample)}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}

          <div>
            <div className="td-strong text-sm" style={{ marginBottom: 10 }}>
              Most frequent values
            </div>
            <TopValues column={column} />
          </div>
        </>
      ) : column.type === 'datetime' ? (
        <div>
          <div className="td-strong text-sm" style={{ marginBottom: 10 }}>
            Values over time
          </div>
          <DistributionBars column={column} />
        </div>
      ) : (
        <div>
          <div className="td-strong text-sm" style={{ marginBottom: 10 }}>
            Top values
          </div>
          <TopValues column={column} />
        </div>
      )}
    </div>
  );
}

export function DataProfile({
  datasetId,
  hasCleaned = false,
}: {
  datasetId: string;
  hasCleaned?: boolean;
}) {
  const { toast } = useApp();
  const [source, setSource] = useState<'original' | 'cleaned'>('original');
  const [profile, setProfile] = useState<DatasetProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [filter, setFilter] = useState('');

  const load = useCallback(
    async (refresh = false) => {
      setLoading(true);
      setError(null);
      try {
        const data = await api.getDatasetProfile(datasetId, { source, refresh });
        setProfile(data);
        setSelected((prev) =>
          prev && data.column_profiles.some((c) => c.name === prev)
            ? prev
            : data.column_profiles[0]?.name ?? null,
        );
        if (refresh) toast('Profile recomputed from the source file', 'success');
      } catch (err) {
        setProfile(null);
        setSelected(null);
        setError((err as Error).message);
      } finally {
        setLoading(false);
      }
    },
    [datasetId, source, toast],
  );

  useEffect(() => {
    load(false);
  }, [load]);

  const columns = useMemo(() => profile?.column_profiles ?? [], [profile]);
  const filteredColumns = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return q ? columns.filter((c) => c.name.toLowerCase().includes(q)) : columns;
  }, [columns, filter]);
  const activeColumn = useMemo(
    () => filteredColumns.find((c) => c.name === selected) ?? filteredColumns[0] ?? null,
    [filteredColumns, selected],
  );

  if (loading) {
    return (
      <div className="stack" style={{ gap: 16 }}>
        <Skeleton lines={2} />
        <div className="grid grid-main" style={{ gap: 16 }}>
          <Skeleton lines={6} />
          <Skeleton lines={8} />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <EmptyState
        icon="alert"
        title="Could not profile this dataset"
        message={error}
        action={
          <Button variant="primary" icon="refresh" onClick={() => load(true)}>
            Try again
          </Button>
        }
      />
    );
  }

  if (!profile || profile.columns === 0) {
    return (
      <EmptyState
        icon="database"
        title="Nothing to profile yet"
        message="This dataset does not contain any columns that can be profiled."
      />
    );
  }

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="row wrap between" style={{ gap: 12 }}>
        <div className="row wrap" style={{ gap: 8 }}>
          {hasCleaned && (
            <div className="seg">
              <button
                type="button"
                className={`seg-btn ${source === 'original' ? 'on' : ''}`}
                onClick={() => setSource('original')}
              >
                Original
              </button>
              <button
                type="button"
                className={`seg-btn ${source === 'cleaned' ? 'on' : ''}`}
                onClick={() => setSource('cleaned')}
              >
                Cleaned
              </button>
            </div>
          )}
          <Pill tone={profile.cached ? 'muted' : 'success'}>
            {profile.cached ? 'Cached profile' : 'Fresh profile'}
          </Pill>
          <Pill tone="info">{profile.source}</Pill>
        </div>
        <Button variant="ghost" size="sm" icon="refresh" onClick={() => load(true)}>
          Recompute
        </Button>
      </div>

      {profile.warnings.length > 0 && (
        <div className="callout warn">
          <Icon name="alert" size={18} />
          <div>
            <strong>Profiling notes</strong>
            {profile.warnings.map((warning) => (
              <p key={warning}>{warning}</p>
            ))}
          </div>
        </div>
      )}

      <div className="stat-strip">
        <div className="stat-chip">
          <Pill tone="muted">Rows</Pill>
          <span className="stat-value">{profile.rows.toLocaleString()}</span>
        </div>
        <div className="stat-chip">
          <Pill tone="muted">Columns</Pill>
          <span className="stat-value">{profile.columns.toLocaleString()}</span>
        </div>
        <div className="stat-chip">
          <Pill tone={missingTone(profile.missing_percentage)}>Missing</Pill>
          <span className="stat-value">{profile.missing_percentage}%</span>
        </div>
        <div className="stat-chip">
          <Pill tone={duplicateTone(profile.duplicate_percentage)}>Duplicates</Pill>
          <span className="stat-value">{profile.duplicate_rows.toLocaleString()}</span>
        </div>
        <div className="stat-chip">
          <Pill tone={profile.outlier_columns.length ? 'warning' : 'success'}>Outlier columns</Pill>
          <span className="stat-value">{profile.outlier_columns.length}</span>
        </div>
        <div className="stat-chip">
          <Pill tone="muted">Memory</Pill>
          <span className="stat-value">{formatBytes(profile.memory_bytes)}</span>
        </div>
      </div>

      <div className="row wrap" style={{ gap: 6 }}>
        {Object.entries(profile.type_counts).map(([type, count]) => (
          <Pill key={type} tone={TYPE_TONE[type] ?? 'muted'}>
            {type}: {count}
          </Pill>
        ))}
        {profile.sampled && (
          <Pill tone="warning">
            sampled {profile.sample_size.toLocaleString()} of {profile.total_rows.toLocaleString()}
          </Pill>
        )}
      </div>

      <div className="profile-grid">
        <div>
          <div className="searchbox" style={{ marginBottom: 10 }}>
            <Icon name="search" size={16} />
            <input
              placeholder="Filter columns…"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          <div className="stack" style={{ gap: 6, maxHeight: 430, overflowY: 'auto', paddingRight: 4 }}>
            {filteredColumns.length === 0 ? (
              <p className="subtle text-sm">No columns match this filter.</p>
            ) : (
              filteredColumns.map((column) => (
                <button
                  key={column.name}
                  type="button"
                  className={`rule ${activeColumn?.name === column.name ? 'on' : ''}`}
                  onClick={() => setSelected(column.name)}
                >
                  <span className="check">
                    {activeColumn?.name === column.name && <Icon name="check" size={12} />}
                  </span>
                  <span style={{ minWidth: 0, flex: 1 }}>
                    <span className="rule-name truncate" style={{ display: 'block' }}>
                      {column.name}
                    </span>
                    <span className="rule-desc">
                      {column.type} · {column.missing_percentage}% missing · {column.unique} unique
                    </span>
                  </span>
                </button>
              ))
            )}
          </div>
        </div>

        <div style={{ minWidth: 0 }}>
          {activeColumn ? (
            <ColumnDetails column={activeColumn} />
          ) : (
            <p className="subtle text-sm">Select a column to inspect its profile.</p>
          )}
        </div>
      </div>

      <div className="subtle text-sm">
        Computed from the real file contents · {new Date(profile.generated_at).toLocaleString()}
        {profile.file?.name ? ` · ${profile.file.name}` : ''}
      </div>
    </div>
  );
}
