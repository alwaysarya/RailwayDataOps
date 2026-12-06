import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  api,
  type AnomalyMeta,
  type AnomalyMethod,
  type AnomalyRecord,
  type AnomalyResult,
  type AnomalyRunSummary,
  type AnomalySensitivity,
  type Dataset,
} from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon } from '../components/Icons';
import {
  Button,
  Card,
  CardHead,
  EmptyState,
  Modal,
  Pill,
  Skeleton,
  type PillTone,
} from '../components/ui';

const FALLBACK_METHODS: AnomalyMethod[] = ['hybrid', 'isolation_forest', 'statistical'];
const FALLBACK_SENSITIVITIES: AnomalySensitivity[] = ['low', 'medium', 'high'];

const METHOD_LABEL: Record<string, string> = {
  hybrid: 'Hybrid AI',
  isolation_forest: 'Isolation Forest',
  statistical: 'Robust statistics',
};

const KIND_TONE: Record<string, PillTone> = {
  numeric: 'info',
  datetime: 'info',
  categorical: 'warning',
  invalid: 'danger',
  missing: 'warning',
  model: 'running',
};

const KIND_LABEL: Record<string, string> = {
  numeric: 'extreme value',
  datetime: 'extreme timestamp',
  categorical: 'rare category',
  invalid: 'invalid value',
  missing: 'missing',
  model: 'model score',
};

function riskTone(score: number): PillTone {
  if (score >= 80) return 'danger';
  if (score >= 50) return 'warning';
  return 'muted';
}

function sensitivityTone(sensitivity: string): PillTone {
  if (sensitivity === 'high') return 'danger';
  if (sensitivity === 'medium') return 'warning';
  return 'info';
}

function methodLabel(method: string): string {
  return METHOD_LABEL[method] ?? method.replace(/_/g, ' ');
}

function truncate(value: string, limit = 70): string {
  return value.length <= limit ? value : `${value.slice(0, limit - 1)}…`;
}

