import { useCallback, useEffect, useState } from 'react';
import { api, type Job } from '../services/api';
import { useApp } from '../context/AppContext';
import { Card, CardHead, Button, EmptyState, Pill, ProgressBar, Skeleton, statusTone } from '../components/ui';
import { Icon } from '../components/Icons';

type Stage = 'Queued' | 'Mapper' | 'Shuffle' | 'Reducer' | 'Done';

function stageFor(job: Job): Stage {
  if (job.status === 'queued') return 'Queued';
  if (job.status === 'completed') return 'Done';
  const progress = job.progress ?? 0;
  if (progress >= 66) return 'Reducer';
  if (progress >= 33) return 'Shuffle';
  return 'Mapper';
}

const STAGE_TONE: Record<Stage, 'muted' | 'info' | 'warning' | 'success'> = {
  Queued: 'muted',
  Mapper: 'info',
  Shuffle: 'warning',
  Reducer: 'info',
  Done: 'success',
};

const STAGE_STEPS: Stage[] = ['Mapper', 'Shuffle', 'Reducer'];

export function MapReduceVisualizer() {
  const { navigate } = useApp();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listJobs();
      setJobs(data ?? []);
    } catch (err) {
      setJobs([]);
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const completed = jobs.filter((j) => j.status === 'completed').length;
  const failed = jobs.filter((j) => j.status === 'failed').length;
  const active = jobs.filter((j) => j.status === 'running' || j.status === 'queued').length;
  const ordered = [...jobs].sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
  );

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="trend-up" size={14} /> Workspace
          </span>
          <h1>MapReduce Visualizer</h1>
          <p className="sub">
            Follow each cleaning job through Mapper, Shuffle and Reducer, and see the execution mode that
            actually ran.
          </p>
        </div>
        <div className="row wrap">
          <Button variant="ghost" icon="refresh" onClick={load} disabled={loading}>
            Refresh
          </Button>
          <Button variant="primary" icon="wand" onClick={() => navigate('cleaning')}>
            New cleaning job
          </Button>
        </div>
      </div>

      <div className="stat-strip mb-3">
        <div className="stat-chip">
          <Pill tone="muted">Total</Pill>
          <span className="stat-value">{jobs.length}</span>
        </div>
        <div className="stat-chip">
          <Pill tone="running">Active</Pill>
          <span className="stat-value">{active}</span>
        </div>
        <div className="stat-chip">
          <Pill tone="success">Completed</Pill>
          <span className="stat-value">{completed}</span>
        </div>
        <div className="stat-chip">
          <Pill tone="danger">Failed</Pill>
          <span className="stat-value">{failed}</span>
        </div>
      </div>

      <Card>
        <CardHead
          icon="trend-up"
          title="Job pipeline"
          sub="Mapper → Shuffle → Reducer, derived from live job progress"
        />
        <div className="stage-rail" style={{ marginBottom: 18 }}>
          {STAGE_STEPS.map((step, index) => (
            <div key={step} className={`stage-card ${active > 0 ? 'lit' : ''}`}>
              <span className="sc-num">{index + 1}</span>
              <span className="sc-name">{step}</span>
              <span className="sc-desc">
                {step === 'Mapper'
                  ? 'Clean each record in parallel'
                  : step === 'Shuffle'
                    ? 'Group keys between phases'
                    : 'Aggregate final results'}
              </span>
            </div>
          ))}
        </div>

        {loading ? (
          <Skeleton lines={6} />
        ) : error ? (
          <EmptyState
            icon="alert"
            title="Could not load jobs"
            message={error}
            action={
              <Button variant="ghost" icon="refresh" onClick={load}>
                Retry
              </Button>
            }
          />
        ) : ordered.length === 0 ? (
          <EmptyState
            icon="target"
            title="No jobs to visualise"
            message="Start a cleaning job to follow its MapReduce stages here."
            action={
              <Button variant="primary" icon="wand" onClick={() => navigate('cleaning')}>
                Open Cleaning
              </Button>
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="tbl">
              <caption className="sr-only">Cleaning jobs with their current MapReduce stage</caption>
              <thead>
                <tr>
                  <th scope="col">Job</th>
                  <th scope="col">Stage</th>
                  <th scope="col">Progress</th>
                  <th scope="col">Mode</th>
                  <th scope="col">Status</th>
                  <th scope="col">Duration</th>
                </tr>
              </thead>
              <tbody>
                {ordered.map((job) => {
                  const stage = stageFor(job);
                  return (
                    <tr key={job.id}>
                      <td className="mono">{job.id.slice(0, 10)}…</td>
                      <td>
                        <Pill tone={STAGE_TONE[stage]}>{stage}</Pill>
                      </td>
                      <td style={{ minWidth: 160 }}>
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
                            {job.progress != null
                              ? `${Math.round(job.progress)}%`
                              : job.status === 'completed'
                                ? '100%'
                                : job.status === 'queued'
                                  ? '0%'
                                  : '—'}
                          </span>
                        </div>
                      </td>
                      <td>
                        <Pill tone={(job.execution_mode ?? job.mode) === 'hadoop' ? 'info' : 'muted'}>
                          {job.execution_mode ?? job.mode}
                        </Pill>
                      </td>
                      <td>
                        <Pill tone={statusTone(job.status)}>{job.status}</Pill>
                      </td>
                      <td className="mono text-sm">
                        {job.duration_seconds != null ? `${job.duration_seconds}s` : '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
