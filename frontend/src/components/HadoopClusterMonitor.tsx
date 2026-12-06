import { useCallback, useEffect, useState } from 'react';
import { api, type SystemStatus } from '../services/api';
import { useApp } from '../context/AppContext';
import { Card, CardHead, Button, Pill, Skeleton, type PillTone } from '../components/ui';
import { Icon, type IconName } from '../components/Icons';

type ComponentState = {
  label: string;
  icon: IconName;
  available: boolean;
  detail: string;
  hint?: string;
};

function tone(available: boolean): PillTone {
  return available ? 'success' : 'danger';
}

export function HadoopClusterMonitor() {
  const { toast } = useApp();
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    async (refresh = false) => {
      if (refresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      try {
        const data = await api.getSystemStatus(refresh);
        setStatus(data);
        if (refresh) toast('Cluster status refreshed', 'success');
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

  const available = status?.hadoop_available ?? false;
  const mode = status?.execution_mode ?? status?.config?.execution_mode ?? 'local';

  const components: ComponentState[] = status
    ? [
        {
          label: 'Java runtime',
          icon: 'cpu',
          available: status.java?.available ?? false,
          detail: status.java?.version ?? 'No Java runtime detected',
          hint: 'Hadoop requires Java 8 or newer.',
        },
        {
          label: 'Hadoop client',
          icon: 'server',
          available: status.hadoop?.available ?? false,
          detail: status.hadoop?.version ?? 'hadoop binary not found',
          hint: 'Install Hadoop or set WSL_HADOOP_HOME.',
        },
        {
          label: 'Streaming JAR',
          icon: 'file',
          available: status.streaming_jar?.available ?? false,
          detail: status.streaming_jar?.path ?? 'hadoop-streaming-*.jar not found',
          hint: 'Located under share/hadoop/tools/lib.',
        },
        {
          label: 'HDFS NameNode',
          icon: 'database',
          available: status.hdfs?.available ?? false,
          detail: status.hdfs?.detail ?? 'Not reachable',
          hint: `Expected at ${status.config?.hdfs_namenode_address ?? 'localhost:9870'}.`,
        },
        {
          label: 'YARN ResourceManager',
          icon: 'layers',
          available: status.yarn?.available ?? false,
          detail: status.yarn?.detail ?? 'Not reachable',
          hint: `Expected at ${status.config?.yarn_rm_address ?? 'localhost:8088'}.`,
        },
      ]
    : [];

  const wsl = status?.wsl;
  const storage = status?.storage;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="server" size={14} /> System
          </span>
          <h1>Hadoop</h1>
          <p className="sub">
            Live health of the Hadoop components RailGuard probes through {mode === 'wsl' ? 'WSL2' : 'the local host'}.
          </p>
        </div>
        <Button variant="ghost" icon="refresh" onClick={() => load(true)} disabled={refreshing || loading}>
          {refreshing ? 'Refreshing…' : 'Refresh'}
        </Button>
      </div>

      {loading ? (
        <Card>
          <Skeleton lines={8} />
        </Card>
      ) : error ? (
        <Card>
          <CardHead icon="alert" title="Could not read cluster status" sub={error} />
          <Button variant="ghost" icon="refresh" onClick={() => load(true)}>
            Try again
          </Button>
        </Card>
      ) : (
        <>
          <div className={`callout ${available ? 'ok' : 'warn'} mb-3`}>
            <Icon name={available ? 'shield' : 'info'} size={18} />
            <div>
              <strong>{available ? 'Hadoop cluster available' : 'Hadoop cluster unavailable'}</strong>
              <p className="text-sm">
                {status?.hadoop_detail ||
                  (available
                    ? 'Jobs can run on the cluster.'
                    : 'Jobs run on the local pandas pipeline instead.')}
              </p>
            </div>
            <Pill tone={tone(available)}>{available ? 'online' : 'fallback'}</Pill>
          </div>

          <Card style={{ marginBottom: 18 }}>
            <CardHead
              icon="cloud"
              title="Cluster topology"
              sub="Every component RailGuard probes, with its live state"
            />
            <div className="topo">
              {components.map((component) => (
                <div
                  key={component.label}
                  className={`topo-node ${component.available ? 'up' : 'down'}`}
                >
                  <span className="tn-ico">
                    <Icon name={component.icon} size={17} />
                  </span>
                  <div>
                    <div className="tn-name">{component.label}</div>
                    <div className="tn-status">{component.available ? 'Available' : 'Unavailable'}</div>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <div className="grid grid-2 mb-3">
            {components.map((component) => (
              <div key={component.label} className="card component-row">
                <span className="component-ico">
                  <Icon name={component.icon} size={18} />
                </span>
                <div className="grow" style={{ minWidth: 0 }}>
                  <div className="row between" style={{ gap: 10 }}>
                    <span className="td-strong text-sm">{component.label}</span>
                    <Pill tone={tone(component.available)}>
                      {component.available ? 'available' : 'missing'}
                    </Pill>
                  </div>
                  <div className="component-detail mono">{component.detail}</div>
                  {!component.available && component.hint && (
                    <div className="subtle text-sm mt-1">{component.hint}</div>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-2">
            <Card>
              <CardHead
                icon="settings"
                title="Execution environment"
                sub={mode === 'wsl' ? 'Commands run inside WSL2' : 'Commands run on this host'}
              />
              <div className="stack" style={{ gap: 10 }}>
                <div className="row between">
                  <span className="subtle text-sm">Mode</span>
                  <Pill tone={mode === 'hadoop' || mode === 'wsl' ? 'info' : 'muted'}>{mode}</Pill>
                </div>
                <div className="row between">
                  <span className="subtle text-sm">Integration enabled</span>
                  <span className="text-sm td-strong">
                    {status?.config?.hadoop_integration_enabled ? 'Yes' : 'No'}
                  </span>
                </div>
                {wsl && (
                  <>
                    <div className="row between">
                      <span className="subtle text-sm">WSL status</span>
                      <Pill tone={tone(wsl.available)}>{wsl.available ? 'reachable' : 'unreachable'}</Pill>
                    </div>
                    <div className="row between">
                      <span className="subtle text-sm">Distro / user</span>
                      <span className="text-sm td-strong">
                        {wsl.distro ?? '—'} / {wsl.user ?? '—'}
                      </span>
                    </div>
                    <div className="row between">
                      <span className="subtle text-sm">HADOOP_HOME</span>
                      <span className="text-sm mono truncate" style={{ maxWidth: 260 }}>
                        {wsl.hadoop_home ?? '—'}
                      </span>
                    </div>
                  </>
                )}
                {!wsl && (
                  <div className="row between">
                    <span className="subtle text-sm">HADOOP_HOME</span>
                    <span className="text-sm mono truncate" style={{ maxWidth: 260 }}>
                      {status?.config?.hadoop_home ?? '—'}
                    </span>
                  </div>
                )}
              </div>
              {wsl?.warnings && wsl.warnings.length > 0 && (
                <div className="stack mt-3" style={{ gap: 6 }}>
                  {wsl.warnings.map((warning) => (
                    <div key={warning} className="subtle text-sm">
                      • {warning}
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card>
              <CardHead icon="database" title="Storage" sub="Bytes currently held on disk" />
              <div className="stack" style={{ gap: 10 }}>
                {[
                  { label: 'Raw uploads', value: storage?.raw },
                  { label: 'Processed', value: storage?.processed },
                  { label: 'Quarantine', value: storage?.quarantine },
                  { label: 'Reports', value: storage?.reports },
                ].map((row) => (
                  <div key={row.label} className="row between">
                    <span className="subtle text-sm">{row.label}</span>
                    <span className="text-sm td-strong">{formatBytes(row.value ?? 0)}</span>
                  </div>
                ))}
                <div className="row between" style={{ borderTop: '1px solid var(--border)', paddingTop: 10 }}>
                  <span className="text-sm td-strong">Total</span>
                  <span className="text-sm td-strong">{storage?.total_human ?? formatBytes(0)}</span>
                </div>
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

function formatBytes(bytes: number): string {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value < 10 && unit > 0 ? 1 : 0)} ${units[unit]}`;
}
