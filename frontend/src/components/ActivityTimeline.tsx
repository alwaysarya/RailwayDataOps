import { useEffect, useMemo, useState } from 'react';
import { api, type Dataset, type Job, type Report } from '../services/api';
import { useApp } from '../context/AppContext';
import { Card, CardHead, Pill, Button, Skeleton, statusTone, progressTone, type PillTone } from '../components/ui';
import { Icon, type IconName } from '../components/Icons';
import { timeAgo, datasetLabel } from '../utils/format';

type Filter = 'all' | 'dataset' | 'job' | 'report';

type Activity = {
  id: string;
  type: 'dataset' | 'job' | 'report';
  title: string;
  description: string;
  timestamp: number;
  iso: string;
  status: string;
  tone: PillTone;
  icon: IconName;
};

const FILTERS: Array<{ id: Filter; label: string }> = [
  { id: 'all', label: 'All' },
  { id: 'dataset', label: 'Datasets' },
  { id: 'job', label: 'Jobs' },
  { id: 'report', label: 'Reports' },
];

function safeTime(iso?: string | null): number {
  if (!iso) return 0;
  const value = new Date(iso).getTime();
  return Number.isNaN(value) ? 0 : value;
}

export function ActivityTimeline() {
  const { navigate } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>('all');

  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [ds, js, rs] = await Promise.all([
          api.listDatasets(),
          api.listJobs(),
          api.listReports(),
        ]);
        if (!alive) return;
        setDatasets(ds);
        setJobs(js);
        setReports(rs);
      } catch (err) {
        if (alive) setError((err as Error).message);
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  const datasetName = useMemo(() => {
    const map = new Map<string, string>();
    datasets.forEach((d) => map.set(d.id, datasetLabel(d)));
    return map;
  }, [datasets]);

  const activities = useMemo<Activity[]>(() => {
    const items: Activity[] = [];

    datasets.forEach((d) => {
      const timestamp = safeTime(d.created_at);
      items.push({
        id: `ds-${d.id}`,
        type: 'dataset',
        title: `Uploaded ${d.name || 'Untitled dataset'}`,
        description: `${(d.row_count ?? 0).toLocaleString()} rows · ${d.column_count ?? 0} columns · ${d.status}`,
        timestamp,
        iso: d.created_at,
        status: d.status,
        tone: statusTone(d.status),
        icon: 'upload',
      });
    });

    jobs.forEach((j) => {
      const timestamp = safeTime(j.created_at);
      const operations = j.summary?.operations_applied?.join(', ');
      items.push({
        id: `job-${j.id}`,
        type: 'job',
        title: `${j.job_type === 'cleaning' ? 'Cleaning job' : j.job_type} ${j.id.slice(0, 8)}…`,
        description:
          operations ||
          `${j.execution_mode ?? j.mode} mode${j.dataset_id ? ` · ${datasetName.get(j.dataset_id) ?? j.dataset_id}` : ''}`,
        timestamp,
        iso: j.created_at,
        status: j.status,
        tone: progressTone(j.status),
        icon: 'layers',
      });
    });

    reports.forEach((r) => {
      const timestamp = safeTime(r.created_at);
      items.push({
        id: `report-${r.id}`,
        type: 'report',
        title: `${r.report_type} report`,
        description: `${r.format.toUpperCase()} · ${
          r.dataset_id ? datasetName.get(r.dataset_id) ?? r.dataset_id : 'No dataset'
        }`,
        timestamp,
        iso: r.created_at,
        status: 'completed',
        tone: 'success',
        icon: 'file',
      });
    });

    return items.sort((a, b) => b.timestamp - a.timestamp).slice(0, 40);
  }, [datasets, jobs, reports, datasetName]);

  const visible = filter === 'all' ? activities : activities.filter((a) => a.type === filter);
  const counts = {
    dataset: datasets.length,
    job: jobs.length,
    report: reports.length,
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="clock" size={14} /> System
          </span>
          <h1>Activity</h1>
          <p className="sub">Every upload, cleaning job and report, newest first.</p>
        </div>
        <div className="seg" role="group" aria-label="Filter activity by type">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`seg-btn ${filter === item.id ? 'on' : ''}`}
              aria-pressed={filter === item.id}
              onClick={() => setFilter(item.id)}
            >
              {item.label}
              {item.id !== 'all' && <span className="seg-count">{counts[item.id]}</span>}
            </button>
          ))}
        </div>
      </div>

      <Card>
        <CardHead
          icon="activity"
          title="Recent activity"
          sub={
            loading
              ? 'Loading…'
              : `${visible.length} event${visible.length === 1 ? '' : 's'} · ${counts.dataset} datasets · ${counts.job} jobs · ${counts.report} reports`
          }
          action={
            <Button variant="ghost" icon="refresh" onClick={() => window.location.reload()}>
              Refresh
            </Button>
          }
        />

        {loading ? (
          <Skeleton lines={8} />
        ) : error ? (
          <div className="empty">
            <div className="e-ico">
              <Icon name="alert" size={30} />
            </div>
            <h3>Could not load activity</h3>
            <p>{error}</p>
          </div>
        ) : visible.length === 0 ? (
          <div className="empty">
            <div className="e-ico">
              <Icon name="clock" size={30} />
            </div>
            <h3>No activity yet</h3>
            <p>Upload a dataset, run a cleaning job or generate a report to see it here.</p>
            <Button variant="primary" icon="upload" onClick={() => navigate('upload')}>
              Upload a dataset
            </Button>
          </div>
        ) : (
          <div className="timeline">
            {visible.map((event) => (
              <div key={event.id} className="timeline-item">
                <span className={`timeline-dot ${event.type}`}>
                  <Icon name={event.icon} size={14} />
                </span>
                <div className="timeline-body">
                  <div className="row between" style={{ gap: 12 }}>
                    <span className="td-strong text-sm">{event.title}</span>
                    <span className="subtle text-sm nowrap" title={event.iso}>
                      {timeAgo(event.iso)}
                    </span>
                  </div>
                  <div className="row between mt-1" style={{ gap: 12 }}>
                    <span className="subtle text-sm truncate">{event.description}</span>
                    <Pill tone={event.tone}>{event.status}</Pill>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
