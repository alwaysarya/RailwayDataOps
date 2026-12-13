import { useCallback, useEffect, useState } from 'react';
import { api, type HealthStatus, type SystemStatus } from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon, type IconName } from '../components/Icons';
import { Button, Card, CardHead, EmptyState, Pill, Skeleton } from '../components/ui';
import { VisualBand } from '../components/Visual';

interface Capability {
  label: string;
  icon: IconName;
  state: 'available' | 'unavailable' | 'not-configured';
  detail: string;
}

function capability(
  label: string,
  icon: IconName,
  available: boolean,
  detail: string,
  configured = true,
): Capability {
  if (!configured) return { label, icon, state: 'not-configured', detail };
  return { label, icon, state: available ? 'available' : 'unavailable', detail };
}

const TECH_STACK: Array<{ group: string; items: string[] }> = [
  { group: 'Frontend', items: ['React 19', 'TypeScript', 'Vite', 'Custom SVG charts'] },
  { group: 'Backend', items: ['Python', 'Flask', 'pandas', 'SQLite / PostgreSQL'] },
  { group: 'Processing', items: ['Local pandas pipeline', 'Hadoop Streaming MapReduce (optional)'] },
  { group: 'Reporting', items: ['JSON', 'CSV', 'PDF (reportlab)'] },
];

