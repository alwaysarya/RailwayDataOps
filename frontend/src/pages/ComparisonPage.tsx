import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  api,
  type ComparisonChange,
  type ComparisonColumn,
  type ComparisonMeta,
  type ComparisonMetric,
  type ComparisonRunSummary,
  type ComparisonRuns,
  type ComparisonUnit,
  type Dataset,
  type QualityComparison,
} from '../services/api';
import { downloadFile } from '../utils/download';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon, type IconName } from '../components/Icons';
import {
  Button,
  Card,
  CardHead,
  EmptyState,
  Pill,
  Skeleton,
  statusTone,
  type PillTone,
} from '../components/ui';
import { datasetLabel, formatDateTime, shortId, timeAgo } from '../utils/format';

function formatNumber(value: number | null | undefined): string {
  return value == null ? '—' : value.toLocaleString();
}

function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return unit === 0 ? `${Math.round(value)} ${units[unit]}` : `${value.toFixed(1)} ${units[unit]}`;
}

function formatValue(value: number | null | undefined, unit: ComparisonUnit): string {
  if (value == null) return '—';
  if (unit === 'score') return value.toFixed(1);
  if (unit === 'percent') return `${value.toFixed(1)}%`;
  return value.toLocaleString();
}

function formatDelta(value: number | null | undefined, unit: ComparisonUnit): string {
  if (value == null) return '—';
  const sign = value > 0 ? '+' : '';
  if (unit === 'score' || unit === 'percent') return `${sign}${value.toFixed(1)}`;
  return `${sign}${value.toLocaleString()}`;
}

