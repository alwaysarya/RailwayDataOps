import { useEffect, useState } from 'react';
import {
  api,
  type AnalyticsOverview,
  type Dataset,
  type DatasetAnalytics,
  type QualityReport,
} from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon } from '../components/Icons';
import {
  BarChart,
  Button,
  Card,
  CardHead,
  Donut,
  EmptyState,
  Pill,
  ProgressRing,
  SectionHead,
  Skeleton,
  StatCard,
} from '../components/ui';
import { CHART_PALETTE } from '../styles/charts';
import { datasetLabel } from '../utils/format';
import { VisualBand } from '../components/Visual';

function colorAt(bg: string | string[] | undefined, i: number): string {
  if (Array.isArray(bg)) return bg[i] ?? CHART_PALETTE[i % CHART_PALETTE.length];
  return bg ?? CHART_PALETTE[i % CHART_PALETTE.length];
}

export function AnalyticsPage() {
  const { navigate } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [selectedId, setSelectedId] = useState('');
  const [source, setSource] = useState<'auto' | 'original' | 'cleaned'>('auto');
  const [analytics, setAnalytics] = useState<DatasetAnalytics | null>(null);
  const [quality, setQuality] = useState<QualityReport | null>(null);
  const [metaLoading, setMetaLoading] = useState(true);
  const [chartLoading, setChartLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let alive = true;
    (async () => {
      setMetaLoading(true);
      setError(null);
      try {
        const [ds, ov] = await Promise.all([api.listDatasets(), api.getAnalyticsOverview()]);
        if (!alive) return;
        setDatasets(ds);
        setOverview(ov);
        const preferred = ov.latest_dataset?.id ?? ds[0]?.id ?? '';
        setSelectedId((prev) => (prev && ds.some((d) => d.id === prev) ? prev : preferred));
      } catch (err) {
        if (alive) setError((err as Error).message);
      } finally {
        if (alive) setMetaLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [reloadKey]);

  useEffect(() => {
    if (!selectedId) {
      setAnalytics(null);
      return;
    }
    let alive = true;
    (async () => {
      setChartLoading(true);
      setError(null);
      try {
        const data = await api.getCharts(selectedId, source);
        if (alive) setAnalytics(data);
      } catch (err) {
        if (alive) {
          setAnalytics(null);
          setError((err as Error).message);
        }
      } finally {
        if (alive) setChartLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [selectedId, source, reloadKey]);

  useEffect(() => {
    if (!selectedId) {
      setQuality(null);
      return;
    }
    let alive = true;
    api
      .getDatasetQuality(selectedId)
      .then((data) => {
        if (!alive) return;
        const q = data.quality;
        setQuality(q && typeof q.total_records === 'number' ? q : null);
      })
      .catch(() => {
        if (alive) setQuality(null);
      });
    return () => {
      alive = false;
    };
  }, [selectedId, reloadKey]);

  const summary = analytics?.summary;
  const charts = analytics?.charts ?? {};
  const qualityMetrics = quality
    ? [quality.missing_values, quality.duplicate_records, quality.invalid_dates, quality.invalid_numeric, quality.invalid_categorical]
    : [];
  const qualityMetricLabels = ['Missing', 'Duplicates', 'Invalid dates', 'Invalid numeric', 'Invalid category'];
  const delay = charts.delay_by_train;
  const passengers = charts.passengers_by_station;
  const statusChart = charts.train_status_distribution;
  const platform = charts.platform_distribution;
  const schema = analytics?.schema as any;

  const segments = (chart: typeof passengers) =>
    (chart?.labels ?? []).map((label, i) => ({
      label,
      value: chart?.data[i] ?? 0,
      color: colorAt(chart?.backgroundColor, i),
    }));

  const passengerSegments = segments(passengers).slice(0, 8);
  const statusSegments = segments(statusChart);

  const barColor = (chart: typeof delay) => colorAt(chart?.backgroundColor, 0);

  const selectedDs = datasets.find((d) => d.id === selectedId);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="chart" size={14} /> Overview
          </span>
          <h1>Analytics</h1>
          <p className="sub">
            Live insight into data quality, throughput and processing performance for a selected dataset.
          </p>
        </div>
        <div className="row wrap">
          {datasets.length > 0 && (
            <>
              <select
                className="select"
                value={selectedId}
                onChange={(e) => setSelectedId(e.target.value)}
                style={{ width: 240 }}
                aria-label="Select dataset to analyse"
              >
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {datasetLabel(d)}
                  </option>
                ))}
              </select>
              <select
                className="select"
                value={source}
                onChange={(e) => setSource(e.target.value as any)}
                style={{ width: 150 }}
                aria-label="Select data source"
              >
                <option value="auto">Auto source</option>
                <option value="original">Original</option>
                <option value="cleaned">Cleaned</option>
              </select>
            </>
          )}
          <Button variant="ghost" icon="refresh" onClick={() => setReloadKey((k) => k + 1)}>
            Refresh
          </Button>
        </div>
      </div>

      <Reveal>
        <VisualBand
          src="./assets/quality-rings.svg"
          kicker="Signal over noise"
          title="Quality is a story, not a single number."
          text="Completeness, validity and uniqueness move together. Read the rings, then follow the charts into the dimensions that actually explain the score."
          position="center 50%"
          aside={
            <div className="vb-stats">
              <div className="vb-stat">
                <span className="vs-label">Datasets</span>
                <span className="vs-value">{overview?.total_datasets ?? datasets.length}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Records</span>
                <span className="vs-value">{(overview?.total_records ?? 0).toLocaleString()}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Quality</span>
                <span className="vs-value">{Number(overview?.overall_quality_score ?? 0).toFixed(1)}%</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Processed</span>
                <span className="vs-value">{(overview?.processed_records ?? 0).toLocaleString()}</span>
              </div>
            </div>
          }
        />
      </Reveal>

      {error && (
        <Card style={{ marginBottom: 20 }}>
          <div className="row" style={{ gap: 12 }}>
            <Icon name="alert" size={20} style={{ color: 'var(--danger)' }} />
            <div className="grow">
              <div className="td-strong">Analytics request failed</div>
              <div className="td-muted">{error}</div>
            </div>
            <Button size="sm" variant="ghost" icon="refresh" onClick={() => setReloadKey((k) => k + 1)}>
              Retry
            </Button>
          </div>
        </Card>
      )}

      {metaLoading ? (
        <Card>
          <Skeleton lines={3} />
        </Card>
      ) : datasets.length === 0 ? (
        <Card>
          <EmptyState
            icon="database"
            title="No datasets to analyse"
            message="Upload a CSV dataset to unlock analytics."
            action={
              <Button variant="primary" icon="upload" onClick={() => navigate('upload')}>
                Upload dataset
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          <Reveal>
            <div className="grid grid-kpi">
              <StatCard label="Total Records" value={Number(summary?.total_records ?? 0)} icon="activity" />
              <StatCard label="Avg Delay" value={Number(summary?.average_delay ?? 0)} suffix=" min" icon="clock" />
              <StatCard label="Passengers" value={Number(summary?.total_passengers ?? 0)} icon="layers" />
              <StatCard label="On Time" value={Number(summary?.on_time_percentage ?? 0)} suffix="%" icon="check-circle" />
            </div>
          </Reveal>

          <SectionHead
            eyebrow="Signals"
            title="Detailed analytics"
            sub={selectedDs ? `${datasetLabel(selectedDs)} · ${analytics?.source ?? 'auto'} source` : 'Choose a dataset to explore'}
          />

          {chartLoading ? (
            <Card style={{ marginTop: 20 }}>
              <Skeleton lines={4} />
            </Card>
          ) : (
            <>
              <div className="grid grid-main" style={{ marginTop: 20 }}>
                <Reveal delay={80}>
                  <Card>
                    <CardHead
                      icon="activity"
                      title={delay?.title || 'Average Delay by Train'}
                      sub={selectedDs ? `${datasetLabel(selectedDs)} · ${analytics?.source} data` : '—'}
                    />
                    {delay && delay.data.length > 0 ? (
                      <BarChart
                        data={delay.data.slice(0, 10)}
                        labels={delay.labels.slice(0, 10)}
                        height={280}
                        color={barColor(delay)}
                      />
                    ) : (
                      <EmptyState icon="chart" title="No delay data" message="No delay column was detected in this dataset." />
                    )}
                  </Card>
                </Reveal>

                <Reveal delay={140}>
                  <Card>
                    <CardHead icon="shield" title="Quality Index" sub="Overall score for this dataset" />
                    <div style={{ display: 'grid', placeItems: 'center', padding: '10px 0 4px' }}>
                      <ProgressRing
                        value={Number(summary?.quality_score ?? 0)}
                        size={190}
                        stroke={15}
                        sublabel="Quality"
                      />
                    </div>
                    <div className="stack" style={{ gap: 12, marginTop: 8 }}>
                      <InfoRow label="Stations" value={String(summary?.stations_count ?? 0)} />
                      <InfoRow label="Platforms" value={String(summary?.platforms_count ?? 0)} />
                      <InfoRow label="Analysed source" value={analytics?.source ?? '—'} />
                      <InfoRow
                        label="Dataset status"
                        value={<Pill tone={selectedDs ? 'info' : 'muted'}>{selectedDs?.status ?? '—'}</Pill>}
                      />
                    </div>
                    {quality && qualityMetrics.some((v) => v > 0) && (
                      <div style={{ borderTop: '1px solid var(--border)', marginTop: 14, paddingTop: 14 }}>
                        <div className="row between" style={{ marginBottom: 8 }}>
                          <span className="td-strong text-sm">Detected quality issues</span>
                          <span className="subtle text-sm">{quality.completeness.toFixed(1)}% complete</span>
                        </div>
                        <BarChart
                          data={qualityMetrics}
                          labels={qualityMetricLabels}
                          height={150}
                          color={barColor(delay)}
                        />
                      </div>
                    )}
                  </Card>
                </Reveal>
              </div>

              <div className="grid grid-main" style={{ marginTop: 20 }}>
                <Reveal>
                  <Card>
                    <CardHead
                      icon="target"
                      title={passengers?.title || 'Passengers by Station'}
                      sub="Totals from the selected dataset"
                    />
                    {passengerSegments.length > 0 ? (
                      <Donut
                        segments={passengerSegments}
                        centerLabel={String(passengerSegments.reduce((s, x) => s + x.value, 0))}
                        centerSub="Passengers"
                        size={168}
                      />
                    ) : (
                      <EmptyState icon="target" title="No passenger data" message="No passenger column was detected." />
                    )}
                  </Card>
                </Reveal>

                <Reveal delay={80}>
                  <Card>
                    <CardHead
                      icon="gauge"
                      title={statusChart?.title || 'Train Status Distribution'}
                      sub="Detected status values"
                    />
                    {statusSegments.length > 0 ? (
                      <Donut
                        segments={statusSegments}
                        centerLabel={String(statusSegments.reduce((s, x) => s + x.value, 0))}
                        centerSub="Records"
                        size={168}
                      />
                    ) : (
                      <EmptyState icon="gauge" title="No status data" message="No status column was detected." />
                    )}
                  </Card>
                </Reveal>
              </div>

              <div className="grid grid-main" style={{ marginTop: 20 }}>
                <Reveal>
                    <Card>
                      <CardHead
                        icon="layers"
                        title={platform?.title || 'Platform Distribution'}
                        sub="Records per platform"
                      />
                      {platform && platform.data.length > 0 ? (
                        <BarChart
                          data={platform.data.slice(0, 10)}
                          labels={platform.labels.slice(0, 10)}
                          height={240}
                          color={barColor(platform)}
                        />
                      ) : (
                        <EmptyState icon="layers" title="No platform data" message="No platform column was detected." />
                      )}
                    </Card>
                  </Reveal>

                  <Reveal delay={80}>
                    <Card>
                      <CardHead icon="database" title="Detected Schema" sub="Recognised railway fields" />
                      {schema && (schema.recognized?.length || schema.unrecognized?.length) ? (
                        <div className="stack" style={{ gap: 12 }}>
                          <div className="row wrap" style={{ gap: 8 }}>
                            {(schema.recognized ?? []).map((f: string) => (
                              <Pill key={f} tone="success">
                                {f}
                              </Pill>
                            ))}
                          </div>
                          {schema.unrecognized?.length ? (
                            <>
                              <div className="td-muted text-sm">Unrecognised columns</div>
                              <div className="row wrap" style={{ gap: 8 }}>
                                {schema.unrecognized.slice(0, 12).map((f: string) => (
                                  <Pill key={f} tone="muted">
                                    {f}
                                  </Pill>
                                ))}
                              </div>
                            </>
                          ) : null}
                        </div>
                      ) : (
                        <EmptyState icon="database" title="No schema detected" message="This dataset has no recognised railway fields." />
                      )}
                    </Card>
                  </Reveal>
                </div>
            </>
          )}

          {overview && (
            <div className="row between mt-3">
              <span className="subtle text-sm">
                {overview.total_datasets} datasets · {overview.total_records.toLocaleString()} records across the platform
              </span>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function InfoRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="kv">
      <span className="k">{label}</span>
      <span className="v" style={{ textTransform: 'capitalize' }}>
        {value}
      </span>
    </div>
  );
}