export function AboutPage() {
  const { navigate } = useApp();
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [systemResult, healthResult] = await Promise.allSettled([
      api.getSystemStatus(),
      api.healthCheck(),
    ]);
    setStatus(systemResult.status === 'fulfilled' ? systemResult.value : null);
    setHealth(healthResult.status === 'fulfilled' ? healthResult.value : null);
    if (healthResult.status === 'rejected') {
      setError((healthResult.reason as Error)?.message || 'The backend did not respond.');
    } else if (systemResult.status === 'rejected') {
      // Diagnostics are admin-only; an ordinary account still sees the public
      // health information instead of a broken page.
      const status = (systemResult.reason as { status?: number })?.status;
      setError(
        status === 403
          ? 'Runtime diagnostics require an administrator account.'
          : (systemResult.reason as Error)?.message || 'Runtime diagnostics are unavailable.',
      );
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const hadoopConfigured = Boolean(status && status.config.hadoop_home && status.config.hadoop_home !== '(not set)');
  const capabilities: Capability[] = status
    ? [
        capability('Local processing', 'cpu', true, 'Python / pandas pipeline is always available.'),
        capability('Hadoop', 'cloud', status.hadoop_available, hadoopConfigured ? 'Hadoop runtime detected.' : 'HADOOP_HOME is not configured.', hadoopConfigured),
        capability('HDFS', 'database', status.hdfs?.available ?? false, 'Distributed storage client reachable.', hadoopConfigured),
        capability('YARN', 'server', status.yarn?.available ?? false, 'Resource manager reachable.', hadoopConfigured),
        capability('Java', 'zap', status.java?.available ?? false, status.java?.version || 'Java runtime detected.'),
        capability('Streaming JAR', 'file', status.streaming_jar?.available ?? false, 'Hadoop Streaming jar located.'),
      ]
    : [];

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="info" size={14} /> System
          </span>
          <h1>About RailGuard</h1>
          <p className="sub">
            A railway data quality, cleaning and analytics platform with an optional Hadoop execution path.
          </p>
        </div>
        <Button variant="ghost" icon="refresh" onClick={load} disabled={loading}>
          Refresh
        </Button>
      </div>

      <Reveal>
        <VisualBand
          src="./assets/station-architecture.svg"
          kicker="Railway intelligence"
          title="Built for the data behind every journey."
          text="RailGuard turns raw railway records into trustworthy operational intelligence — profiling, cleaning and auditing every dataset while keeping the original upload intact."
          position="center 55%"
          aside={
            <div className="vb-stats">
              <div className="vb-stat">
                <span className="vs-label">Version</span>
                <span className="vs-value">v{health?.version ?? '—'}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Runtime</span>
                <span className="vs-value">{health?.status ?? '—'}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Database</span>
                <span className="vs-value">{health?.database ?? '—'}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Hadoop</span>
                <span className="vs-value">{status ? (status.hadoop_available ? 'Live' : 'Fallback') : '—'}</span>
              </div>
            </div>
          }
        />
      </Reveal>

      <Reveal>
        <Card>
          <div className="row between wrap" style={{ gap: 18 }}>
            <div className="row" style={{ gap: 16 }}>
              <span className="card-ico" style={{ width: 52, height: 52, flex: '0 0 52px' }}>
                <Icon name="train" size={26} />
              </span>
              <div>
                <div className="td-strong" style={{ fontSize: 20 }}>
                  RailGuard
                </div>
                <div className="td-muted">Railway Data Quality &amp; Cleaning System</div>
              </div>
            </div>
            <div className="row wrap" style={{ gap: 8 }}>
              <Pill tone="info">v{health?.version ?? '—'}</Pill>
              <Pill tone={health?.status === 'healthy' ? 'success' : 'warning'}>
                {health?.status ?? 'unknown'}
              </Pill>
              <Pill tone={health?.database === 'ok' ? 'success' : 'danger'}>
                DB {health?.database ?? 'unknown'}
              </Pill>
            </div>
          </div>
        </Card>
      </Reveal>

      {error && (
        <Card style={{ marginTop: 20 }}>
          <div className="row" style={{ gap: 12 }}>
            <Icon name="alert" size={20} style={{ color: 'var(--danger)' }} />
            <div className="grow">
              <div className="td-strong">Runtime information unavailable</div>
              <div className="td-muted">{error}</div>
            </div>
            <Button size="sm" variant="ghost" icon="refresh" onClick={load}>
              Retry
            </Button>
          </div>
        </Card>
      )}

      <div className="grid grid-main" style={{ marginTop: 20 }}>
        <Reveal>
          <Card>
            <CardHead icon="target" title="Core Objective" sub="What the platform is built to do" />
            <ul className="stack" style={{ margin: 0, paddingLeft: 0, listStyle: 'none', gap: 12 }}>
              {[
                'Detect missing, duplicate, malformed and out-of-range railway records.',
                'Clean datasets without losing the original upload.',
                'Track datasets, processing jobs and generated reports persistently.',
                'Analyse delays, passengers, stations, platforms and train status where columns exist.',
                'Run locally by default, with real Hadoop MapReduce when a compatible environment is present.',
              ].map((item) => (
                <li key={item} className="row" style={{ gap: 10, fontSize: 13.5, alignItems: 'flex-start' }}>
                  <Icon name="check-circle" size={17} style={{ color: 'var(--success)', flex: '0 0 17px', marginTop: 1 }} />
                  <span className="muted">{item}</span>
                </li>
              ))}
            </ul>
          </Card>
        </Reveal>

        <Reveal delay={100}>
          <Card>
            <CardHead icon="layers" title="Processing Architecture" sub="How data moves through RailGuard" />
            <div className="stage-rail">
              <StageCard num={1} name="Ingest" desc="CSV upload is validated, parsed, schema-detected and quality-profiled." lit />
              <StageCard num={2} name="Clean" desc="Configurable transformations produce cleaned output and quarantine records." lit />
              <StageCard num={3} name="Process" desc="Jobs run in LOCAL or HADOOP mode; the actual execution mode is recorded." lit />
              <StageCard num={4} name="Report" desc="Quality, cleaning and full audit reports are generated from stored artifacts." lit />
            </div>
          </Card>
        </Reveal>
      </div>

      <div className="grid grid-main" style={{ marginTop: 20 }}>
        <Reveal>
          <Card>
            <CardHead icon="cpu" title="Technology Stack" sub="Libraries and runtimes actually used" />
              <div className="stack" style={{ gap: 14 }}>
                {TECH_STACK.map((group) => (
                  <div key={group.group}>
                    <div className="subtle" style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                      {group.group}
                    </div>
                    <div className="row wrap" style={{ gap: 8, marginTop: 8 }}>
                      {group.items.map((item) => (
                        <Pill key={item} tone="muted">
                          {item}
                        </Pill>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </Reveal>

          <Reveal delay={100}>
            <Card>
              <CardHead icon="server" title="Runtime &amp; Integrations" sub="Live availability, not a guarantee" />
              {loading ? (
                <Skeleton lines={5} />
              ) : !status ? (
                <EmptyState icon="server" title="Status unavailable" message="The backend did not respond." />
              ) : (
                <div className="stack" style={{ gap: 12 }}>
                  {capabilities.map((cap) => (
                    <div key={cap.label} className="row between" style={{ gap: 12 }}>
                      <div className="row" style={{ gap: 10 }}>
                        <Icon name={cap.icon} size={16} style={{ color: 'var(--muted)' }} />
                        <div>
                          <div className="td-strong text-sm">{cap.label}</div>
                          <div className="subtle text-sm">{cap.detail}</div>
                        </div>
                      </div>
                      <Pill tone={cap.state === 'available' ? 'success' : cap.state === 'not-configured' ? 'warning' : 'muted'}>
                        {cap.state === 'available' ? 'Available' : cap.state === 'not-configured' ? 'Not configured' : 'Unavailable'}
                      </Pill>
                    </div>
                  ))}
                  <div className="row between" style={{ borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                    <span className="muted text-sm">Python</span>
                    <span className="td-strong text-sm">{status?.application?.python_version}</span>
                  </div>
                </div>
              )}
            </Card>
          </Reveal>
        </div>

        <Reveal delay={120}>
          <Card style={{ marginTop: 20 }}>
            <div className="row between wrap" style={{ gap: 14 }}>
              <div>
                <div className="td-strong">Hadoop is optional</div>
                <div className="td-muted text-sm" style={{ maxWidth: 720 }}>
                  Local processing works without Hadoop. Hadoop mode is only reported as successful when a real
                  MapReduce job runs on a reachable Hadoop environment. RailGuard never installs Hadoop or changes
                  system environment variables on your behalf.
                </div>
              </div>
              <Button variant="primary" icon="upload" onClick={() => navigate('upload')}>
                Upload a dataset
              </Button>
            </div>
          </Card>
        </Reveal>
    </div>
  );
}

function StageCard({
  num,
  name,
  desc,
  lit,
}: {
  num: number;
  name: string;
  desc: string;
  lit?: boolean;
}) {
  return (
    <div className={`stage-card ${lit ? 'lit' : ''}`}>
      <span className="sc-num">{num}</span>
      <span className="sc-name">{name}</span>
      <span className="sc-desc">{desc}</span>
    </div>
  );
}