function formatPct(value: number | null | undefined): string {
  return value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(1)}%`;
}

function changeTone(change: ComparisonChange): PillTone {
  if (change === 'improved') return 'success';
  if (change === 'worsened') return 'danger';
  if (change === 'unchanged') return 'muted';
  return 'info';
}

function columnTone(status: ComparisonColumn['status']): PillTone {
  if (status === 'improved') return 'success';
  if (status === 'worsened') return 'danger';
  return 'muted';
}

function verdictTone(verdict: QualityComparison['summary']['verdict']): PillTone {
  if (verdict === 'improved') return 'success';
  if (verdict === 'worsened') return 'danger';
  if (verdict === 'unchanged') return 'warning';
  return 'muted';
}

function runLabel(run: ComparisonRunSummary): string {
  const when = formatDateTime(run.completed_at ?? run.created_at);
  if (run.quality_after != null && run.quality_before != null) {
    return `${when} · ${run.quality_before.toFixed(1)} → ${run.quality_after.toFixed(1)}`;
  }
  return `${when} · ${run.status}`;
}

export function ComparisonPage() {
  const { navigate, toast } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [meta, setMeta] = useState<ComparisonMeta | null>(null);
  const [datasetId, setDatasetId] = useState('');
  const [runsMeta, setRunsMeta] = useState<ComparisonRuns | null>(null);
  const [jobId, setJobId] = useState('');
  const [comparison, setComparison] = useState<QualityComparison | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingRuns, setLoadingRuns] = useState(false);
  const [loadingComparison, setLoadingComparison] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [runsError, setRunsError] = useState<string | null>(null);
  const [comparisonError, setComparisonError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [datasetList, comparisonMeta] = await Promise.all([
        api.listDatasets(),
        api.getComparisonMeta(),
      ]);
      setDatasets(datasetList);
      setMeta(comparisonMeta);
      setDatasetId((previous) => previous || datasetList[0]?.id || '');
    } catch (err) {
      setLoadError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const loadRuns = useCallback(async (id: string, preferredJobId?: string) => {
    if (!id) {
      setRunsMeta(null);
      setJobId('');
      return;
    }
    setLoadingRuns(true);
    setRunsError(null);
    try {
      const payload = await api.getComparisonRuns(id);
      setRunsMeta(payload);
      const available = payload.runs.filter((run) => run.available);
      const next =
        (preferredJobId && available.some((run) => run.job_id === preferredJobId)
          ? preferredJobId
          : null) ?? available[0]?.job_id ?? '';
      setJobId(next);
      if (!next) setComparison(null);
    } catch (err) {
      setRunsMeta(null);
      setJobId('');
      setComparison(null);
      setRunsError((err as Error).message);
    } finally {
      setLoadingRuns(false);
    }
  }, []);

  useEffect(() => {
    setComparison(null);
    setComparisonError(null);
    setJobId('');
    if (datasetId) loadRuns(datasetId);
  }, [datasetId, loadRuns]);

  const fetchComparison = useCallback(async (id: string, runId: string) => {
    if (!id || !runId) {
      setComparison(null);
      return;
    }
    setLoadingComparison(true);
    setComparisonError(null);
    try {
      setComparison(await api.getDatasetComparison(id, runId));
    } catch (err) {
      setComparison(null);
      setComparisonError((err as Error).message);
    } finally {
      setLoadingComparison(false);
    }
  }, []);

  useEffect(() => {
    if (jobId) fetchComparison(datasetId, jobId);
    else setComparison(null);
  }, [datasetId, jobId, fetchComparison]);

  const selectedDataset = useMemo(
    () => datasets.find((dataset) => dataset.id === datasetId) ?? null,
    [datasets, datasetId],
  );
  const availableRuns = useMemo(
    () => (runsMeta?.runs ?? []).filter((run) => run.available),
    [runsMeta],
  );

  const refresh = async () => {
    await load();
    await loadRuns(datasetId, jobId);
    if (jobId) await fetchComparison(datasetId, jobId);
    toast('Comparison refreshed from the persisted quality snapshots', 'success');
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="git-compare" size={14} /> Workspace
          </span>
          <h1>Before vs After</h1>
          <p className="sub">
            Compare the quality snapshot captured at upload with what a real cleaning run
            actually produced. Improvements and regressions are shown exactly as the engine measured them.
          </p>
        </div>
        <div className="row wrap">
          <Button
            variant="ghost"
            icon="wand"
            onClick={() => navigate('cleaning')}
          >
            Cleaning workspace
          </Button>
          <Button
            variant="ghost"
            icon="refresh"
            onClick={refresh}
            disabled={loading || loadingRuns || loadingComparison}
          >
            Refresh
          </Button>
        </div>
      </div>

      {loadError && (
        <div className="callout warn" style={{ marginBottom: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not load the comparison workspace</strong>
            <p>{loadError}</p>
          </div>
        </div>
      )}

      <Reveal>
        <Card>
          <CardHead
            icon="target"
            title="Choose a dataset and cleaning run"
            sub={
              meta?.description ??
              'Metrics come from the same quality engine that analysed the uploaded and cleaned files.'
            }
            action={
              selectedDataset && (
                <Pill tone={statusTone(selectedDataset.status)}>{selectedDataset.status}</Pill>
              )
            }
          />
          {loading ? (
            <Skeleton lines={3} />
          ) : datasets.length === 0 ? (
            <EmptyState
              icon="database"
              title="No datasets to compare"
              message="Upload a CSV dataset and run a cleaning job, then its before/after quality view appears here."
              action={
                <Button variant="primary" icon="upload" onClick={() => navigate('upload')}>
                  Upload a dataset
                </Button>
              }
            />
          ) : (
            <div className="stack" style={{ gap: 14 }}>
              <div className="row wrap" style={{ gap: 12 }}>
                <select
                  className="select"
                  value={datasetId}
                  onChange={(event) => setDatasetId(event.target.value)}
                  style={{ minWidth: 300 }}
                  disabled={loadingRuns || loadingComparison}
                  aria-label="Select dataset to compare"
                >
                  {datasets.map((dataset) => (
                    <option key={dataset.id} value={dataset.id}>
                      {datasetLabel(dataset)}
                    </option>
                  ))}
                </select>
                <select
                  className="select"
                  value={jobId}
                  onChange={(event) => setJobId(event.target.value)}
                  style={{ minWidth: 320 }}
                  disabled={loadingRuns || loadingComparison || availableRuns.length === 0}
                  aria-label="Select cleaning run to compare"
                >
                  {availableRuns.length === 0 ? (
                    <option value="">No comparable runs</option>
                  ) : (
                    availableRuns.map((run) => (
                      <option key={run.job_id} value={run.job_id}>
                        {runLabel(run)}
                      </option>
                    ))
                  )}
                </select>
                {runsMeta && (
                  <div className="row wrap" style={{ gap: 6 }}>
                    <Pill tone={runsMeta.available > 0 ? 'success' : 'warning'}>
                      {runsMeta.available} comparable run{runsMeta.available === 1 ? '' : 's'}
                    </Pill>
                    <Pill tone="muted">{runsMeta.count} total job{runsMeta.count === 1 ? '' : 's'}</Pill>
                  </div>
                )}
              </div>
              {selectedDataset && (
                <div className="row wrap" style={{ gap: 6 }}>
                  <Pill tone="muted">{formatNumber(selectedDataset.row_count)} unique rows</Pill>
                  <Pill tone="muted">{formatNumber(selectedDataset.column_count)} columns</Pill>
                  {selectedDataset.duplicate_count > 0 && (
                    <Pill tone="warning">{formatNumber(selectedDataset.duplicate_count)} duplicates at upload</Pill>
                  )}
                  {selectedDataset.quality_score != null && (
                    <Pill tone={selectedDataset.quality_score >= 85 ? 'success' : 'warning'}>
                      upload score {selectedDataset.quality_score.toFixed(1)}
                    </Pill>
                  )}
                </div>
              )}
            </div>
          )}
        </Card>
      </Reveal>

      {runsError && (
        <div className="callout warn" style={{ marginTop: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not list cleaning runs</strong>
            <p>{runsError}</p>
            <Button
              variant="primary"
              size="sm"
              icon="refresh"
              onClick={() => loadRuns(datasetId, jobId)}
              style={{ marginTop: 8 }}
            >
              Try again
            </Button>
          </div>
        </div>
      )}

      {comparisonError && (
        <div className="callout warn" style={{ marginTop: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not build this comparison</strong>
            <p>{comparisonError}</p>
            <Button
              variant="primary"
              size="sm"
              icon="refresh"
              onClick={() => fetchComparison(datasetId, jobId)}
              style={{ marginTop: 8 }}
            >
              Try again
            </Button>
          </div>
        </div>
      )}

      {!loading && !runsError && !loadingRuns && runsMeta && availableRuns.length === 0 && (
        <Reveal delay={40}>
          <Card style={{ marginTop: 18 }}>
            <EmptyState
              icon="wand"
              title="No completed cleaning run yet"
              message="Run a cleaning job for this dataset. Once it completes, the before/after comparison is generated from the persisted quality snapshots."
              action={
                <Button variant="primary" icon="wand" onClick={() => navigate('cleaning')}>
                  Run a cleaning job
                </Button>
              }
            />
          </Card>
        </Reveal>
      )}

      {loadingComparison && !comparison ? (
        <Card style={{ marginTop: 18 }}>
          <Skeleton lines={8} />
        </Card>
      ) : comparison ? (
        <ComparisonView comparison={comparison} />
      ) : null}

      {runsMeta && runsMeta.runs.length > 0 && (
        <Reveal delay={120}>
          <Card style={{ marginTop: 18 }}>
            <CardHead
              icon="clock"
              title="Cleaning runs"
              sub="Pick any completed run; failed runs cannot be compared and are marked honestly"
            />
            <div className="table-wrap" style={{ border: 'none' }}>
              <table className="tbl">
                <caption className="sr-only">Cleaning runs available for comparison</caption>
                <thead>
                  <tr>
                    <th scope="col">Run</th>
                    <th scope="col">Status</th>
                    <th scope="col">Mode</th>
                    <th scope="col">Score before → after</th>
                    <th scope="col">Δ</th>
                    <th scope="col">Rows</th>
                    <th scope="col" style={{ textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {runsMeta.runs.map((run) => {
                    const active = run.job_id === jobId;
                    return (
                      <tr key={run.job_id}>
                        <td>
                          <div className="td-strong text-sm">
                            {formatDateTime(run.completed_at ?? run.created_at)}
                          </div>
                          <div className="subtle text-sm mono">{shortId(run.job_id, 10)}</div>
                        </td>
                        <td>
                          <Pill tone={statusTone(run.status)}>{run.status}</Pill>
                        </td>
                        <td>
                          <Pill tone={run.mode === run.execution_mode ? 'muted' : 'warning'}>
                            {run.execution_mode}
                          </Pill>
                        </td>
                        <td className="td-muted text-sm">
                          {run.quality_before == null || run.quality_after == null
                            ? '—'
                            : `${run.quality_before.toFixed(1)} → ${run.quality_after.toFixed(1)}`}
                        </td>
                        <td>
                          {run.quality_delta == null ? (
                            <span className="subtle text-sm">—</span>
                          ) : (
                            <Pill tone={run.quality_delta >= 0 ? 'success' : 'danger'}>
                              {run.quality_delta > 0 ? '+' : ''}
                              {run.quality_delta.toFixed(1)}
                            </Pill>
                          )}
                        </td>
                        <td className="td-muted text-sm">
                          {run.rows_before == null || run.rows_after == null
                            ? '—'
                            : `${formatNumber(run.rows_before)} → ${formatNumber(run.rows_after)}`}
                        </td>
                        <td>
                          <div className="row-actions" style={{ justifyContent: 'flex-end' }}>
                            {run.available ? (
                              <Button
                                variant={active ? 'primary' : 'ghost'}
                                size="sm"
                                icon="eye"
                                onClick={() => setJobId(run.job_id)}
                                disabled={active}
                              >
                                {active ? 'Viewing' : 'View'}
                              </Button>
                            ) : (
                              <span className="subtle text-sm" title={run.reason ?? undefined}>
                                unavailable
                              </span>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {runsMeta.runs.some((run) => !run.available) && (
              <div className="subtle text-sm" style={{ marginTop: 10 }}>
                {runsMeta.runs
                  .filter((run) => !run.available && run.reason)
                  .slice(0, 2)
                  .map((run) => `${shortId(run.job_id, 8)}: ${run.reason}`)
                  .join(' · ')}
              </div>
            )}
          </Card>
        </Reveal>
      )}
    </div>
  );
}

function ComparisonView({ comparison }: { comparison: QualityComparison }) {
  const summary = comparison.summary;
  const delta = summary.quality_delta;
  const calloutClass =
    summary.verdict === 'improved' ? 'ok' : summary.verdict === 'worsened' ? 'warn' : '';
  const calloutIcon: IconName =
    summary.verdict === 'improved'
      ? 'check-circle'
      : summary.verdict === 'worsened'
        ? 'alert'
        : 'info';

  return (
    <>
      <Reveal delay={40}>
        <div className={`callout ${calloutClass}`} style={{ marginTop: 18 }}>
          <Icon name={calloutIcon} size={18} />
          <div>
            <strong>{summary.headline}</strong>
            <p>
              {summary.resolved_total.toLocaleString()} issue{summary.resolved_total === 1 ? '' : 's'} resolved
              {summary.introduced_total > 0
                ? ` · ${summary.introduced_total.toLocaleString()} introduced`
                : ' · no new issues detected'}
              {' · '}
              {summary.changed_columns} of {comparison.columns.length} columns changed.
            </p>
          </div>
          <Pill tone={verdictTone(summary.verdict)}>{summary.verdict}</Pill>
        </div>
      </Reveal>

      <Reveal delay={60}>
        <div className="grid grid-kpi" style={{ marginTop: 18 }}>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Before cleaning</span>
              <span className="kpi-ico" style={{ color: 'var(--muted)' }}>
                <Icon name="database" size={19} />
              </span>
            </div>
            <div className="kpi-value">
              {summary.quality_before == null ? '—' : summary.quality_before.toFixed(1)}
            </div>
            <span className="kpi-delta flat">
              completeness {formatValue(comparison.sources.before.completeness, 'percent')}
            </span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">After cleaning</span>
              <span className="kpi-ico" style={{ color: 'var(--accent)' }}>
                <Icon name="check-circle" size={19} />
              </span>
            </div>
            <div className="kpi-value">
              {summary.quality_after == null ? '—' : summary.quality_after.toFixed(1)}
            </div>
            <span className="kpi-delta flat">
              completeness {formatValue(comparison.sources.after.completeness, 'percent')}
            </span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Quality change</span>
              <span className="kpi-ico" style={{ color: 'var(--success)' }}>
                <Icon name={delta != null && delta < 0 ? 'trend-down' : 'trend-up'} size={19} />
              </span>
            </div>
            <div className="kpi-value" style={{ color: delta == null ? undefined : delta >= 0 ? 'var(--success)' : 'var(--danger)' }}>
              {delta == null ? '—' : `${delta > 0 ? '+' : ''}${delta.toFixed(1)}`}
            </div>
            <span className="kpi-delta flat">
              {summary.improved_count} improved · {summary.worsened_count} worsened
            </span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Rows removed</span>
              <span className="kpi-ico" style={{ color: 'var(--warning)' }}>
                <Icon name="layers" size={19} />
              </span>
            </div>
            <div className="kpi-value">{summary.rows_removed.toLocaleString()}</div>
            <span className="kpi-delta flat">
              {formatNumber(comparison.run.rows_before)} → {formatNumber(comparison.run.rows_after)} rows
            </span>
          </div>
        </div>
      </Reveal>

      <Reveal delay={80}>
        <Card style={{ marginTop: 18 }}>
          <CardHead
            icon="chart"
            title="Quality dimensions"
            sub="Before vs after values from the persisted snapshots; negative deltas are not assumed to be good"
          />
          <div className="table-wrap" style={{ border: 'none' }}>
            <table className="tbl">
              <caption className="sr-only">Quality dimensions before and after cleaning</caption>
              <thead>
                <tr>
                  <th scope="col">Dimension</th>
                  <th scope="col">Before</th>
                  <th scope="col">After</th>
                  <th scope="col">Delta</th>
                  <th scope="col">Change</th>
                  <th scope="col" style={{ textAlign: 'right' }}>Verdict</th>
                </tr>
              </thead>
              <tbody>
                {comparison.metrics.map((metric) => (
                  <MetricRow key={metric.key} metric={metric} />
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </Reveal>

      <div className="grid grid-main" style={{ marginTop: 18 }}>
        <Reveal delay={100}>
          <Card>
            <CardHead
              icon="database"
              title="Column-level missing values"
              sub="Most-changed columns first · percentages use each file's analysed row count"
            />
            <div className="table-wrap" style={{ border: 'none' }}>
              <table className="tbl">
                <caption className="sr-only">Column-level missing value changes</caption>
                <thead>
                  <tr>
                    <th scope="col">Column</th>
                    <th scope="col">Before</th>
                    <th scope="col">After</th>
                    <th scope="col">Fixed</th>
                    <th scope="col">Added</th>
                    <th scope="col">Missing %</th>
                    <th scope="col">Unique</th>
                    <th scope="col" style={{ textAlign: 'right' }}>State</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.columns.map((column) => (
                    <tr key={column.name}>
                      <td className="td-strong text-sm">{column.name}</td>
                      <td className="td-muted text-sm">{formatNumber(column.before_missing)}</td>
                      <td className="td-muted text-sm">{formatNumber(column.after_missing)}</td>
                      <td className="td-muted text-sm">
                        {column.missing_fixed > 0 ? (
                          <span style={{ color: 'var(--success)' }}>+{column.missing_fixed}</span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="td-muted text-sm">
                        {column.missing_introduced > 0 ? (
                          <span style={{ color: 'var(--danger)' }}>+{column.missing_introduced}</span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="td-muted text-sm">
                        {column.before_missing_pct.toFixed(1)}% → {column.after_missing_pct.toFixed(1)}%
                      </td>
                      <td className="td-muted text-sm">
                        {formatNumber(column.unique_before)} → {formatNumber(column.unique_after)}
                      </td>
                      <td>
                        <div className="row-actions" style={{ justifyContent: 'flex-end' }}>
                          <Pill tone={columnTone(column.status)}>{column.status}</Pill>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </Reveal>

        <Reveal delay={120}>
          <div className="stack" style={{ gap: 18 }}>
            <Card>
              <CardHead
                icon="wand"
                title="Run details"
                sub={`Job ${shortId(comparison.run.job_id, 10)} · ${comparison.run.execution_mode}`}
                action={<Pill tone={statusTone(comparison.run.status)}>{comparison.run.status}</Pill>}
              />
              <div className="stack" style={{ gap: 12 }}>
                <div className="row wrap" style={{ gap: 6 }}>
                  <Pill tone="muted">requested {comparison.run.mode}</Pill>
                  <Pill tone={comparison.run.mode === comparison.run.execution_mode ? 'muted' : 'warning'}>
                    executed {comparison.run.execution_mode}
                  </Pill>
                  {comparison.run.duration_seconds != null && (
                    <Pill tone="muted">{comparison.run.duration_seconds}s</Pill>
                  )}
                  {comparison.run.hadoop_app_id && (
                    <Pill tone="info">Hadoop {shortId(comparison.run.hadoop_app_id, 10)}</Pill>
                  )}
                </div>

                <div className="subtle text-sm">
                  Completed {formatDateTime(comparison.run.completed_at)} ·{' '}
                  {timeAgo(comparison.run.completed_at)}
                </div>

                <div className="table-wrap" style={{ border: 'none' }}>
                  <table className="tbl">
                    <caption className="sr-only">Cleaning run totals</caption>
                    <tbody>
                      <RunStat label="Duplicates removed" value={comparison.run.duplicates_removed} />
                      <RunStat label="Missing values handled" value={comparison.run.missing_values_handled} />
                      <RunStat label="Quarantined records" value={comparison.run.quarantined_records} />
                      <RunStat label="Rows removed" value={comparison.run.rows_removed} />
                    </tbody>
                  </table>
                </div>

                <div>
                  <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
                    Operations applied
                  </div>
                  {comparison.operations.length === 0 ? (
                    <span className="subtle text-sm">No operations recorded for this run.</span>
                  ) : (
                    <div className="row wrap" style={{ gap: 6 }}>
                      {comparison.operations.map((operation) => (
                        <Pill key={operation} tone="warning">
                          {operation}
                        </Pill>
                      ))}
                    </div>
                  )}
                </div>

                {comparison.run.output_exists ? (
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => downloadFile(api.jobOutputUrl(comparison.run.job_id), 'cleaned.csv')}
                    style={{ alignSelf: 'flex-start' }}
                  >
                    <Icon name="download" size={14} /> Download cleaned output
                  </button>
                ) : (
                  <div className="callout warn">
                    <Icon name="alert" size={17} />
                    <div>
                      <strong>Cleaned file is missing</strong>
                      <p>The persisted snapshot is still shown; the file itself is no longer on disk.</p>
                    </div>
                  </div>
                )}
              </div>
            </Card>

            <Card>
              <CardHead
                icon="server"
                title="Files compared"
                sub="Only names and sizes are shown; server paths stay on the backend"
              />
              <div className="stack" style={{ gap: 8 }}>
                <FileRow
                  icon="database"
                  label="Before"
                  name={comparison.sources.before.name}
                  rows={comparison.sources.before.rows}
                  columns={comparison.sources.before.columns}
                  size={comparison.sources.before.size_bytes}
                  exists={comparison.sources.before.exists}
                />
                <FileRow
                  icon="file"
                  label="After"
                  name={comparison.sources.after.name}
                  rows={comparison.sources.after.rows}
                  columns={comparison.sources.after.columns}
                  size={comparison.sources.after.size_bytes}
                  exists={comparison.sources.after.exists}
                />
              </div>
            </Card>
          </div>
        </Reveal>
      </div>

      <Reveal delay={140}>
        <Card style={{ marginTop: 18 }}>
          <CardHead
            icon="shield"
            title="Issues resolved"
            sub="Counts from the real quality snapshots; introduced means the cleaned file has more of that issue"
          />
          <div className="table-wrap" style={{ border: 'none' }}>
            <table className="tbl">
              <caption className="sr-only">Issues resolved and introduced by cleaning</caption>
              <thead>
                <tr>
                  <th scope="col">Issue</th>
                  <th scope="col">Before</th>
                  <th scope="col">After</th>
                  <th scope="col">Resolved</th>
                  <th scope="col">Introduced</th>
                  <th scope="col">Net change</th>
                  <th scope="col" style={{ textAlign: 'right' }}>State</th>
                </tr>
              </thead>
              <tbody>
                {comparison.issues.map((issue) => (
                  <tr key={issue.key}>
                    <td className="td-strong text-sm">{issue.label}</td>
                    <td className="td-muted text-sm">{formatNumber(issue.before)}</td>
                    <td className="td-muted text-sm">{formatNumber(issue.after)}</td>
                    <td className="td-muted text-sm">
                      {issue.resolved > 0 ? (
                        <span style={{ color: 'var(--success)' }}>+{formatNumber(issue.resolved)}</span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="td-muted text-sm">
                      {issue.introduced > 0 ? (
                        <span style={{ color: 'var(--danger)' }}>+{formatNumber(issue.introduced)}</span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="td-muted text-sm">
                      {issue.net_change > 0 ? '+' : ''}
                      {formatNumber(issue.net_change)}
                    </td>
                    <td>
                      <div className="row-actions" style={{ justifyContent: 'flex-end' }}>
                        <Pill
                          tone={
                            issue.resolved > 0 && issue.introduced === 0
                              ? 'success'
                              : issue.introduced > 0
                                ? 'danger'
                                : 'muted'
                          }
                        >
                          {issue.resolved > 0 && issue.introduced === 0
                            ? 'resolved'
                            : issue.introduced > 0
                              ? 'regressed'
                              : 'unchanged'}
                        </Pill>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </Reveal>
    </>
  );
}

function MetricRow({ metric }: { metric: ComparisonMetric }) {
  return (
    <tr>
      <td>
        <div className="td-strong text-sm">{metric.label}</div>
        <div className="subtle text-sm">{metric.description}</div>
      </td>
      <td className="td-muted text-sm">{formatValue(metric.before, metric.unit)}</td>
      <td className="td-muted text-sm">{formatValue(metric.after, metric.unit)}</td>
      <td className="td-muted text-sm">{formatDelta(metric.delta, metric.unit)}</td>
      <td className="td-muted text-sm">{formatPct(metric.improvement_pct)}</td>
      <td>
        <div className="row-actions" style={{ justifyContent: 'flex-end' }}>
          <Pill tone={changeTone(metric.change)}>{metric.change}</Pill>
        </div>
      </td>
    </tr>
  );
}

function RunStat({ label, value }: { label: string; value: number }) {
  return (
    <tr>
      <td className="td-muted text-sm" style={{ width: '58%' }}>
        {label}
      </td>
      <td className="text-sm">{formatNumber(value)}</td>
    </tr>
  );
}

function FileRow({
  icon,
  label,
  name,
  rows,
  columns,
  size,
  exists,
}: {
  icon: IconName;
  label: string;
  name: string | null;
  rows: number;
  columns: number;
  size: number;
  exists: boolean;
}) {
  return (
    <div className="palette-item" style={{ cursor: 'default' }}>
      <span className="palette-item-icon">
        <Icon name={icon} size={15} />
      </span>
      <span className="palette-item-text">
        <span className="palette-item-label">{name ?? 'No file recorded'}</span>
        <span className="palette-item-desc">
          {label} · {formatNumber(rows)} rows · {formatNumber(columns)} columns · {formatBytes(size)}
        </span>
      </span>
      <Pill tone={exists ? 'success' : 'danger'}>{exists ? 'present' : 'missing'}</Pill>
    </div>
  );
}
