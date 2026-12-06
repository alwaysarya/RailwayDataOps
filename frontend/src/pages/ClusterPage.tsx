import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  api,
  type ClusterApplication,
  type ClusterApplications,
  type ClusterMeta,
  type ClusterNodes,
  type ClusterOverview,
} from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon } from '../components/Icons';
import {
  Button,
  Card,
  CardHead,
  EmptyState,
  Pill,
  Skeleton,
  type PillTone,
} from '../components/ui';
import { formatDateTime, timeAgo } from '../utils/format';

function formatBytes(bytes: number | null | undefined): string {
  if (bytes == null) return '—';
  if (bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return unit === 0 ? `${Math.round(value)} ${units[unit]}` : `${value.toFixed(1)} ${units[unit]}`;
}

function formatCount(value: number | null | undefined): string {
  return value == null ? '—' : value.toLocaleString();
}

function formatPercent(value: number | null | undefined): string {
  return value == null ? '—' : `${value.toFixed(value % 1 === 0 ? 0 : 2)}%`;
}

function clampPercent(value: number | null | undefined): number {
  if (value == null || Number.isNaN(value)) return 0;
  return Math.min(100, Math.max(0, value));
}

function availabilityTone(available: boolean): PillTone {
  return available ? 'success' : 'danger';
}

function nodeStateTone(state?: string | null): PillTone {
  switch ((state || '').toUpperCase()) {
    case 'RUNNING':
      return 'success';
    case 'UNHEALTHY':
    case 'LOST':
    case 'SHUTDOWN':
      return 'danger';
    case 'DECOMMISSIONING':
    case 'DECOMMISSIONED':
    case 'REBOOTED':
      return 'warning';
    default:
      return 'muted';
  }
}

function applicationTone(app: ClusterApplication): PillTone {
  const state = (app.state || '').toUpperCase();
  if (state === 'RUNNING') return 'running';
  if (state === 'FINISHED' && (app.final_state || '').toUpperCase() === 'SUCCEEDED') return 'success';
  if (['FAILED', 'KILLED'].includes(state) || ['FAILED', 'KILLED'].includes((app.final_state || '').toUpperCase())) {
    return 'danger';
  }
  if (['NEW', 'NEW_SAVING', 'SUBMITTED', 'ACCEPTED'].includes(state)) return 'warning';
  return 'muted';
}

function Metric({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="row between" style={{ gap: 12 }}>
      <span className="subtle text-sm">{label}</span>
      <span className={`text-sm td-strong ${mono ? 'mono' : ''}`} style={{ textAlign: 'right' }}>
        {value}
      </span>
    </div>
  );
}

export function ClusterPage() {
  const { navigate, toast } = useApp();
  const [meta, setMeta] = useState<ClusterMeta | null>(null);
  const [overview, setOverview] = useState<ClusterOverview | null>(null);
  const [nodes, setNodes] = useState<ClusterNodes | null>(null);
  const [apps, setApps] = useState<ClusterApplications | null>(null);
  const [appState, setAppState] = useState<'all' | 'active'>('all');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [appsLoading, setAppsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    async (refresh = false) => {
      if (refresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      try {
        const [metaData, overviewData] = await Promise.all([
          api.getClusterMeta(),
          api.getClusterOverview(refresh),
        ]);
        setMeta(metaData);
        setOverview(overviewData);
        const [nodesData, appsData] = await Promise.all([
          api.getClusterNodes(refresh),
          api.getClusterApplications({ limit: 25, state: 'all', refresh }),
        ]);
        setNodes(nodesData);
        setApps(appsData);
        setAppState('all');
        if (refresh) toast('Cluster telemetry refreshed', 'success');
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [toast],
  );

  useEffect(() => {
    load(false);
  }, [load]);

  const changeAppState = useCallback(
    async (state: 'all' | 'active') => {
      if (state === appState) return;
      setAppState(state);
      setAppsLoading(true);
      try {
        setApps(await api.getClusterApplications({ limit: 25, state }));
      } catch (err) {
        toast((err as Error).message, 'error');
      } finally {
        setAppsLoading(false);
      }
    },
    [appState, toast],
  );

  const hdfs = overview?.hdfs;
  const yarn = overview?.yarn;
  const available = overview?.available ?? false;
  const displayApps = useMemo(
    () => apps?.applications ?? yarn?.applications ?? [],
    [apps, yarn],
  );
  const applicationCounts = apps?.counts ?? yarn?.application_counts;

  if (loading && !overview) {
    return (
      <div className="page">
        <div className="page-head">
          <div>
            <span className="eyebrow">
              <Icon name="activity" size={14} /> System
            </span>
            <h1>Cluster Monitor</h1>
            <p className="sub">Reading live HDFS and YARN telemetry from the cluster…</p>
          </div>
        </div>
        <Card>
          <Skeleton lines={10} />
        </Card>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="activity" size={14} /> System
          </span>
          <h1>Cluster Monitor</h1>
          <p className="sub">
            Live, read-only telemetry for HDFS and YARN — capacity, DataNodes, NodeManagers,
            scheduler state and applications, straight from the cluster.
          </p>
        </div>
        <div className="row wrap" style={{ gap: 10 }}>
          <Button variant="ghost" icon="git-branch" onClick={() => navigate('distributed')}>
            Distributed runs
          </Button>
          <Button
            variant="ghost"
            icon="refresh"
            onClick={() => load(true)}
            disabled={refreshing || loading}
          >
            {refreshing ? 'Refreshing…' : 'Refresh'}
          </Button>
        </div>
      </div>

      {error && (
        <div className="callout warn" style={{ marginBottom: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not read cluster telemetry</strong>
            <p>{error}</p>
          </div>
        </div>
      )}

      {overview && (
        <>
          <div className={`callout ${available ? 'ok' : 'warn'} mb-3`}>
            <Icon name={available ? 'shield' : 'alert'} size={18} />
            <div>
              <strong>{available ? 'Hadoop cluster reachable' : 'Hadoop cluster unavailable'}</strong>
              <p>{overview.detail}</p>
              <p className="subtle text-sm">
                {overview.execution_mode === 'wsl' ? 'WSL2' : 'native'} mode · checked{' '}
                {timeAgo(overview.checked_at)} · cached {overview.cache_ttl_seconds}s
              </p>
            </div>
            <Pill tone={availabilityTone(available)}>{available ? 'online' : 'offline'}</Pill>
          </div>

          {overview.warnings.length > 0 && (
            <div className="stack mb-3" style={{ gap: 8 }}>
              {overview.warnings.map((warning) => (
                <div
                  key={warning.code}
                  className={`callout ${warning.level === 'danger' ? 'warn' : ''}`}
                  style={warning.level === 'danger' ? { borderColor: 'var(--danger)' } : undefined}
                >
                  <Icon name={warning.level === 'danger' ? 'x-circle' : 'alert'} size={18} />
                  <div>
                    <strong>{warning.level === 'danger' ? 'Cluster alert' : 'Cluster warning'}</strong>
                    <p>{warning.message}</p>
                  </div>
                  <Pill tone={warning.level === 'danger' ? 'danger' : 'warning'}>
                    {warning.level}
                  </Pill>
                </div>
              ))}
            </div>
          )}

          <Reveal>
            <div className="grid grid-kpi">
              <div className="card kpi hover">
                <div className="kpi-top">
                  <span className="kpi-label">Cluster</span>
                  <span
                    className="kpi-ico"
                    style={{ color: available ? 'var(--success)' : 'var(--danger)' }}
                  >
                    <Icon name="server" size={19} />
                  </span>
                </div>
                <div
                  className="kpi-value"
                  style={{ color: available ? 'var(--success)' : 'var(--danger)' }}
                >
                  {available ? 'Online' : 'Offline'}
                </div>
                <span className="kpi-delta flat">
                  {overview.binaries.hdfs && overview.binaries.yarn
                    ? 'hdfs + yarn clients found'
                    : 'client binaries missing'}
                </span>
              </div>

              <div className="card kpi hover">
                <div className="kpi-top">
                  <span className="kpi-label">HDFS capacity</span>
                  <span className="kpi-ico" style={{ color: 'var(--info)' }}>
                    <Icon name="database" size={19} />
                  </span>
                </div>
                <div className="kpi-value">{formatBytes(hdfs?.capacity_bytes)}</div>
                <span className="kpi-delta flat">
                  {formatBytes(hdfs?.remaining_bytes)} free · {formatPercent(hdfs?.used_percent)} used
                </span>
              </div>

              <div className="card kpi hover">
                <div className="kpi-top">
                  <span className="kpi-label">DataNodes</span>
                  <span className="kpi-ico" style={{ color: 'var(--accent)' }}>
                    <Icon name="cpu" size={19} />
                  </span>
                </div>
                <div className="kpi-value">{formatCount(hdfs?.live_count)}</div>
                <span className="kpi-delta flat">
                  {formatCount(hdfs?.dead_count)} dead · safe mode {hdfs?.safe_mode ?? 'unknown'}
                </span>
              </div>

              <div className="card kpi hover">
                <div className="kpi-top">
                  <span className="kpi-label">NodeManagers</span>
                  <span className="kpi-ico" style={{ color: 'var(--warning)' }}>
                    <Icon name="layers" size={19} />
                  </span>
                </div>
                <div className="kpi-value">
                  {formatCount(yarn?.running_nodes)}
                  <span className="subtle" style={{ fontSize: 16 }}>
                    {' '}
                    / {formatCount(yarn?.total_nodes)}
                  </span>
                </div>
                <span className="kpi-delta flat">
                  {formatCount(yarn?.unhealthy_nodes)} unhealthy ·{' '}
                  {formatCount(applicationCounts?.running)} apps running
                </span>
              </div>
            </div>
          </Reveal>

          <div className="grid grid-main" style={{ marginTop: 18 }}>
            <Reveal delay={40}>
              <Card>
                <CardHead
                  icon="database"
                  title="HDFS storage"
                  sub={hdfs?.detail ?? 'NameNode capacity and block health'}
                  action={
                    <Pill tone={hdfs?.available ? availabilityTone(hdfs.safe_mode !== 'ON') : 'danger'}>
                      {hdfs?.available
                        ? hdfs.safe_mode === 'ON'
                          ? 'safe mode ON'
                          : 'writable'
                        : 'unavailable'}
                    </Pill>
                  }
                />
                {!hdfs?.available ? (
                  <div className="callout warn">
                    <Icon name="alert" size={18} />
                    <div>
                      <strong>HDFS is not reachable</strong>
                      <p>{hdfs?.detail ?? 'No HDFS report was returned.'}</p>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="stack" style={{ gap: 10 }}>
                      <Metric label="Configured capacity" value={formatBytes(hdfs.capacity_bytes)} />
                      <Metric label="Present capacity" value={formatBytes(hdfs.present_capacity_bytes)} />
                      <Metric label="DFS used" value={formatBytes(hdfs.used_bytes)} />
                      <Metric label="DFS remaining" value={formatBytes(hdfs.remaining_bytes)} />
                      <Metric label="DFS used %" value={formatPercent(hdfs.used_percent)} />
                      <Metric
                        label="Block health"
                        value={`${formatCount(hdfs.blocks.under_replicated)} under-replicated · ${formatCount(
                          hdfs.blocks.corrupt_replicas,
                        )} corrupt · ${formatCount(hdfs.blocks.missing)} missing`}
                      />
                      <Metric
                        label="Pending deletion"
                        value={formatCount(hdfs.blocks.pending_deletion)}
                      />
                    </div>

                    <div style={{ marginTop: 16 }}>
                      <div className="row between" style={{ marginBottom: 6 }}>
                        <span className="subtle text-sm">Free capacity</span>
                        <span className="text-sm td-strong">
                          {formatPercent(hdfs.remaining_percent)}
                        </span>
                      </div>
                      <div className="progress">
                        <div
                          className="bar"
                          style={{ width: `${clampPercent(hdfs.remaining_percent)}%` }}
                        />
                      </div>
                    </div>

                    {hdfs.safe_mode_detail && (
                      <p className="subtle text-sm" style={{ marginTop: 12 }}>
                        Safe-mode probe: {hdfs.safe_mode_detail}
                      </p>
                    )}
                  </>
                )}
              </Card>
            </Reveal>

            <Reveal delay={80}>
              <Card>
                <CardHead
                  icon="layers"
                  title="YARN scheduler"
                  sub={yarn?.detail ?? 'ResourceManager queue and capacity'}
                  action={
                    <Pill tone={yarn?.available ? 'success' : 'danger'}>
                      {yarn?.available ? 'reachable' : 'unavailable'}
                    </Pill>
                  }
                />
                {!yarn?.available ? (
                  <div className="callout warn">
                    <Icon name="alert" size={18} />
                    <div>
                      <strong>YARN is not reachable</strong>
                      <p>{yarn?.detail ?? 'No ResourceManager response.'}</p>
                    </div>
                  </div>
                ) : (
                  <div className="stack" style={{ gap: 10 }}>
                    <Metric label="Queue" value={yarn.queue?.name ?? '—'} mono />
                    <Metric label="Queue path" value={yarn.queue?.path ?? '—'} mono />
                    <Metric label="Scheduler" value={yarn.queue?.scheduler ?? '—'} />
                    <Metric label="Queue state" value={yarn.queue?.state ?? '—'} />
                    <Metric
                      label="Capacity"
                      value={formatPercent(yarn.queue?.capacity_percent)}
                    />
                    <Metric
                      label="Current capacity"
                      value={formatPercent(yarn.queue?.current_capacity_percent)}
                    />
                    <Metric
                      label="Maximum capacity"
                      value={formatPercent(yarn.queue?.maximum_capacity_percent)}
                    />
                    <Metric label="Preemption" value={yarn.queue?.preemption ?? '—'} />
                    <Metric
                      label="Applications"
                      value={`${formatCount(applicationCounts?.active)} active · ${formatCount(
                        applicationCounts?.finished,
                      )} finished`}
                    />
                  </div>
                )}
              </Card>
            </Reveal>
          </div>

          <Reveal delay={60}>
            <Card style={{ marginTop: 18 }}>
              <CardHead
                icon="server"
                title="DataNodes"
                sub="Live DataNode inventory from the NameNode"
                action={
                  <Pill tone={hdfs?.live_count ? 'success' : 'warning'}>
                    {formatCount(hdfs?.live_count)} live / {formatCount(hdfs?.dead_count)} dead
                  </Pill>
                }
              />
              {!nodes?.hdfs.datanodes.length ? (
                <EmptyState
                  icon="database"
                  title="No DataNodes reported"
                  message="The NameNode did not return any DataNode entries, or HDFS is unavailable."
                />
              ) : (
                <div className="table-wrap" style={{ border: 'none' }}>
                  <table className="tbl">
                    <caption className="sr-only">HDFS DataNodes with live capacity and block counts</caption>
                    <thead>
                      <tr>
                        <th scope="col">DataNode</th>
                        <th scope="col">Hostname</th>
                        <th scope="col">Status</th>
                        <th scope="col" style={{ textAlign: 'right' }}>Capacity</th>
                        <th scope="col" style={{ textAlign: 'right' }}>Used</th>
                        <th scope="col" style={{ textAlign: 'right' }}>Remaining</th>
                        <th scope="col" style={{ textAlign: 'right' }}>Used %</th>
                        <th scope="col" style={{ textAlign: 'right' }}>Blocks</th>
                        <th scope="col">Last contact</th>
                      </tr>
                    </thead>
                    <tbody>
                      {nodes.hdfs.datanodes.map((node) => (
                        <tr key={node.name ?? node.hostname ?? 'datanode'}>
                          <td className="text-sm mono">{node.name ?? '—'}</td>
                          <td className="td-muted text-sm">{node.hostname ?? '—'}</td>
                          <td>
                            <Pill
                              tone={
                                (node.decommission_status || '').toLowerCase() === 'normal'
                                  ? 'success'
                                  : 'warning'
                              }
                            >
                              {node.decommission_status ?? 'unknown'}
                            </Pill>
                          </td>
                          <td className="text-sm" style={{ textAlign: 'right' }}>
                            {formatBytes(node.capacity_bytes)}
                          </td>
                          <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                            {formatBytes(node.used_bytes)}
                          </td>
                          <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                            {formatBytes(node.remaining_bytes)}
                          </td>
                          <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                            {formatPercent(node.used_percent)}
                          </td>
                          <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                            {formatCount(node.blocks)}
                          </td>
                          <td className="td-muted text-sm">{node.last_contact ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </Reveal>

          <Reveal delay={70}>
            <Card style={{ marginTop: 18 }}>
              <CardHead
                icon="cpu"
                title="NodeManagers"
                sub="ResourceManager view of containers and available resources"
                action={
                  <Pill tone={yarn?.running_nodes ? 'success' : 'warning'}>
                    {formatCount(yarn?.running_nodes)} running
                  </Pill>
                }
              />
              {!nodes?.yarn.nodes.length ? (
                <EmptyState
                  icon="server"
                  title="No NodeManagers reported"
                  message="The ResourceManager did not return any NodeManager entries, or YARN is unavailable."
                />
              ) : (
                <div className="table-wrap" style={{ border: 'none' }}>
                  <table className="tbl">
                    <caption className="sr-only">YARN NodeManagers with state and resource allocation</caption>
                    <thead>
                      <tr>
                        <th scope="col">NodeManager</th>
                        <th scope="col">State</th>
                        <th scope="col">HTTP address</th>
                        <th scope="col" style={{ textAlign: 'right' }}>Containers</th>
                        <th scope="col" style={{ textAlign: 'right' }}>Memory (alloc / total)</th>
                        <th scope="col" style={{ textAlign: 'right' }}>vCores (alloc / total)</th>
                        <th scope="col">Labels</th>
                      </tr>
                    </thead>
                    <tbody>
                      {nodes.yarn.nodes.map((node) => (
                        <tr key={node.id}>
                          <td className="text-sm mono">{node.id}</td>
                          <td>
                            <Pill tone={nodeStateTone(node.state)}>{node.state}</Pill>
                          </td>
                          <td className="td-muted text-sm mono">{node.http_address}</td>
                          <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                            {formatCount(node.containers)}
                          </td>
                          <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                            {formatCount(node.memory_allocated_mb)} /{' '}
                            {formatCount(node.memory_configured_mb)} MB
                          </td>
                          <td className="td-muted text-sm" style={{ textAlign: 'right' }}>
                            {formatCount(node.vcores_allocated)} /{' '}
                            {formatCount(node.vcores_configured)}
                          </td>
                          <td className="td-muted text-sm">{node.labels ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </Reveal>

          <Reveal delay={80}>
            <Card style={{ marginTop: 18 }}>
              <CardHead
                icon="activity"
                title="YARN applications"
                sub="Live application list from the ResourceManager"
                action={
                  <div className="row" style={{ gap: 6 }}>
                    {(['all', 'active'] as const).map((state) => (
                      <Button
                        key={state}
                        size="sm"
                        variant={appState === state ? 'primary' : 'ghost'}
                        onClick={() => changeAppState(state)}
                        disabled={appsLoading}
                      >
                        {state === 'all' ? 'All' : 'Active'}
                      </Button>
                    ))}
                  </div>
                }
              />
              {yarn?.application_detail && (
                <p className="subtle text-sm" style={{ marginBottom: 10 }}>
                  {yarn.application_detail}
                </p>
              )}
              {appsLoading ? (
                <Skeleton lines={4} />
              ) : displayApps.length === 0 ? (
                <EmptyState
                  icon="layers"
                  title={appState === 'active' ? 'No active applications' : 'No applications reported'}
                  message={
                    appState === 'active'
                      ? 'The ResourceManager currently has no running or queued applications.'
                      : 'The ResourceManager did not return any applications, or YARN is unavailable.'
                  }
                />
              ) : (
                <>
                  <div className="row wrap" style={{ gap: 6, marginBottom: 12 }}>
                    <Pill tone="muted">{formatCount(applicationCounts?.total)} total</Pill>
                    <Pill tone="success">{formatCount(applicationCounts?.finished)} finished</Pill>
                    <Pill tone="running">{formatCount(applicationCounts?.running)} running</Pill>
                    <Pill tone="warning">{formatCount(applicationCounts?.accepted)} accepted</Pill>
                    <Pill tone="danger">
                      {formatCount((applicationCounts?.failed ?? 0) + (applicationCounts?.killed ?? 0))}{' '}
                      failed / killed
                    </Pill>
                  </div>
                  <div className="table-wrap" style={{ border: 'none' }}>
                    <table className="tbl">
                      <caption className="sr-only">YARN applications with state, progress and tracking URL</caption>
                      <thead>
                        <tr>
                          <th scope="col">Application</th>
                          <th scope="col">Type</th>
                          <th scope="col">User</th>
                          <th scope="col">Queue</th>
                          <th scope="col">State</th>
                          <th scope="col">Final</th>
                          <th scope="col" style={{ minWidth: 120 }}>Progress</th>
                          <th scope="col">Tracking</th>
                        </tr>
                      </thead>
                      <tbody>
                        {displayApps.map((app) => (
                          <tr key={app.id}>
                            <td style={{ maxWidth: 280 }}>
                              <div className="td-strong text-sm truncate">{app.name || app.id}</div>
                              <div className="subtle text-sm mono truncate">{app.id}</div>
                            </td>
                            <td className="td-muted text-sm">{app.type}</td>
                            <td className="td-muted text-sm">{app.user}</td>
                            <td className="td-muted text-sm">{app.queue}</td>
                            <td>
                              <Pill tone={applicationTone(app)}>{app.state}</Pill>
                            </td>
                            <td className="td-muted text-sm">{app.final_state}</td>
                            <td>
                              <div className="row" style={{ gap: 8 }}>
                                <div className="progress grow" style={{ minWidth: 60 }}>
                                  <div
                                    className="bar"
                                    style={{ width: `${clampPercent(app.progress)}%` }}
                                  />
                                </div>
                                <span className="subtle text-sm mono">
                                  {formatPercent(app.progress)}
                                </span>
                              </div>
                            </td>
                            <td>
                              {app.tracking_url ? (
                                <a
                                  className="text-sm"
                                  href={app.tracking_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  title={app.tracking_url}
                                >
                                  <span className="row" style={{ gap: 4 }}>
                                    Open <Icon name="external-link" size={13} />
                                  </span>
                                </a>
                              ) : (
                                <span className="subtle text-sm">—</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </Card>
          </Reveal>

          <Reveal delay={90}>
            <div className="grid grid-main" style={{ marginTop: 18 }}>
              <Card>
                <CardHead
                  icon="target"
                  title="Read-only probes"
                  sub="Every value above comes from these live Hadoop commands"
                  action={<Pill tone="info">read only</Pill>}
                />
                <div className="table-wrap" style={{ border: 'none' }}>
                  <table className="tbl">
                    <caption className="sr-only">Read-only Hadoop commands used to monitor the cluster</caption>
                    <thead>
                      <tr>
                        <th scope="col">Probe</th>
                        <th scope="col">Command</th>
                        <th scope="col">Purpose</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(meta?.probes ?? []).map((probe) => (
                        <tr key={probe.id}>
                          <td className="td-strong text-sm">{probe.id}</td>
                          <td className="text-sm mono">{probe.command}</td>
                          <td className="td-muted text-sm">{probe.purpose}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>

              <Card>
                <CardHead icon="shield" title="How this page stays honest" sub="No simulated metrics" />
                <div className="stack" style={{ gap: 10 }}>
                  <Metric label="Execution mode" value={overview.execution_mode} />
                  <Metric
                    label="Cache window"
                    value={`${meta?.cache_ttl_seconds ?? overview.cache_ttl_seconds}s`}
                  />
                  <Metric
                    label="Probe timeout"
                    value={`${meta?.probe_timeout_seconds ?? '—'}s`}
                  />
                  <Metric label="Last checked" value={formatDateTime(overview.checked_at)} />
                  <Metric
                    label="Client binaries"
                    value={`hadoop ${overview.binaries.hadoop ? '✓' : '✕'} · hdfs ${
                      overview.binaries.hdfs ? '✓' : '✕'
                    } · yarn ${overview.binaries.yarn ? '✓' : '✕'}`}
                  />
                </div>
                <div className="callout ok" style={{ marginTop: 14 }}>
                  <Icon name="lock" size={18} />
                  <div>
                    <strong>Write commands are never used</strong>
                    <p>
                      Monitoring only runs <span className="mono">dfsadmin -report</span>,{' '}
                      <span className="mono">node -list</span>,{' '}
                      <span className="mono">application -list</span> and{' '}
                      <span className="mono">queue -status</span>. Unreachable components are
                      reported as unavailable with a reason instead of being hidden.
                    </p>
                  </div>
                </div>
                {(meta?.notes ?? []).length > 0 && (
                  <div className="stack mt-3" style={{ gap: 6 }}>
                    {(meta?.notes ?? []).map((note) => (
                      <div key={note} className="subtle text-sm">
                        • {note}
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          </Reveal>
        </>
      )}
    </div>
  );
}