export function AnomalyPage() {
  const { toast } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [meta, setMeta] = useState<AnomalyMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [datasetId, setDatasetId] = useState('');
  const [source, setSource] = useState<'original' | 'cleaned'>('original');
  const [method, setMethod] = useState<AnomalyMethod>('hybrid');
  const [sensitivity, setSensitivity] = useState<AnomalySensitivity>('medium');

  const [result, setResult] = useState<AnomalyResult | null>(null);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [history, setHistory] = useState<AnomalyRunSummary[]>([]);
  const [selected, setSelected] = useState<AnomalyRecord | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [datasetList, anomalyMeta] = await Promise.all([
        api.listDatasets(),
        api.getAnomalyMeta(),
      ]);
      setDatasets(datasetList);
      setMeta(anomalyMeta);
      setMethod(anomalyMeta.default_method);
      setSensitivity(anomalyMeta.default_sensitivity);
      setDatasetId((prev) => prev || datasetList[0]?.id || '');
    } catch (err) {
      setLoadError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const selectedDataset = useMemo(
    () => datasets.find((dataset) => dataset.id === datasetId) ?? null,
    [datasets, datasetId],
  );

  const refreshHistory = useCallback(async (id: string) => {
    if (!id) {
      setHistory([]);
      return;
    }
    try {
      setHistory(await api.getAnomalyHistory(id, 6));
    } catch {
      setHistory([]);
    }
  }, []);

  useEffect(() => {
    setResult(null);
    setRunError(null);
    setStale(false);
    setSelected(null);
    setSource('original');
    refreshHistory(datasetId);
  }, [datasetId, refreshHistory]);

  const run = async (refresh: boolean) => {
    if (!datasetId) return;
    setRunning(true);
    setRunError(null);
    try {
      const data = await api.getDatasetAnomalies(datasetId, {
        source,
        method,
        sensitivity,
        refresh,
      });
      setResult(data);
      setStale(false);
      setSelected(null);
      await refreshHistory(datasetId);
      if (refresh) toast('Anomaly detection re-ran on the real dataset', 'success');
    } catch (err) {
      setResult(null);
      setRunError((err as Error).message);
    } finally {
      setRunning(false);
    }
  };

  const markStale = () => {
    if (result) setStale(true);
  };

  const methods = meta?.methods ?? FALLBACK_METHODS;
  const sensitivities = meta?.sensitivities ?? FALLBACK_SENSITIVITIES;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="activity" size={14} /> Workspace
          </span>
          <h1>Anomaly Detection</h1>
          <p className="sub">
            Isolation Forest and robust statistics score every row against the actual dataset
            contents, with the reasons behind each flag.
          </p>
        </div>
        <div className="row wrap">
          <Button variant="ghost" icon="refresh" onClick={load} disabled={loading || running}>
            Refresh
          </Button>
          <Button
            variant="primary"
            icon="play"
            onClick={() => run(false)}
            disabled={running || !datasetId}
          >
            {running ? 'Detecting…' : 'Run detection'}
          </Button>
        </div>
      </div>

      {loadError && (
        <div className="callout warn" style={{ marginBottom: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not load anomaly detection</strong>
            <p>{loadError}</p>
          </div>
        </div>
      )}

      <Reveal>
        <Card>
          <CardHead
            icon="target"
            title="Analyse a dataset"
            sub="The model is fitted on the real rows below and reports every flagged record"
            action={
              result && (
                <Pill tone={result.cached ? 'muted' : 'success'}>
                  {result.cached ? 'Cached run' : 'Fresh run'}
                </Pill>
              )
            }
          />

          {loading ? (
            <Skeleton lines={4} />
          ) : datasets.length === 0 ? (
            <EmptyState
              icon="database"
              title="No datasets to analyse"
              message="Upload a CSV dataset first, then return here to detect anomalies."
            />
          ) : (
            <div className="stack" style={{ gap: 18 }}>
              <div className="row wrap between" style={{ gap: 12 }}>
                <div className="row wrap" style={{ gap: 10, minWidth: 0 }}>
                  <select
                    className="select"
                    value={datasetId}
                    onChange={(event) => setDatasetId(event.target.value)}
                    style={{ minWidth: 230 }}
                    disabled={running}
                    aria-label="Select dataset to analyse"
                  >
                    {datasets.map((dataset) => (
                      <option key={dataset.id} value={dataset.id}>
                        {dataset.name || dataset.original_filename}
                        {dataset.row_count ? ` · ${dataset.row_count.toLocaleString()} rows` : ''}
                      </option>
                    ))}
                  </select>
                  {selectedDataset?.has_cleaned && (
                    <div className="seg" role="group" aria-label="Dataset source">
                      <button
                        type="button"
                        className={`seg-btn ${source === 'original' ? 'on' : ''}`}
                        aria-pressed={source === 'original'}
                        onClick={() => {
                          setSource('original');
                          markStale();
                        }}
                      >
                        Original
                      </button>
                      <button
                        type="button"
                        className={`seg-btn ${source === 'cleaned' ? 'on' : ''}`}
                        aria-pressed={source === 'cleaned'}
                        onClick={() => {
                          setSource('cleaned');
                          markStale();
                        }}
                      >
                        Cleaned
                      </button>
                    </div>
                  )}
                </div>

                <div className="row wrap" style={{ gap: 8 }}>
                  <select
                    className="select"
                    value={method}
                    onChange={(event) => {
                      setMethod(event.target.value as AnomalyMethod);
                      markStale();
                    }}
                    style={{ minWidth: 185 }}
                    disabled={running}
                    aria-label="Detection method"
                  >
                    {methods.map((item) => (
                      <option key={item} value={item}>
                        {METHOD_LABEL[item] ?? item}
                      </option>
                    ))}
                  </select>
                  <select
                    className="select"
                    value={sensitivity}
                    onChange={(event) => {
                      setSensitivity(event.target.value as AnomalySensitivity);
                      markStale();
                    }}
                    style={{ minWidth: 140 }}
                    disabled={running}
                    aria-label="Detection sensitivity"
                  >
                    {sensitivities.map((item) => (
                      <option key={item} value={item}>
                        {item} sensitivity
                      </option>
                    ))}
                  </select>
                  {result && (
                    <Button
                      variant="ghost"
                      icon="refresh"
                      onClick={() => run(true)}
                      disabled={running}
                    >
                      Re-run
                    </Button>
                  )}
                </div>
              </div>

              <div className="subtle text-sm">
                {meta?.description ??
                  'Scores are derived from the actual dataset; no synthetic or mock values are used.'}
              </div>

              {stale && result && (
                <div className="callout warn">
                  <Icon name="alert" size={18} />
                  <div>
                    <strong>Settings changed since this run</strong>
                    <p>Run detection again to score the dataset with the new method or sensitivity.</p>
                  </div>
                </div>
              )}

              {running && !result ? (
                <Skeleton lines={6} />
              ) : runError ? (
                <EmptyState
                  icon="alert"
                  title="Detection failed"
                  message={runError}
                  action={
                    <Button variant="primary" icon="refresh" onClick={() => run(false)}>
                      Try again
                    </Button>
                  }
                />
              ) : !result ? (
                <EmptyState
                  icon="activity"
                  title="No analysis yet"
                  message="Run detection to score this dataset and surface the most unusual records."
                  action={
                    <Button variant="primary" icon="play" onClick={() => run(false)}>
                      Run detection
                    </Button>
                  }
                />
              ) : (
                <ResultPanel result={result} onInspect={setSelected} />
              )}
            </div>
          )}
        </Card>
      </Reveal>

      {history.length > 0 && (
        <Reveal delay={70}>
          <Card style={{ marginTop: 18 }}>
            <CardHead
              icon="clock"
              title="Recent detection runs"
              sub="Every computed analysis is persisted for this dataset"
            />
            <div className="table-wrap" style={{ border: 'none' }}>
              <table className="tbl">
                <caption className="sr-only">Recent anomaly detection runs with source, method, sensitivity and results</caption>
                <thead>
                  <tr>
                    <th scope="col">Evaluated</th>
                    <th scope="col">Source</th>
                    <th scope="col">Method</th>
                    <th scope="col">Sensitivity</th>
                    <th scope="col">Rows</th>
                    <th scope="col">Anomalies</th>
                    <th scope="col">Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((entry) => (
                    <tr key={entry.id}>
                      <td className="td-muted text-sm">
                        {new Date(entry.created_at).toLocaleString()}
                      </td>
                      <td>
                        <Pill tone="muted">{entry.source}</Pill>
                      </td>
                      <td className="td-muted text-sm">{methodLabel(entry.method)}</td>
                      <td>
                        <Pill tone={sensitivityTone(entry.sensitivity)}>{entry.sensitivity}</Pill>
                      </td>
                      <td className="td-muted text-sm">
                        {entry.rows.toLocaleString()}
                        {entry.sampled ? ' (sampled)' : ''}
                      </td>
                      <td>
                        <Pill tone={entry.anomaly_count ? 'warning' : 'success'}>
                          {entry.anomaly_count.toLocaleString()}
                        </Pill>
                      </td>
                      <td className="td-muted text-sm">{entry.anomaly_percentage}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </Reveal>
      )}

      {selected && (
        <Modal
          wide
          title={`Anomaly · row ${selected.row}`}
          onClose={() => setSelected(null)}
          actions={
            <Button variant="primary" icon="close" onClick={() => setSelected(null)}>
              Close
            </Button>
          }
        >
          <div className="stack" style={{ gap: 16 }}>
            <div className="row wrap" style={{ gap: 8 }}>
              <Pill tone={riskTone(selected.risk_score)}>risk {selected.risk_score}</Pill>
              {selected.model_score != null && (
                <Pill tone="running">model score {selected.model_score.toFixed(3)}</Pill>
              )}
              <Pill tone="muted">{selected.reasons.length} signals</Pill>
            </div>

            <div>
              <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
                Why this row was flagged
              </div>
              <div className="stack" style={{ gap: 8 }}>
                {selected.reasons.map((reason, index) => (
                  <div key={`${reason.column}-${index}`} className="callout">
                    <Icon name="alert" size={17} />
                    <div>
                      <div className="row wrap" style={{ gap: 6, marginBottom: 3 }}>
                        <Pill tone={KIND_TONE[reason.kind] ?? 'muted'}>
                          {KIND_LABEL[reason.kind] ?? reason.kind}
                        </Pill>
                        {reason.column && <Pill tone="info">{reason.column}</Pill>}
                        <span className="subtle text-sm">score {reason.score}</span>
                      </div>
                      <p>{reason.message}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
                Row contents
              </div>
              <div className="table-wrap">
                <table className="tbl">
                  <caption className="sr-only">Values for the flagged row {selected.row}</caption>
                  <thead>
                    <tr>
                      {Object.keys(selected.values).map((column) => (
                        <th scope="col" key={column}>{column}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      {Object.entries(selected.values).map(([column, value]) => (
                        <td key={column} className="text-sm">
                          {value || <span className="subtle">(empty)</span>}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

function ResultPanel({
  result,
  onInspect,
}: {
  result: AnomalyResult;
  onInspect: (row: AnomalyRecord) => void;
}) {
  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="grid grid-kpi">
        <div className="card kpi hover">
          <div className="kpi-top">
            <span className="kpi-label">Anomalies</span>
            <span className="kpi-ico" style={{ color: 'var(--danger)' }}>
              <Icon name="alert" size={19} />
            </span>
          </div>
          <div className="kpi-value">{result.anomaly_count.toLocaleString()}</div>
          <span className="kpi-delta flat">{result.anomaly_percentage}% of analysed rows</span>
        </div>
        <div className="card kpi hover">
          <div className="kpi-top">
            <span className="kpi-label">Rows analysed</span>
            <span className="kpi-ico" style={{ color: 'var(--info)' }}>
              <Icon name="database" size={19} />
            </span>
          </div>
          <div className="kpi-value">{result.analyzed_rows.toLocaleString()}</div>
          <span className="kpi-delta flat">
            {result.columns} columns{result.sampled ? ' · sampled' : ''}
          </span>
        </div>
        <div className="card kpi hover">
          <div className="kpi-top">
            <span className="kpi-label">Mean risk</span>
            <span className="kpi-ico" style={{ color: 'var(--warning)' }}>
              <Icon name="activity" size={19} />
            </span>
          </div>
          <div className="kpi-value">{result.mean_risk}</div>
          <span className="kpi-delta flat">max {result.max_risk}</span>
        </div>
        <div className="card kpi hover">
          <div className="kpi-top">
            <span className="kpi-label">Model</span>
            <span className="kpi-ico" style={{ color: 'var(--success)' }}>
              <Icon name="cpu" size={19} />
            </span>
          </div>
          <div className="kpi-value" style={{ fontSize: 20 }}>
            {METHOD_LABEL[result.method_used] ?? result.method_used}
          </div>
          <span className="kpi-delta flat">
            {result.model_available ? 'Isolation Forest fitted' : 'statistical fallback'}
          </span>
        </div>
      </div>

      <div className="row wrap" style={{ gap: 6 }}>
        <Pill tone={sensitivityTone(result.sensitivity)}>{result.sensitivity} sensitivity</Pill>
        <Pill tone="muted">
          expected contamination {(result.contamination * 100).toFixed(1)}%
        </Pill>
        <Pill tone={result.cached ? 'muted' : 'success'}>
          {result.cached ? 'cached' : 'computed now'}
        </Pill>
        <span className="subtle text-sm" style={{ marginLeft: 'auto' }}>
          Evaluated {new Date(result.evaluated_at).toLocaleString()}
        </span>
      </div>

      {result.notes.length > 0 && (
        <div className="callout">
          <Icon name="info" size={18} />
          <div>
            <strong>Detection notes</strong>
            {result.notes.map((note) => (
              <p key={note}>{note}</p>
            ))}
          </div>
        </div>
      )}

      {result.feature_summary.length > 0 && (
        <div>
          <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
            Columns contributing signals
          </div>
          <div className="row wrap" style={{ gap: 8 }}>
            {result.feature_summary.map((feature) => (
              <div key={feature.column} className="stat-chip">
                <Pill tone={KIND_TONE[feature.kind] ?? 'muted'}>
                  {KIND_LABEL[feature.kind] ?? feature.kind}
                </Pill>
                <span className="td-strong text-sm">{feature.column}</span>
                <span className="subtle text-sm">{feature.flagged} flagged</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div>
        <div className="row between" style={{ marginBottom: 8 }}>
          <span className="td-strong text-sm">Flagged records</span>
          <span className="subtle text-sm">
            {result.anomaly_count > result.anomalies.length
              ? `showing the top ${result.anomalies.length} of ${result.anomaly_count}`
              : `${result.anomalies.length} shown`}
          </span>
        </div>
        {result.anomalies.length === 0 ? (
          <EmptyState
            icon="check-circle"
            title="No anomalies detected"
            message="Every analysed row is within the robust statistical bounds for this sensitivity."
          />
        ) : (
          <div className="table-wrap">
            <table className="tbl">
              <caption className="sr-only">Flagged records with risk score, model score, signals and primary reason</caption>
              <thead>
                <tr>
                  <th scope="col">Row</th>
                  <th scope="col">Risk</th>
                  <th scope="col">Model</th>
                  <th scope="col">Signals</th>
                  <th scope="col">Primary reason</th>
                  <th scope="col" style={{ textAlign: 'right' }}>Details</th>
                </tr>
              </thead>
              <tbody>
                {result.anomalies.map((row) => (
                  <tr key={`${row.index}-${row.row}`}>
                    <td className="td-muted mono">#{row.row}</td>
                    <td>
                      <Pill tone={riskTone(row.risk_score)}>{row.risk_score}</Pill>
                    </td>
                    <td className="td-muted mono">
                      {row.model_score == null ? '—' : row.model_score.toFixed(3)}
                    </td>
                    <td>
                      <div className="row wrap" style={{ gap: 4 }}>
                        {row.reasons.slice(0, 3).map((reason, index) => (
                          <Pill key={`${reason.kind}-${index}`} tone={KIND_TONE[reason.kind] ?? 'muted'}>
                            {reason.column ?? KIND_LABEL[reason.kind] ?? reason.kind}
                          </Pill>
                        ))}
                        {row.reasons.length > 3 && (
                          <span className="subtle text-sm">+{row.reasons.length - 3}</span>
                        )}
                      </div>
                    </td>
                    <td className="text-sm">
                      {row.reasons[0] ? truncate(row.reasons[0].message) : '—'}
                    </td>
                    <td>
                      <div className="row-actions">
                        <button
                          className="icon-btn"
                          style={{ width: 30, height: 30 }}
                          title="View row details"
                          aria-label={`View details for row ${row.row}`}
                          onClick={() => onInspect(row)}
                        >
                          <Icon name="eye" size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="subtle text-sm">
        {result.rows.toLocaleString()} rows in the source
        {result.sampled ? ` · analysed a ${result.analyzed_rows.toLocaleString()}-row sample` : ''} ·{' '}
        {result.method_label}
      </div>
    </div>
  );
}
