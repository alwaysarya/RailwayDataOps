import { useCallback, useEffect, useState } from 'react';
import { api, type HealthStatus, type SystemStatus } from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon } from '../components/Icons';
import { Button, Card, CardHead, EmptyState, Pill, Skeleton } from '../components/ui';

function humanBytes(bytes: number): string {
  let size = bytes;
  for (const unit of ['B', 'KB', 'MB', 'GB', 'TB']) {
    if (size < 1024 || unit === 'TB') return `${size.toFixed(1)} ${unit}`;
    size /= 1024;
  }
  return `${bytes} B`;
}

export function SettingsPage() {
  const { theme, toggleTheme, toast } = useApp();
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [adminRequired, setAdminRequired] = useState(false);

  const load = useCallback(async (force = false) => {
    setLoading(true);
    setError(null);
    setAdminRequired(false);
    try {
      const [systemStatus, healthStatus] = await Promise.allSettled([
        api.getSystemStatus(force),
        api.healthCheck(),
      ]);
      if (systemStatus.status === 'fulfilled') {
        setStatus(systemStatus.value);
      } else {
        setStatus(null);
        const status = (systemStatus.reason as { status?: number })?.status;
        if (status === 403) {
          // Diagnostics are restricted to server-authorised administrators.
          setAdminRequired(true);
        } else {
          const message = (systemStatus.reason as Error)?.message || 'The backend did not respond.';
          setError(message);
          toast(message, 'error');
        }
      }
      setHealth(healthStatus.status === 'fulfilled' ? healthStatus.value : null);
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  const writableCount = status ? Object.values(status.directories).filter((d) => d.writable).length : 0;
  const dirCount = status ? Object.keys(status.directories).length : 0;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="settings" size={14} /> System
          </span>
          <h1>Settings</h1>
          <p className="sub">Read-only system diagnostics, storage usage and platform preferences.</p>
        </div>
        <Button variant="ghost" icon="refresh" onClick={() => load(true)} disabled={loading}>
          Refresh
        </Button>
      </div>

      {status && (
        <Reveal>
          <div className="stat-strip mb-3">
            <div className="stat-chip">
              <Pill tone={status.application.status === 'running' ? 'success' : 'warning'}>Backend</Pill>
              <span className="stat-value">{status.application.status}</span>
            </div>
            <div className="stat-chip">
              <Pill tone={health?.database === 'ok' ? 'success' : health ? 'danger' : 'muted'}>Database</Pill>
              <span className="stat-value">{health ? (health.database === 'ok' ? 'OK' : 'Error') : '—'}</span>
            </div>
            <div className="stat-chip">
              <Pill tone={status.hadoop_available ? 'success' : 'muted'}>Hadoop</Pill>
              <span className="stat-value">{status.hadoop_available ? 'On' : 'Off'}</span>
            </div>
            <div className="stat-chip">
              <Pill tone={writableCount === dirCount ? 'success' : 'warning'}>Directories</Pill>
              <span className="stat-value">
                {writableCount}/{dirCount}
              </span>
            </div>
          </div>
        </Reveal>
      )}

      {loading ? (
        <Card>
          <Skeleton lines={4} />
        </Card>
      ) : !status ? (
        <Card>
          <EmptyState
            icon={adminRequired ? 'shield' : 'server'}
            title={adminRequired ? 'Administrator access required' : 'System status unavailable'}
            message={
              adminRequired
                ? 'System diagnostics are limited to server-authorised administrators. Your other RailGuard features are unaffected.'
                : error || 'The backend did not respond.'
            }
            action={
              adminRequired ? undefined : (
                <Button variant="ghost" icon="refresh" onClick={() => load(true)}>
                  Retry
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <div className="grid grid-main">
          <Reveal>
            <div className="stack">
              <Card>
                <CardHead icon="server" title="Application" sub="Runtime information from the backend" />
                <div className="stack" style={{ gap: 12 }}>
                  <InfoRow label="Name" value={status.application.name} />
                  <InfoRow label="Version" value={health?.version ?? '—'} />
                  <InfoRow
                    label="Status"
                    value={<Pill tone={status.application.status === 'running' ? 'success' : 'warning'}>{status.application.status}</Pill>}
                  />
                  <InfoRow
                    label="Database"
                    value={
                      <Pill tone={health?.database === 'ok' ? 'success' : health ? 'danger' : 'muted'}>
                        {health ? (health.database === 'ok' ? 'Connected' : 'Error') : 'Not checked'}
                      </Pill>
                    }
                  />
                  <InfoRow label="Python" value={status.application.python_version} />
                  <InfoRow label="Platform" value={<span className="text-sm">{status.application.platform}</span>} />
                </div>
              </Card>

              <Card>
                <CardHead icon="cloud" title="Integrations" sub="Hadoop ecosystem availability" />
                <div className="stack" style={{ gap: 12 }}>
                  <InfoRow
                    label="Hadoop"
                    value={<Pill tone={status.hadoop_available ? 'success' : 'muted'}>{status.hadoop_available ? 'Available' : 'Not available'}</Pill>}
                  />
                  <InfoRow
                    label="HDFS"
                    value={<Pill tone={status.hdfs?.available ? 'success' : 'muted'}>{status.hdfs?.available ? 'Available' : 'Not available'}</Pill>}
                  />
                  <InfoRow
                    label="YARN"
                    value={<Pill tone={status.yarn?.available ? 'success' : 'muted'}>{status.yarn?.available ? 'Available' : 'Not available'}</Pill>}
                  />
                  <InfoRow
                    label="Java"
                    value={<Pill tone={status.java?.available ? 'success' : 'muted'}>{status.java?.available ? 'Available' : 'Not available'}</Pill>}
                  />
                  <InfoRow
                    label="Streaming JAR"
                    value={<Pill tone={status.streaming_jar?.available ? 'success' : 'muted'}>{status.streaming_jar?.available ? 'Found' : 'Missing'}</Pill>}
                  />
                  {!status.hadoop_available && status.hadoop_detail ? (
                    <div className="subtle text-sm" style={{ wordBreak: 'break-word' }}>
                      {status.hadoop_detail}
                    </div>
                  ) : null}
                </div>
              </Card>

              <Card>
                <CardHead icon="cpu" title="Configuration" sub="Active backend settings" />
                <div className="stack" style={{ gap: 12 }}>
                  <InfoRow label="Hadoop integration" value={status.config.hadoop_integration_enabled ? 'Enabled' : 'Disabled'} />
                  <InfoRow label="Execution mode" value={<span className="mono text-sm">{status.config.execution_mode ?? '—'}</span>} />
                  <InfoRow label="Hadoop home" value={<span className="mono text-sm">{status.config.hadoop_home}</span>} />
                  {status.config.execution_mode === 'wsl' ? (
                    <>
                      <InfoRow label="WSL distro" value={<span className="mono text-sm">{status.config.wsl_distro}</span>} />
                      <InfoRow label="WSL user" value={<span className="mono text-sm">{status.config.wsl_user}</span>} />
                      <InfoRow label="WSL Hadoop home" value={<span className="mono text-sm">{status.config.wsl_hadoop_home}</span>} />
                      <InfoRow label="WSL Java home" value={<span className="mono text-sm">{status.config.wsl_java_home}</span>} />
                      <InfoRow label="WSL config dir" value={<span className="mono text-sm">{status.config.wsl_conf_dir}</span>} />
                    </>
                  ) : null}
                  <InfoRow label="YARN RM" value={<span className="mono text-sm">{status.config.yarn_rm_address}</span>} />
                  <InfoRow label="HDFS namenode" value={<span className="mono text-sm">{status.config.hdfs_namenode_address}</span>} />
                  <InfoRow label="Max upload" value={`${status.config.max_upload_mb} MB`} />
                </div>
              </Card>
            </div>
          </Reveal>

          <Reveal delay={120}>
            <div className="stack">
              <Card>
                <CardHead icon="database" title="Storage" sub="Real artifact directory usage" />
                <div className="stack" style={{ gap: 12 }}>
                  <InfoRow label="Raw uploads" value={humanBytes(status.storage.raw)} />
                  <InfoRow label="Processed" value={humanBytes(status.storage.processed)} />
                  <InfoRow label="Quarantine" value={humanBytes(status.storage.quarantine)} />
                  <InfoRow label="Reports" value={humanBytes(status.storage.reports)} />
                  <div className="row between" style={{ borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                    <span className="td-strong">Total</span>
                    <span className="td-strong">{status.storage.total_human}</span>
                  </div>
                </div>
              </Card>

              <Card>
                <CardHead icon="shield" title="Directories" sub="Writability checks" />
                <div className="stack" style={{ gap: 12 }}>
                  {Object.entries(status.directories).map(([name, dir]) => (
                    <div key={name} className="row between">
                      <div>
                        <div className="td-strong text-sm" style={{ textTransform: 'capitalize' }}>
                          {name}
                        </div>
                        <div className="subtle text-sm mono" style={{ wordBreak: 'break-all' }}>
                          {dir.path}
                        </div>
                      </div>
                      <Pill tone={dir.writable ? 'success' : dir.exists ? 'warning' : 'danger'}>
                        {dir.writable ? 'Writable' : dir.exists ? 'Read-only' : 'Missing'}
                      </Pill>
                    </div>
                  ))}
                </div>
              </Card>

              <Card>
                <CardHead icon="sun" title="Appearance" sub="Personalise your workspace" />
                <div className="row between" style={{ padding: '8px 0' }}>
                  <div className="row" style={{ gap: 14 }}>
                    <span className="card-ico">
                      <Icon name={theme === 'dark' ? 'moon' : 'sun'} size={18} />
                    </span>
                    <div>
                      <div className="td-strong">Theme</div>
                      <div className="td-muted">Currently using {theme} mode</div>
                    </div>
                  </div>
                  <Button variant="ghost" icon={theme === 'dark' ? 'sun' : 'moon'} onClick={toggleTheme}>
                    Switch to {theme === 'dark' ? 'light' : 'dark'}
                  </Button>
                </div>
              </Card>
            </div>
          </Reveal>
        </div>
      )}
    </div>
  );
}

function InfoRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="kv">
      <span className="k">{label}</span>
      <span className="v">{value}</span>
    </div>
  );
}