import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import {
  api,
  type AnalyticsOverview,
  type Dataset,
  type DatasetAnalytics,
  type Job,
  type SystemStatus,
} from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon } from '../components/Icons';
const RailNetwork = lazy(() =>
  import('../components/three/RailNetwork').then((m) => ({ default: m.RailNetwork })),
);import {
  BarChart,
  Button,
  Card,
  CardHead,
  Donut,
  EmptyState,
  Pill,
  ProgressBar,
  ProgressRing,
  SectionHead,
  Skeleton,
  StatCard,
  statusTone,
} from '../components/ui';
import { CHART_PALETTE, JOB_COLORS } from '../styles/charts';
import { shortId } from '../utils/format';

function colorAt(bg: string | string[] | undefined, i: number): string {
  if (Array.isArray(bg)) return bg[i] ?? CHART_PALETTE[i % CHART_PALETTE.length];
  return bg ?? CHART_PALETTE[i % CHART_PALETTE.length];
}

function progressLabel(job: Job): string {
  if (job.progress != null) return `${job.progress}%`;
  if (job.status === 'completed') return '100%';
  return '—';
}

export function DashboardPage() {
  const { navigate, user } = useApp();
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [system, setSystem] = useState<SystemStatus | null>(null);
  const [analytics, setAnalytics] = useState<DatasetAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [online, setOnline] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ovr, dsr, jbr, sysr] = await Promise.allSettled([
        api.getAnalyticsOverview(),
        api.listDatasets(),
        api.listJobs(),
        api.getSystemStatus(),
      ]);
      if (ovr.status === 'fulfilled') setOverview(ovr.value);
      if (dsr.status === 'fulfilled') setDatasets(dsr.value);
      if (jbr.status === 'fulfilled') setJobs(jbr.value);
      if (sysr.status === 'fulfilled') setSystem(sysr.value);

      const core = [ovr, dsr, jbr];
      const failure = core.find((r): r is PromiseRejectedResult => r.status === 'rejected');
      if (failure) {
        setOnline(false);
        setError((failure.reason as Error)?.message || 'Unable to load live data');
      } else {
        setOnline(true);
      }

      if (ovr.status === 'fulfilled' && ovr.value.latest_dataset?.id) {
        try {
          setAnalytics(await api.getCharts(ovr.value.latest_dataset.id));
        } catch {
          setAnalytics(null);
        }
      } else {
        setAnalytics(null);
      }
    } catch (err) {
      setOnline(false);
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const done = jobs.filter((j) => j.status === 'completed').length;
  const running = jobs.filter((j) => j.status === 'running' || j.status === 'queued').length;
  const recentJobs = (overview?.recent_jobs?.length ? overview.recent_jobs : jobs).slice(0, 3);
  const writable = system
    ? Object.values(system.directories).filter((d) => d.writable).length
    : 0;
  const totalDirs = system ? Object.keys(system.directories).length : 0;

  const delay = analytics?.charts?.delay_by_train;
  const statusChart = analytics?.charts?.train_status_distribution;
  const delayLabels = delay?.labels.slice(0, 7) ?? [];
  const delayData = delay?.data.slice(0, 7) ?? [];
  const statusSegments = (statusChart?.labels ?? []).map((label, i) => ({
    label,
    value: statusChart?.data[i] ?? 0,
    color: colorAt(statusChart?.backgroundColor, i),
  }));

  const jobSegments = [
    { label: 'Completed', value: jobs.filter((j) => j.status === 'completed').length, color: JOB_COLORS.completed },
    { label: 'Running', value: jobs.filter((j) => j.status === 'running').length, color: JOB_COLORS.running },
    { label: 'Queued', value: jobs.filter((j) => j.status === 'queued').length, color: JOB_COLORS.queued },
    { label: 'Failed', value: jobs.filter((j) => j.status === 'failed').length, color: JOB_COLORS.failed },
    { label: 'Cancelled', value: jobs.filter((j) => j.status === 'cancelled').length, color: JOB_COLORS.cancelled },
  ].filter((s) => s.value > 0);

  const qualityDatasets = datasets.filter((d) => d.quality_score != null).slice(0, 8);
  const qualityLabels = qualityDatasets.map((d) => `${d.name || 'Untitled'} · ${shortId(d.id, 4)}`);
  const qualityScores = qualityDatasets.map((d) => Number(d.quality_score ?? 0));

  const latest = overview?.latest_dataset;
  const qualityBreakdown = latest
    ? [latest.missing_values ?? 0, latest.duplicate_count ?? 0, latest.invalid_dates ?? 0, latest.invalid_numeric ?? 0]
    : [];
  const qualityBreakdownLabels = ['Missing', 'Duplicates', 'Invalid dates', 'Invalid numeric'];

  const handleQuickAction = (label: string) => {
    if (label === 'Upload') navigate('upload');
    if (label === 'Clean') navigate('cleaning');
    if (label === 'Report') navigate('reports');
    if (label === 'Analytics') navigate('analytics');
  };

  const today = new Date();
  const dateString = today.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
  const firstName = user?.name?.split(' ')[0];
  const quality = Number(overview?.overall_quality_score ?? 0);

  return (
    <div className="page">
      {/* ---------------------------- Hero ---------------------------- */}
      <section className="hero" aria-labelledby="dashboard-hero-title">
        <div className="hero-main">
          <span className="hero-eyebrow">
            <Icon name="activity" size={13} /> Command Center · {dateString}
          </span>
          <h1 className="hero-title" id="dashboard-hero-title">
            {firstName ? `Good to see you, ${firstName}.` : 'Your railway data, guarded.'}
          </h1>
          <p className="hero-sub">
            Live quality intelligence across every dataset, job and cluster — measured, cleaned and
            reported from one calm workspace.
          </p>
          <div className="hero-actions">
            <Button variant="primary" icon="upload" onClick={() => navigate('upload')}>
              Upload data
            </Button>
            <Button variant="ghost" icon="wand" onClick={() => navigate('cleaning')}>
              Clean a dataset
            </Button>
            <Button variant="ghost" icon="chart" onClick={() => navigate('analytics')}>
              Open analytics
            </Button>
          </div>
          <div className="hero-foot">
            <div className="hero-stat">
              <span className="hv">{overview?.overall_quality_score == null ? '—' : `${quality.toFixed(1)}%`}</span>
              <span className="hl">Quality index</span>
            </div>
            <div className="hero-divider" />
            <div className="hero-stat">
              <span className="hv">{overview ? overview.total_records.toLocaleString() : '—'}</span>
              <span className="hl">Records tracked</span>
            </div>
            <div className="hero-divider" />
            <div className="hero-stat">
              <span className="hv">{loading ? '—' : running}</span>
              <span className="hl">Active jobs</span>
            </div>
            <div className="hero-divider" />
            <div className="hero-stat">
              <span className="hv">{overview?.total_datasets ?? (loading ? '—' : datasets.length)}</span>
              <span className="hl">Datasets</span>
            </div>
          </div>
        </div>

        <div className="hero-visual" aria-hidden="false">
          <img
            className="hero-visual-bg"
            src="./assets/rail-network-map.svg"
            alt=""
            aria-hidden="true"
            width={1200}
            height={700}
            decoding="async"
          />
          <Suspense fallback={null}>
            <RailNetwork />
          </Suspense>
          <span className="hero-visual-badge">
            <span className={`live-dot ${online && !loading ? 'is-live' : 'is-idle'}`} />
            {loading ? 'Connecting…' : online ? 'Live data' : 'Offline data'}
          </span>
          <div className="hero-visual-meta">
            <div>
              <div className="hm-label">Latest dataset</div>
              <div className="hm-value">{latest?.name ?? 'No dataset yet'}</div>
            </div>
            <div style={{ textAlign: 'right' }}>
              <div className="hm-label">Processed</div>
              <div className="hm-value">{(overview?.processed_records ?? 0).toLocaleString()}</div>
            </div>
          </div>
        </div>
      </section>

      {error && (
        <Card style={{ marginTop: 18 }}>
          <div className="row" style={{ gap: 12 }}>
            <Icon name="alert" size={20} style={{ color: 'var(--danger)' }} />
            <div className="grow">
              <div className="td-strong">Unable to load live data</div>
              <div className="td-muted">{error}</div>
            </div>
            <Button size="sm" variant="ghost" icon="refresh" onClick={load}>
              Retry
            </Button>
          </div>
        </Card>
      )}

      {/* ---------------------------- KPIs ---------------------------- */}
      <div className="section-head">
        <div>
          <div className="eyebrow-mini">At a glance</div>
          <h2>Workspace health</h2>
        </div>
        <div className="row wrap" style={{ gap: 8 }}>
          <Pill tone={online ? 'success' : 'danger'}>{online ? 'Backend connected' : 'Backend offline'}</Pill>
          <Button size="sm" variant="ghost" icon="refresh" onClick={load} disabled={loading}>
            Refresh
          </Button>
        </div>
      </div>

      <Reveal>
        <div className="grid grid-kpi">
          {loading ? (
            <Card><Skeleton lines={2} /></Card>
          ) : (
            <StatCard label="Total Datasets" value={overview?.total_datasets ?? datasets.length} icon="database" />
          )}
          {loading ? (
            <Card><Skeleton lines={2} /></Card>
          ) : (
            <StatCard
              label="Quality Score"
              value={overview?.overall_quality_score == null ? '—' : quality}
              suffix={overview?.overall_quality_score == null ? '' : '%'}
              icon="shield"
            />
          )}
          {loading ? (
            <Card><Skeleton lines={2} /></Card>
          ) : (
            <StatCard label="Total Records" value={Number(overview?.total_records ?? 0)} icon="activity" />
          )}
          {loading ? (
            <Card><Skeleton lines={2} /></Card>
          ) : (
            <StatCard label="Passengers" value={Number(overview?.total_passengers ?? 0)} icon="layers" />
          )}
        </div>
      </Reveal>

      {/* ------------------------- Charts row ------------------------- */}
      <SectionHead
        eyebrow="Signals"
        title="Live analytics"
        sub={latest ? `Computed from ${latest.name}` : 'Upload a dataset to unlock analytics'}
      />
      <div className="grid grid-main">
        <Reveal delay={60}>
          <Card>
            <CardHead
              icon="chart"
              title="Delay by Train"
              sub={latest ? `Live chart from ${latest.name}` : 'No dataset available yet'}
            />
            {delayData.length > 0 ? (
              <BarChart data={delayData} labels={delayLabels} height={250} />
            ) : (
              <EmptyState
                icon="chart"
                title="No chart data"
                message="Upload a dataset with delay columns to see analytics."
                action={
                  <Button variant="ghost" icon="upload" onClick={() => navigate('upload')}>
                    Upload dataset
                  </Button>
                }
              />
            )}
          </Card>
        </Reveal>

        <Reveal delay={110}>
          <Card>
            <CardHead icon="target" title="Train Status" sub="Distribution across the latest dataset" />
            {statusSegments.length > 0 ? (
              <Donut
                segments={statusSegments}
                centerLabel={String(statusSegments.reduce((s, x) => s + x.value, 0))}
                centerSub="Records"
                size={168}
              />
            ) : (
              <EmptyState icon="target" title="No status data" message="No train status values were detected." />
            )}
          </Card>
        </Reveal>
      </div>

      <div className="grid grid-main" style={{ marginTop: 20 }}>
        <Reveal delay={80}>
          <Card>
            <CardHead
              icon="shield"
              title="Quality by Dataset"
              sub={qualityDatasets.length ? 'Mean quality score per dataset' : 'No scored datasets yet'}
            />
            {qualityScores.length > 0 ? (
              <BarChart data={qualityScores} labels={qualityLabels} height={230} />
            ) : (
              <EmptyState icon="shield" title="No quality scores" message="Upload and process a dataset to compare quality." />
            )}
          </Card>
        </Reveal>

        <Reveal delay={130}>
          <Card>
            <CardHead icon="layers" title="Job Execution Distribution" sub="All recorded processing jobs" />
            {jobSegments.length > 0 ? (
              <Donut segments={jobSegments} centerLabel={String(jobs.length)} centerSub="Jobs" size={168} />
            ) : (
              <EmptyState
                icon="layers"
                title="No jobs yet"
                message="Start a cleaning job to see execution distribution."
                action={
                  <Button variant="ghost" icon="wand" onClick={() => navigate('cleaning')}>
                    Open cleaning
                  </Button>
                }
              />
            )}
          </Card>
        </Reveal>
      </div>

      {/* ---------------------- Datasets + system ---------------------- */}
      <SectionHead
        eyebrow="Operations"
        title="Datasets & system"
        sub="Recent uploads, cluster state and the quality breakdown"
      />
      <div className="grid grid-main">
        <Reveal delay={60}>
          <Card pad={false}>
            <div style={{ padding: '22px 22px 0' }}>
              <CardHead
                icon="database"
                title="Recent Datasets"
                sub="Latest uploads and their quality status"
                action={
                  <Button size="sm" variant="ghost" icon="arrow-right" onClick={() => navigate('datasets')}>
                    View all
                  </Button>
                }
              />
            </div>
            {loading ? (
              <div style={{ padding: 22 }}>
                <Skeleton lines={4} />
              </div>
            ) : datasets.length === 0 ? (
              <EmptyState icon="database" title="No datasets yet" message="Upload a CSV to get started." />
            ) : (
              <div className="table-wrap" style={{ border: 'none', borderRadius: 0 }}>
                <table className="tbl">
                  <caption className="sr-only">Recent datasets with row count, quality score and status</caption>
                  <thead>
                    <tr>
                      <th scope="col">Dataset</th>
                      <th scope="col">Rows</th>
                      <th scope="col">Quality</th>
                      <th scope="col">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {datasets.slice(0, 5).map((ds) => (
                      <tr key={ds.id}>
                        <td>
                          <div className="row" style={{ gap: 12 }}>
                            <span className="card-ico" style={{ width: 34, height: 34, flex: '0 0 34px' }}>
                              <Icon name="file" size={16} />
                            </span>
                            <div>
                              <div className="td-strong">{ds.name || 'Untitled dataset'}</div>
                              <div className="td-muted">
                                {ds.original_filename} · {shortId(ds.id, 6)}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td className="mono">{ds.row_count?.toLocaleString()}</td>
                        <td>
                          {ds.quality_score != null ? (
                            <div className="row" style={{ gap: 8 }}>
                              <div className="progress" style={{ width: 64 }}>
                                <div className="bar" style={{ width: `${ds.quality_score}%` }} />
                              </div>
                              <span className="text-sm">{ds.quality_score.toFixed(0)}%</span>
                            </div>
                          ) : (
                            <span className="subtle">—</span>
                          )}
                        </td>
                        <td>
                          <Pill tone={statusTone(ds.status)}>{ds.status}</Pill>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </Reveal>

        <Reveal delay={120}>
          <div className="stack">
            <Card>
              <CardHead icon="shield" title="System Status" sub="Live backend diagnostics" />
              {system ? (
                <div className="stack" style={{ gap: 10 }}>
                  <div className="row between">
                    <span className="muted text-sm">Hadoop</span>
                    <Pill tone={system.hadoop_available ? 'success' : 'muted'}>
                      {system.hadoop_available ? 'Available' : 'Not available'}
                    </Pill>
                  </div>
                  <div className="row between">
                    <span className="muted text-sm">HDFS</span>
                    <Pill tone={system.hdfs?.available ? 'success' : 'muted'}>
                      {system.hdfs?.available ? 'Available' : 'Not available'}
                    </Pill>
                  </div>
                  <div className="row between">
                    <span className="muted text-sm">Storage used</span>
                    <span className="td-strong text-sm">{system.storage.total_human}</span>
                  </div>
                  <div className="row between">
                    <span className="muted text-sm">Writable directories</span>
                    <span className="td-strong text-sm">
                      {writable}/{totalDirs}
                    </span>
                  </div>
                  <div className="row between">
                    <span className="muted text-sm">Max upload</span>
                    <span className="td-strong text-sm">{system.config.max_upload_mb} MB</span>
                  </div>
                </div>
              ) : (
                <EmptyState icon="server" title="Status unavailable" message="The backend did not respond." />
              )}
            </Card>

            <Card>
              <CardHead icon="gauge" title="Quality Index" />
              <div className="score-block" style={{ justifyContent: 'center', paddingTop: 4 }}>
                <ProgressRing
                  value={quality}
                  size={120}
                  stroke={11}
                  label={overview?.overall_quality_score == null ? '—' : undefined}
                  sublabel="Overall"
                />
                <div className="score-meta">
                  <span className="sv">{latest?.name ?? 'No dataset'}</span>
                  <span className="sl">{(overview?.processed_records ?? 0).toLocaleString()} processed records</span>
                  <span className="sl">{running} active job{running === 1 ? '' : 's'}</span>
                </div>
              </div>
            </Card>

            <Card>
              <CardHead
                icon="alert"
                title="Data Quality Breakdown"
                sub={latest ? `Issues in ${latest.name}` : 'Latest dataset issues'}
              />
              {latest && qualityBreakdown.length > 0 ? (
                <BarChart data={qualityBreakdown} labels={qualityBreakdownLabels} height={180} />
              ) : (
                <EmptyState icon="database" title="No dataset" message="Upload a dataset to inspect quality issues." />
              )}
            </Card>
          </div>
        </Reveal>
      </div>

      {/* ---------------------- Jobs + quick actions ---------------------- */}
      <SectionHead eyebrow="Activity" title="Processing & shortcuts" sub="Follow jobs and jump straight into the next step" />
      <div className="grid grid-main">
        <Reveal delay={60}>
          <Card>
            <CardHead
              icon="activity"
              title="Recent Jobs"
              sub="Latest processing jobs"
              action={
                <Button size="sm" variant="ghost" icon="arrow-right" onClick={() => navigate('jobs')}>
                  View all
                </Button>
              }
            />
            {loading ? (
              <Skeleton lines={3} />
            ) : recentJobs.length === 0 ? (
              <EmptyState
                icon="layers"
                title="No jobs yet"
                message="Start a cleaning job from the Cleaning page."
                action={
                  <Button variant="ghost" icon="wand" onClick={() => navigate('cleaning')}>
                    Open cleaning
                  </Button>
                }
              />
            ) : (
              <div className="grid grid-3">
                {recentJobs.map((job) => (
                  <div key={job.id} className="rule" style={{ flexDirection: 'column', alignItems: 'stretch', cursor: 'default' }}>
                    <div className="row between">
                      <span className="td-strong mono">{job.id.slice(0, 8)}…</span>
                      <Pill tone={statusTone(job.status)}>{job.status}</Pill>
                    </div>
                    <div style={{ marginTop: 14 }}>
                      <ProgressBar
                        value={job.progress ?? (job.status === 'completed' ? 100 : job.status === 'queued' ? 0 : null)}
                      />
                    </div>
                    <div className="row between mt-1">
                      <span className="subtle text-sm">
                        {job.execution_mode ? `${job.execution_mode} mode` : '—'}
                      </span>
                      <span className="text-sm">{progressLabel(job)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div className="row between mt-3" style={{ borderTop: '1px solid var(--border)', paddingTop: 14 }}>
              <span className="muted text-sm">
                {running} active · {done} completed
              </span>
              <Button size="sm" variant="ghost" icon="zap" onClick={() => navigate('cleaning')}>
                New job
              </Button>
            </div>
          </Card>
        </Reveal>

        <Reveal delay={110}>
          <Card>
            <CardHead icon="zap" title="Quick Actions" sub="One tap to the next step" />
            <div className="grid" style={{ gridTemplateColumns: 'repeat(2, 1fr)', gap: 10 }}>
              {(
                [
                  { label: 'Upload', icon: 'upload' },
                  { label: 'Clean', icon: 'wand' },
                  { label: 'Analytics', icon: 'chart' },
                  { label: 'Report', icon: 'file' },
                ] as const
              ).map((a) => (
                <button
                  key={a.label}
                  className="rule"
                  onClick={() => handleQuickAction(a.label)}
                  style={{ justifyContent: 'center', padding: '18px 10px', flexDirection: 'column', textAlign: 'center', gap: 8 }}
                >
                  <Icon name={a.icon} size={22} style={{ color: 'var(--accent)' }} />
                  <span className="rule-name">{a.label}</span>
                </button>
              ))}
            </div>
          </Card>
        </Reveal>
      </div>
    </div>
  );
}
