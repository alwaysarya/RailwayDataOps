import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  api,
  type Dataset,
  type DistributedHdfs,
  type DistributedJobDetail,
  type DistributedMeta,
  type DistributedReadiness,
  type DistributedRun,
  type DistributedRuns,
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
import { VisualBand } from '../components/Visual';

function formatNumber(value: number | null | undefined): string {
  return value == null ? '—' : value.toLocaleString();
}

function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return unit === 0 ? `${Math.round(value)} ${units[unit]}` : `${value.toFixed(1)} ${units[unit]}`;
}

function modeTone(run: DistributedRun): PillTone {
  if (run.distributed) return 'info';
  if (run.requested_mode === 'hadoop') return 'warning';
  return 'muted';
}

function modeLabel(run: DistributedRun): string {
  if (run.distributed) return 'Hadoop';
  if (run.requested_mode === 'hadoop') return 'Local fallback';
  return 'Local';
}

function clusterTone(available: boolean): PillTone {
  return available ? 'success' : 'warning';
}

const ACTIVE = ['queued', 'running'];

export function DistributedPage() {
  const { navigate, toast } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [meta, setMeta] = useState<DistributedMeta | null>(null);
  const [datasetId, setDatasetId] = useState('');
  const [readiness, setReadiness] = useState<DistributedReadiness | null>(null);
  const [runs, setRuns] = useState<DistributedRuns | null>(null);
  const [selected, setSelected] = useState<DistributedJobDetail | null>(null);
  const [hdfs, setHdfs] = useState<DistributedHdfs | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingReadiness, setLoadingReadiness] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [loadingHdfs, setLoadingHdfs] = useState(false);
  const [starting, setStarting] = useState(false);
  const [activeJob, setActiveJob] = useState<{ id: string; status: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [hdfsError, setHdfsError] = useState<string | null>(null);
  const pollRef = useRef(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [datasetList, distributedMeta, runList] = await Promise.all([
        api.listDatasets(),
        api.getDistributedMeta(),
        api.getDistributedRuns(),
      ]);
      setDatasets(datasetList);
      setMeta(distributedMeta);
      setRuns(runList);
      setDatasetId((previous) => previous || datasetList[0]?.id || '');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    return () => {
      pollRef.current = false;
    };
  }, [load]);

  const loadReadiness = useCallback(async (id: string) => {
    if (!id) {
      setReadiness(null);
      return;
    }
    setLoadingReadiness(true);
    try {
      setReadiness(await api.getDistributedReadiness(id));
    } catch (err) {
      setReadiness(null);
      toast((err as Error).message, 'error');
    } finally {
      setLoadingReadiness(false);
    }
  }, [toast]);

  useEffect(() => {
    loadReadiness(datasetId);
  }, [datasetId, loadReadiness]);

  const loadRuns = useCallback(async () => {
    try {
      setRuns(await api.getDistributedRuns());
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  }, [toast]);

  const openRun = useCallback(async (jobId: string, live = false) => {
    setLoadingDetail(true);
    setDetailError(null);
    setSelected(null);
    try {
      setSelected(await api.getDistributedJob(jobId, live));
    } catch (err) {
      setDetailError((err as Error).message);
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  const loadHdfs = useCallback(async () => {
    setLoadingHdfs(true);
    setHdfsError(null);
    try {
      setHdfs(await api.getHdfsInventory());
    } catch (err) {
      setHdfs(null);
      setHdfsError((err as Error).message);
    } finally {
      setLoadingHdfs(false);
    }
  }, []);

  const waitForJob = useCallback(async (jobId: string) => {
    pollRef.current = true;
    for (let attempt = 0; attempt < 140 && pollRef.current; attempt += 1) {
      await new Promise((resolve) => setTimeout(resolve, 3000));
      const job = await api.getJob(jobId);
      if (!job) break;
      setActiveJob({ id: jobId, status: job.status });
      if (!ACTIVE.includes(job.status)) {
        pollRef.current = false;
        if (job.status === 'completed') {
          toast(
            job.execution_mode === 'hadoop'
              ? 'Hadoop Streaming job completed'
              : 'Job completed locally (Hadoop was not used)',
            job.execution_mode === 'hadoop' ? 'success' : 'warning',
          );
        } else {
          toast(job.error || `Job ${job.status}`, 'error');
        }
        await loadRuns();
        await loadReadiness(datasetId);
        await openRun(jobId, job.execution_mode === 'hadoop');
        return;
      }
    }
    pollRef.current = false;
    setActiveJob(null);
  }, [datasetId, loadReadiness, loadRuns, openRun, toast]);

  const runDistributed = async () => {
    if (!datasetId || !readiness?.ready) return;
    setStarting(true);
    try {
      const job = await api.startJob(datasetId, {}, 'hadoop');
      setActiveJob({ id: job.id, status: job.status });
      toast('Submitted Hadoop Streaming job', 'success');
      await waitForJob(job.id);
    } catch (err) {
      toast((err as Error).message, 'error');
    } finally {
      setStarting(false);
      setActiveJob(null);
    }
  };

  const selectedDataset = useMemo(
    () => datasets.find((dataset) => dataset.id === datasetId) ?? null,
    [datasets, datasetId],
  );

  const cluster = meta?.cluster;
  const clusterAvailable = Boolean(cluster?.available);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="server" size={14} /> Workspace
          </span>
          <h1>Distributed Processing</h1>
          <p className="sub">
            Submit real Hadoop Streaming jobs and inspect what the cluster actually did:
            YARN application, map/reduce tasks, MapReduce counters and HDFS staging.
          </p>
        </div>
        <div className="row wrap">
          <Button variant="ghost" icon="layers" onClick={() => navigate('jobs')}>
            All jobs
          </Button>
          <Button
            variant="ghost"
            icon="refresh"
            onClick={async () => {
              await load();
              if (datasetId) await loadReadiness(datasetId);
              toast('Cluster status refreshed', 'success');
            }}
            disabled={loading}
          >
            Refresh
          </Button>
        </div>
      </div>

      <Reveal>
        <VisualBand
          src="./assets/distributed-flow.svg"
          kicker="Distributed engine"
          title="Watch the work split, shuffle and converge."
          text="Every submission is planned, staged in HDFS and executed as real MapReduce tasks when the cluster is reachable — otherwise RailGuard runs the same job locally and records the fallback honestly."
          position="center 50%"
          aside={
            <div className="vb-stats">
              <div className="vb-stat">
                <span className="vs-label">Engine</span>
                <span className="vs-value">{meta?.engine ?? '—'}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Runs</span>
                <span className="vs-value">{runs?.count ?? 0}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Hadoop</span>
                <span className="vs-value">{runs?.distributed ?? 0}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Fallback</span>
                <span className="vs-value">{runs?.fallback ?? 0}</span>
              </div>
            </div>
          }
        />
      </Reveal>

      {error && (
        <div className="callout warn" style={{ marginBottom: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not load distributed processing</strong>
            <p>{error}</p>
          </div>
        </div>
      )}

      <Reveal>
        <div className="grid grid-kpi">
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Cluster</span>
              <span className="kpi-ico" style={{ color: clusterAvailable ? 'var(--success)' : 'var(--warning)' }}>
                <Icon name="server" size={19} />
              </span>
            </div>
            <div className="kpi-value" style={{ color: clusterAvailable ? 'var(--success)' : 'var(--warning)' }}>
              {loading ? '—' : clusterAvailable ? 'Online' : 'Offline'}
            </div>
            <span className="kpi-delta flat">
              {cluster?.hadoop?.version ?? cluster?.detail ?? 'probing cluster'}
            </span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Hadoop runs</span>
              <span className="kpi-ico" style={{ color: 'var(--info)' }}>
                <Icon name="layers" size={19} />
              </span>
            </div>
            <div className="kpi-value">{formatNumber(runs?.distributed ?? 0)}</div>
            <span className="kpi-delta flat">executed on the cluster</span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Local fallbacks</span>
              <span className="kpi-ico" style={{ color: 'var(--warning)' }}>
                <Icon name="alert" size={19} />
              </span>
            </div>
            <div className="kpi-value">{formatNumber(runs?.fallback ?? 0)}</div>
            <span className="kpi-delta flat">requested Hadoop, ran locally</span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Configured reducers</span>
              <span className="kpi-ico" style={{ color: 'var(--accent)' }}>
                <Icon name="cpu" size={19} />
              </span>
            </div>
            <div className="kpi-value">{formatNumber(meta?.settings.configured_reducers ?? 0)}</div>
            <span className="kpi-delta flat">from server configuration</span>
          </div>
        </div>
      </Reveal>

      <div className="grid grid-main" style={{ marginTop: 18 }}>
        <Reveal delay={40}>
          <Card>
            <CardHead
              icon="target"
              title="Run a real distributed cleaning job"
              sub={meta?.description ?? 'Checks the cluster before submitting anything.'}
              action={
                <Pill tone={clusterTone(clusterAvailable)}>
                  {clusterAvailable ? 'HDFS + YARN ready' : 'Cluster unavailable'}
                </Pill>
              }
            />
            {loading ? (
              <Skeleton lines={4} />
            ) : datasets.length === 0 ? (
              <EmptyState
                icon="database"
                title="No datasets available"
                message="Upload a CSV dataset, then it can be cleaned through Hadoop Streaming."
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
                    disabled={starting}
                    aria-label="Select dataset to run with Hadoop"
                  >
                    {datasets.map((dataset) => (
                      <option key={dataset.id} value={dataset.id}>
                        {datasetLabel(dataset)}
                      </option>
                    ))}
                  </select>
                  <Button
                    variant="primary"
                    icon="play"
                    onClick={runDistributed}
                    disabled={starting || !readiness?.ready}
                  >
                    {starting ? 'Running…' : 'Run with Hadoop'}
                  </Button>
                </div>

                {selectedDataset && (
                  <div className="row wrap" style={{ gap: 6 }}>
                    <Pill tone="muted">{formatNumber(selectedDataset.row_count)} rows</Pill>
                    <Pill tone="muted">{formatNumber(selectedDataset.column_count)} columns</Pill>
                    <Pill tone="muted">{formatBytes(selectedDataset.file_size)}</Pill>
                  </div>
                )}

                {activeJob && (
                  <div className="callout">
                    <Icon name="activity" size={18} />
                    <div>
                      <strong>Job {shortId(activeJob.id, 10)} is {activeJob.status}</strong>
                      <p>
                        Watching the persisted job record. A real Hadoop run usually takes
                        30–120 seconds on this single-node cluster.
                      </p>
                    </div>
                    <Pill tone={statusTone(activeJob.status)}>{activeJob.status}</Pill>
                  </div>
                )}

                {loadingReadiness ? (
                  <Skeleton lines={2} />
                ) : readiness ? (
                  <>
                    {readiness.ready ? (
                      <div className="callout ok">
                        <Icon name="check-circle" size={18} />
                        <div>
                          <strong>Ready to submit to the cluster</strong>
                          <p>
                            Input {readiness.input.name} · {formatBytes(readiness.input.size_bytes)} ·{' '}
                            {formatNumber(readiness.input.rows)} rows · ~
                            {formatNumber(readiness.plan.estimated_mappers)} map split
                            {readiness.plan.estimated_mappers === 1 ? '' : 's'} (estimate) ·{' '}
                            {readiness.plan.configured_reducers} reducers configured.
                          </p>
                        </div>
                      </div>
                    ) : (
                      <div className="callout warn">
                        <Icon name="alert" size={18} />
                        <div>
                          <strong>This dataset cannot run on the cluster right now</strong>
                          <p>{readiness.blockers.join(' · ')}</p>
                        </div>
                      </div>
                    )}
                    <div className="row wrap" style={{ gap: 6 }}>
                      <Pill tone={readiness.plan.fallback_available ? 'warning' : 'muted'}>
                        fallback {readiness.plan.fallback_available ? 'enabled' : 'disabled'}
                      </Pill>
                      <Pill tone="muted">namespace {readiness.plan.hdfs_namespace}</Pill>
                      <Pill tone="muted">checked {timeAgo(readiness.checked_at)}</Pill>
                    </div>
                  </>
                ) : null}
              </div>
            )}
          </Card>
        </Reveal>

        <Reveal delay={60}>
          <Card>
            <CardHead
              icon="cloud"
              title="HDFS inventory"
              sub="Real Hadoop filesystem entries under the RailGuard namespace"
              action={
                <Button
                  variant="ghost"
                  size="sm"
                  icon="refresh"
                  onClick={loadHdfs}
                  disabled={loadingHdfs}
                >
                  {loadingHdfs ? 'Scanning…' : 'Browse'}
                </Button>
              }
            />
            {hdfsError ? (
              <div className="callout warn">
                <Icon name="alert" size={17} />
                <div>
                  <strong>Could not read HDFS</strong>
                  <p>{hdfsError}</p>
                </div>
              </div>
            ) : !hdfs ? (
              <p className="subtle text-sm" style={{ margin: 0 }}>
                Browse HDFS to list the input/output directories the cluster kept for each job.
              </p>
            ) : !hdfs.available ? (
              <div className="callout warn">
                <Icon name="alert" size={17} />
                <div>
                  <strong>HDFS is not reachable</strong>
                  <p>{hdfs.detail}</p>
                </div>
              </div>
            ) : hdfs.count === 0 ? (
              <p className="subtle text-sm" style={{ margin: 0 }}>
                No job directories under {hdfs.path} yet.
              </p>
            ) : (
              <div className="stack" style={{ gap: 8 }}>
                <div className="row wrap" style={{ gap: 6 }}>
                  <Pill tone="muted">{hdfs.count} entries</Pill>
                  <Pill tone="muted">{hdfs.file_count} files</Pill>
                  <Pill tone="muted">{formatBytes(hdfs.total_bytes)}</Pill>
                </div>
                <div className="table-wrap" style={{ border: 'none', maxHeight: 260, overflow: 'auto' }} data-lenis-prevent>
                  <table className="tbl">
                    <caption className="sr-only">HDFS inventory entries under the RailGuard namespace</caption>
                    <thead>
                      <tr>
                        <th scope="col">Path</th>
                        <th scope="col">Type</th>
                        <th scope="col" style={{ textAlign: 'right' }}>Size</th>
                      </tr>
                    </thead>
                    <tbody>
                      {hdfs.entries.slice(0, 60).map((entry) => (
                        <tr key={entry.path}>
                          <td className="mono text-sm truncate" style={{ maxWidth: 320 }} title={entry.path}>
                            {entry.path}
                          </td>
                          <td className="td-muted text-sm">{entry.type}</td>
                          <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                            {entry.type === 'file' ? formatBytes(entry.size_bytes) : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </Card>
        </Reveal>
      </div>

      <Reveal delay={80}>
        <Card style={{ marginTop: 18 }}>
          <CardHead
            icon="activity"
            title="Hadoop job history"
            sub="Every job that requested Hadoop, including honest local fallbacks"
            action={
              <Button variant="ghost" size="sm" icon="refresh" onClick={loadRuns}>
                Reload
              </Button>
            }
          />
          {loading ? (
            <Skeleton lines={5} />
          ) : !runs || runs.runs.length === 0 ? (
            <EmptyState
              icon="server"
              title="No Hadoop jobs yet"
              message="Submit a dataset with Hadoop mode and its real cluster metadata appears here."
            />
          ) : (
            <div className="table-wrap" style={{ border: 'none' }}>
              <table className="tbl">
                <caption className="sr-only">Hadoop job history with execution mode, tasks and status</caption>
                <thead>
                  <tr>
                    <th scope="col">Run</th>
                    <th scope="col">Dataset</th>
                    <th scope="col">Execution</th>
                    <th scope="col">YARN application</th>
                    <th scope="col">Tasks</th>
                    <th scope="col">Rows</th>
                    <th scope="col">Duration</th>
                    <th scope="col">Status</th>
                    <th scope="col" style={{ textAlign: 'right' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.runs.map((run) => {
                    const active = selected?.run.job_id === run.job_id;
                    return (
                      <tr key={run.job_id}>
                        <td>
                          <div className="td-strong text-sm">{formatDateTime(run.completed_at ?? run.created_at)}</div>
                          <div className="subtle text-sm mono">{shortId(run.job_id, 10)}</div>
                        </td>
                        <td className="td-muted text-sm truncate" style={{ maxWidth: 180 }}>
                          {run.dataset_name ?? shortId(run.dataset_id, 8)}
                        </td>
                        <td>
                          <Pill tone={modeTone(run)}>{modeLabel(run)}</Pill>
                        </td>
                        <td className="td-muted text-sm mono">
                          {run.hadoop_job_id ? shortId(run.hadoop_job_id, 14) : '—'}
                        </td>
                        <td className="td-muted text-sm">
                          {run.num_mappers == null && run.num_reducers == null
                            ? '—'
                            : `${formatNumber(run.num_mappers)} map / ${formatNumber(run.num_reducers)} reduce`}
                        </td>
                        <td className="td-muted text-sm">
                          {formatNumber(run.rows_in)} → {formatNumber(run.rows_out)}
                        </td>
                        <td className="td-muted text-sm">
                          {run.duration_seconds == null ? '—' : `${run.duration_seconds}s`}
                        </td>
                        <td>
                          <Pill tone={statusTone(run.status)}>{run.status}</Pill>
                        </td>
                        <td>
                          <div className="row-actions" style={{ justifyContent: 'flex-end' }}>
                            <Button
                              variant={active ? 'primary' : 'ghost'}
                              size="sm"
                              icon="eye"
                              onClick={() => openRun(run.job_id, run.distributed)}
                              disabled={active && loadingDetail}
                            >
                              Inspect
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </Reveal>

      {detailError && (
        <div className="callout warn" style={{ marginTop: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not inspect this run</strong>
            <p>{detailError}</p>
          </div>
        </div>
      )}

      {loadingDetail && !selected ? (
        <Card style={{ marginTop: 18 }}>
          <Skeleton lines={7} />
        </Card>
      ) : selected ? (
        <RunDetail
          detail={selected}
          onVerify={() => openRun(selected.run.job_id, true)}
          verifying={loadingDetail}
          onBrowseHdfs={async () => {
            await loadHdfs();
            toast('HDFS inventory refreshed', 'success');
          }}
        />
      ) : null}
    </div>
  );
}

function RunDetail({
  detail,
  onVerify,
  verifying,
  onBrowseHdfs,
}: {
  detail: DistributedJobDetail;
  onVerify: () => void;
  verifying: boolean;
  onBrowseHdfs: () => void;
}) {
  const run = detail.run;
  const hdfs = run.hdfs;
  return (
    <Reveal delay={100}>
      <Card style={{ marginTop: 18 }}>
        <CardHead
          icon={run.distributed ? 'check-circle' : 'info'}
          title={`Run ${shortId(run.job_id, 12)}`}
          sub={`${run.distributed ? 'Executed by Hadoop Streaming on the cluster' : 'Not executed on the cluster'} · ${formatDateTime(run.completed_at)}`}
          action={
            <div className="row wrap" style={{ gap: 6 }}>
              <Pill tone={modeTone(run)}>{modeLabel(run)}</Pill>
              <Pill tone={statusTone(run.status)}>{run.status}</Pill>
            </div>
          }
        />

        {!run.distributed && (
          <div className="callout warn" style={{ marginBottom: 14 }}>
            <Icon name="alert" size={18} />
            <div>
              <strong>This run was not distributed</strong>
              <p>
                {run.fallback_reason
                  ? `Hadoop could not be used: ${run.fallback_reason}`
                  : 'The job was submitted in local mode, so no HDFS or YARN resources were used.'}
              </p>
            </div>
          </div>
        )}

        <div className="grid grid-3" style={{ gap: 12 }}>
          <Meta label="Requested mode" value={run.requested_mode} />
          <Meta label="Execution mode" value={run.execution_mode} />
          <Meta label="Engine" value={run.engine} />
          <Meta label="YARN application" value={run.hadoop_job_id ?? '—'} mono />
          <Meta label="Map tasks" value={formatNumber(run.num_mappers)} />
          <Meta label="Reduce tasks" value={formatNumber(run.num_reducers)} />
          <Meta label="Rows in → out" value={`${formatNumber(run.rows_in)} → ${formatNumber(run.rows_out)}`} />
          <Meta label="Duration" value={run.duration_seconds == null ? '—' : `${run.duration_seconds}s`} />
          <Meta label="Input / output bytes" value={`${formatBytes(run.input_bytes)} / ${formatBytes(run.output_bytes)}`} />
        </div>

        <div className="row between" style={{ borderTop: '1px solid var(--border)', marginTop: 14, paddingTop: 12 }}>
          <span className="td-strong">MapReduce counters</span>
          <span className="subtle text-sm">reported by the cluster</span>
        </div>
        {run.counter_rows.length === 0 ? (
          <p className="subtle text-sm" style={{ margin: '8px 0 0' }}>
            No counters were recorded for this run.
          </p>
        ) : (
          <div className="table-wrap" style={{ border: 'none' }}>
            <table className="tbl">
              <caption className="sr-only">MapReduce counters reported by the cluster</caption>
              <thead>
                <tr>
                  <th scope="col">Counter</th>
                  <th scope="col" style={{ textAlign: 'right' }}>Value</th>
                </tr>
              </thead>
              <tbody>
                {run.counter_rows.map((row) => (
                  <tr key={row.key}>
                    <td className="td-muted text-sm">{row.label}</td>
                    <td className="text-sm mono" style={{ textAlign: 'right' }}>
                      {row.value.toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="row between" style={{ borderTop: '1px solid var(--border)', marginTop: 14, paddingTop: 12 }}>
          <span className="td-strong">HDFS staging</span>
          <div className="row wrap" style={{ gap: 6 }}>
            <Button variant="ghost" size="sm" icon="cloud" onClick={onBrowseHdfs}>
              Browse HDFS
            </Button>
            <Button variant="ghost" size="sm" icon="refresh" onClick={onVerify} disabled={verifying}>
              {verifying ? 'Verifying…' : 'Verify live files'}
            </Button>
          </div>
        </div>
        {hdfs ? (
          <div className="stack" style={{ gap: 6 }}>
            <PathRow label="Base" path={hdfs.base} />
            <PathRow label="Input" path={hdfs.input} />
            <PathRow label="Input file" path={hdfs.input_file} />
            <PathRow label="Output" path={hdfs.output} />
          </div>
        ) : (
          <p className="subtle text-sm" style={{ margin: '8px 0 0' }}>
            No HDFS paths were recorded because this run did not execute on the cluster.
          </p>
        )}

        {detail.hdfs_live && (
          <div style={{ marginTop: 12 }}>
            {detail.hdfs_live.available ? (
              <div className="table-wrap" style={{ border: 'none' }}>
                <table className="tbl">
                  <caption className="sr-only">Live HDFS verification of this run's paths</caption>
                  <thead>
                    <tr>
                      <th scope="col">Live HDFS path</th>
                      <th scope="col">Type</th>
                      <th scope="col">Replication</th>
                      <th scope="col" style={{ textAlign: 'right' }}>Size</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.hdfs_live.entries.map((entry) => (
                      <tr key={entry.path}>
                        <td className="mono text-sm">{entry.path}</td>
                        <td className="td-muted text-sm">{entry.type}</td>
                        <td className="td-muted text-sm">{entry.replication ?? '—'}</td>
                        <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                          {entry.type === 'file' ? formatBytes(entry.size_bytes) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="callout warn">
                <Icon name="alert" size={17} />
                <div>
                  <strong>Live HDFS check failed</strong>
                  <p>{detail.hdfs_live.detail}</p>
                </div>
              </div>
            )}
          </div>
        )}

        <div className="row between" style={{ borderTop: '1px solid var(--border)', marginTop: 14, paddingTop: 12 }}>
          <span className="td-strong">Output</span>
          <Pill tone={run.output.exists ? 'success' : 'danger'}>
            {run.output.exists ? 'file present' : 'file missing'}
          </Pill>
        </div>
        <div className="row wrap" style={{ gap: 6, marginTop: 8 }}>
          <Pill tone="muted">{run.output.name ?? 'no file recorded'}</Pill>
          <Pill tone="muted">{formatBytes(run.output.size_bytes)}</Pill>
          <Pill tone="muted">{formatNumber(run.output.rows)} rows</Pill>
          {run.output.quality_after?.quality_score != null && (
            <Pill tone="success">quality {Number(run.output.quality_after.quality_score).toFixed(1)}</Pill>
          )}
          {run.output.exists && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => downloadFile(api.jobOutputUrl(run.job_id), 'cleaned.csv')}
            >
              <Icon name="download" size={14} /> Download
            </button>
          )}
        </div>

        {detail.logs.length > 0 && (
          <>
            <div className="row between" style={{ borderTop: '1px solid var(--border)', marginTop: 14, paddingTop: 12 }}>
              <span className="td-strong">Recent cluster log</span>
              <span className="subtle text-sm">{detail.logs.length} lines</span>
            </div>
            <pre
              className="mono text-sm"
              style={{
                margin: '8px 0 0',
                padding: 12,
                maxHeight: 220,
                overflow: 'auto',
                background: 'var(--surface-2)',
                borderRadius: 10,
                whiteSpace: 'pre-wrap',
              }}
            >
              {detail.logs.join('\n')}
            </pre>
          </>
        )}
      </Card>
    </Reveal>
  );
}

function PathRow({ label, path }: { label: string; path: string }) {
  return (
    <div className="row" style={{ gap: 10 }}>
      <span className="subtle text-sm" style={{ width: 82, flexShrink: 0 }}>
        {label}
      </span>
      <span className="mono text-sm truncate" title={path}>
        {path}
      </span>
    </div>
  );
}

function Meta({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <div className="subtle" style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
        {label}
      </div>
      <div className={`td-strong text-sm ${mono ? 'mono' : ''}`} style={{ marginTop: 2 }}>
        {value}
      </div>
    </div>
  );
}
