import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, type Dataset, type Job } from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon } from '../components/Icons';
import {
  Button,
  Card,
  EmptyState,
  Modal,
  Pill,
  ProgressBar,
  Skeleton,
  statusTone,
  Tabs,
  type PillTone,
} from '../components/ui';
import { formatDateTime, shortId } from '../utils/format';

const FILTERS = ['all', 'running', 'queued', 'completed', 'failed', 'cancelled'] as const;

function triggerDownload(url: string) {
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function progressLabel(job: Job): string {
  if (job.progress != null) return `${job.progress}%`;
  if (job.status === 'completed') return '100%';
  return '—';
}

export function JobsPage() {
  const { toast } = useApp();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('all');
  const [confirm, setConfirm] = useState<Job | null>(null);
  const [detail, setDetail] = useState<Job | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [jobList, datasetList] = await Promise.all([api.listJobs(), api.listDatasets()]);
      setJobs(jobList);
      setDatasets(datasetList);
    } catch (err) {
      setJobs([]);
      toast((err as Error).message, 'error');
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  const filtered = useMemo(
    () => (filter === 'all' ? jobs : jobs.filter((j) => j.status === filter)),
    [jobs, filter],
  );

  const counts = useMemo(
    () => ({
      running: jobs.filter((j) => j.status === 'running').length,
      queued: jobs.filter((j) => j.status === 'queued').length,
      completed: jobs.filter((j) => j.status === 'completed').length,
      failed: jobs.filter((j) => j.status === 'failed').length,
      cancelled: jobs.filter((j) => j.status === 'cancelled').length,
    }),
    [jobs],
  );

  const openDetail = async (job: Job) => {
    setDetail(job);
    setDetailLoading(true);
    try {
      const fresh = await api.getJob(job.id);
      if (fresh) setDetail(fresh);
    } catch (err) {
      toast((err as Error).message, 'error');
    } finally {
      setDetailLoading(false);
    }
  };

  const cancel = async () => {
    if (!confirm) return;
    const target = confirm;
    setConfirm(null);
    try {
      const updated = await api.cancelJob(target.id);
      if (updated) {
        setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
      }
      toast('Cancellation requested', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
      await load();
    }
  };

  const summary = detail?.summary ?? {};

  const datasetFor = (id?: string | null) => {
    if (!id) return null;
    return datasets.find((d) => d.id === id) ?? null;
  };

  const datasetName = (id?: string | null) => {
    const dataset = datasetFor(id);
    return dataset?.name || (id ? `Unknown dataset · ${shortId(id, 8)}` : '—');
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="layers" size={14} /> Workspace
          </span>
          <h1>Processing Jobs</h1>
          <p className="sub">Monitor and control every data-processing job in the pipeline.</p>
        </div>
        <div className="row wrap">
          <Button variant="ghost" icon="refresh" onClick={load} disabled={loading}>
            Refresh
          </Button>
        </div>
      </div>

      <Reveal>
        <div className="grid grid-kpi">
          <SummaryCard label="Running" value={counts.running} tone="running" icon="activity" />
          <SummaryCard label="Queued" value={counts.queued} tone="warning" icon="clock" />
          <SummaryCard label="Completed" value={counts.completed} tone="success" icon="check-circle" />
          <SummaryCard label="Failed" value={counts.failed} tone="danger" icon="x-circle" />
        </div>
      </Reveal>

      <Reveal delay={80}>
        <Card style={{ marginTop: 20 }} pad={false}>
          <div style={{ padding: '18px 20px' }} className="row wrap between">
            <Tabs
              ariaLabel="Filter jobs by status"
              value={filter}
              onChange={(value) => setFilter(value)}
              tabs={[
                { id: 'all', label: 'All', count: jobs.length },
                { id: 'running', label: 'Running', count: counts.running },
                { id: 'queued', label: 'Queued', count: counts.queued },
                { id: 'completed', label: 'Completed', count: counts.completed },
                { id: 'failed', label: 'Failed', count: counts.failed },
                { id: 'cancelled', label: 'Cancelled', count: counts.cancelled },
              ]}
            />
            <span className="subtle text-sm">{filtered.length} jobs</span>
          </div>

          {loading ? (
            <div style={{ padding: 24 }}>
              <Skeleton lines={6} />
            </div>
          ) : filtered.length === 0 ? (
            <EmptyState
              icon="layers"
              title="No jobs here"
              message="Start a cleaning job to populate this list."
            />
          ) : (
            <div className="table-wrap" style={{ border: 'none', borderRadius: 0 }}>
              <table className="tbl">
                <caption className="sr-only">Processing jobs with dataset, progress, mode, status and actions</caption>
                <thead>
                  <tr>
                    <th scope="col">Job</th>
                    <th scope="col">Dataset</th>
                    <th scope="col">Progress</th>
                    <th scope="col">Mode</th>
                    <th scope="col">Status</th>
                    <th scope="col">Created</th>
                    <th scope="col" style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((job, i) => (
                    <tr
                      key={job.id}
                      style={{ animation: `pageIn 0.4s var(--ease) both`, animationDelay: `${i * 45}ms` }}
                    >
                      <td>
                        <div className="td-strong mono">{job.id.slice(0, 10)}…</div>
                        <div className="td-muted">{job.job_type}</div>
                      </td>
                      <td>
                        <div className="td-strong truncate" style={{ maxWidth: 200 }}>
                          {datasetName(job.dataset_id)}
                        </div>
                        <div className="td-muted mono">{shortId(job.dataset_id, 8)}</div>
                      </td>
                      <td style={{ minWidth: 150 }}>
                        <div className="row" style={{ gap: 10 }}>
                          <div className="grow">
                            <ProgressBar
                              value={
                                job.progress ??
                                (job.status === 'completed' ? 100 : job.status === 'queued' ? 0 : null)
                              }
                            />
                          </div>
                          <span className="text-sm td-strong" style={{ width: 40, textAlign: 'right' }}>
                            {progressLabel(job)}
                          </span>
                        </div>
                      </td>
                      <td>
                        <Pill tone={job.execution_mode === 'hadoop' ? 'info' : 'muted'}>
                          {job.execution_mode ?? job.mode}
                        </Pill>
                      </td>
                      <td>
                        <Pill tone={statusTone(job.status)}>{job.status}</Pill>
                      </td>
                      <td className="td-muted text-sm">
                        {job.created_at ? new Date(job.created_at).toLocaleString() : '—'}
                      </td>
                      <td>
                        <div className="row-actions">
                          <button
                            className="icon-btn"
                            style={{ width: 32, height: 32 }}
                            title="View details"
                            aria-label={`View job ${job.id.slice(0, 8)} details`}
                            onClick={() => openDetail(job)}
                          >
                            <Icon name="eye" size={15} />
                          </button>
                          {job.has_output && (
                            <button
                              className="icon-btn"
                              style={{ width: 32, height: 32 }}
                              title="Download cleaned output"
                              aria-label={`Download cleaned output for job ${job.id.slice(0, 8)}`}
                              onClick={() => triggerDownload(api.jobOutputUrl(job.id))}
                            >
                              <Icon name="download" size={15} />
                            </button>
                          )}
                          {['running', 'queued'].includes(job.status) && (
                            <button
                              className="icon-btn"
                              style={{ width: 32, height: 32, color: 'var(--danger)' }}
                              title="Cancel"
                              aria-label={`Cancel job ${job.id.slice(0, 8)}`}
                              onClick={() => setConfirm(job)}
                            >
                              <Icon name="x-circle" size={15} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </Reveal>

      {detail && (
        <Modal
          title={`Job ${detail.id.slice(0, 12)}`}
          onClose={() => setDetail(null)}
          actions={
            <>
              {detail.has_output && (
                <Button
                  variant="ghost"
                  icon="download"
                  onClick={() => triggerDownload(api.jobOutputUrl(detail.id))}
                >
                  Download output
                </Button>
              )}
              <Button variant="primary" icon="close" onClick={() => setDetail(null)}>
                Close
              </Button>
            </>
          }
        >
          {detailLoading ? (
            <Skeleton lines={4} />
          ) : (
            <div className="stack" style={{ gap: 12 }}>
              <div className="row wrap" style={{ gap: 18 }}>
                <Meta label="Status" value={<Pill tone={statusTone(detail.status)}>{detail.status}</Pill>} />
                <Meta label="Requested mode" value={detail.mode} />
                <Meta label="Execution mode" value={detail.execution_mode} />
                <Meta label="Progress" value={progressLabel(detail)} />
                <Meta label="Dataset" value={datasetName(detail.dataset_id)} />
                <Meta
                  label="Duration"
                  value={detail.duration_seconds != null ? `${detail.duration_seconds}s` : '—'}
                />
                <Meta
                  label="Created"
                  value={formatDateTime(detail.created_at)}
                />
              </div>

              {detail.error && (
                <div
                  className="row"
                  style={{ gap: 8, padding: 12, borderRadius: 10, background: 'var(--danger-soft)' }}
                >
                  <Icon name="alert" size={16} style={{ color: 'var(--danger)' }} />
                  <span className="text-sm" style={{ color: 'var(--danger)' }}>
                    {detail.error}
                  </span>
                </div>
              )}

              <div className="row between" style={{ borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                <span className="td-strong">Summary</span>
              </div>
              <div className="grid grid-3" style={{ gap: 10 }}>
                <Meta label="Original records" value={fmt(summary.original_records)} />
                <Meta label="Cleaned records" value={fmt(summary.cleaned_records)} />
                <Meta label="Duplicates removed" value={fmt(summary.duplicates_removed)} />
                <Meta label="Empty rows removed" value={fmt(summary.empty_rows_removed)} />
                <Meta label="Missing handled" value={fmt(summary.missing_values_handled)} />
                <Meta label="Quarantined" value={fmt(summary.quarantined_records)} />
                <Meta label="Invalid dates" value={fmt(summary.invalid_dates)} />
                <Meta label="Invalid numeric" value={fmt(summary.invalid_numeric)} />
                <Meta label="Invalid categorical" value={fmt(summary.invalid_categorical)} />
              </div>

              {summary.operations_applied?.length ? (
                <div className="row wrap" style={{ gap: 8 }}>
                  {(summary.operations_applied ?? []).map((op: string) => (
                    <Pill key={op} tone="muted">
                      {op}
                    </Pill>
                  ))}
                </div>
              ) : null}

              <div className="row between" style={{ borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                <span className="td-strong">Logs</span>
              </div>
              <pre
                className="mono text-sm"
                style={{
                  margin: 0,
                  padding: 12,
                  maxHeight: 220,
                  overflow: 'auto',
                  background: 'var(--surface-2)',
                  borderRadius: 10,
                  whiteSpace: 'pre-wrap',
                }}
              >
                {detail.logs || 'No logs recorded.'}
              </pre>
            </div>
          )}
        </Modal>
      )}

      {confirm && (
        <Modal
          title="Cancel job"
          onClose={() => setConfirm(null)}
          actions={
            <>
              <Button variant="ghost" onClick={() => setConfirm(null)}>
                Keep running
              </Button>
              <Button variant="danger" icon="x-circle" onClick={cancel}>
                Cancel job
              </Button>
            </>
          }
        >
          <p>
            Cancelling <strong>{confirm.id.slice(0, 8)}</strong> will stop all processing and may leave
            partial results.
          </p>
        </Modal>
      )}
    </div>
  );

  function fmt(value: unknown): string {
    return typeof value === 'number' ? value.toLocaleString() : '—';
  }

  function Meta({ label, value }: { label: string; value: React.ReactNode }) {
    return (
      <div>
        <div className="subtle" style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          {label}
        </div>
        <div className="td-strong text-sm" style={{ marginTop: 2, textTransform: 'capitalize' }}>
          {value}
        </div>
      </div>
    );
  }

  function SummaryCard({ label, value, tone, icon }: { label: string; value: number; tone: PillTone; icon: any }) {
    const color = tone === 'running' ? 'var(--accent)' : `var(--${tone})`;
    return (
      <div className="card kpi hover">
        <div className="kpi-top">
          <span className="kpi-label">{label}</span>
          <span className="kpi-ico" style={{ color }}>
            <Icon name={icon} size={19} />
          </span>
        </div>
        <div className="kpi-value">{value}</div>
        <span className="kpi-delta flat">{label.toLowerCase()} jobs</span>
      </div>
    );
  }
}