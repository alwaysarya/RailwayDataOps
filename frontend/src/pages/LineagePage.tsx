import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  api,
  type Dataset,
  type DatasetLineage,
  type LineageAnalysis,
  type LineageCategory,
  type LineageEvent,
  type LineageFile,
  type LineageMeta,
  type LineageNode,
  type LineageReport,
  type LineageTransformation,
} from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon, type IconName } from '../components/Icons';
import {
  Button,
  Card,
  CardHead,
  EmptyState,
  Modal,
  Pill,
  Skeleton,
  statusTone,
  type PillTone,
} from '../components/ui';
import { datasetLabel, formatDateTime, shortId, timeAgo } from '../utils/format';
import { VisualBand } from '../components/Visual';

const CATEGORY_META: Record<
  LineageCategory,
  { label: string; tone: PillTone; icon: IconName }
> = {
  upload: { label: 'Upload', tone: 'info', icon: 'upload' },
  processing: { label: 'Processing', tone: 'warning', icon: 'wand' },
  analysis: { label: 'Analysis', tone: 'running', icon: 'activity' },
  report: { label: 'Report', tone: 'success', icon: 'file' },
};

const KIND_META: Record<string, { label: string; icon: IconName; tone: PillTone }> = {
  profile: { label: 'Profile', icon: 'chart', tone: 'info' },
  rules: { label: 'Quality rules', icon: 'shield', tone: 'warning' },
  anomaly: { label: 'Anomaly run', icon: 'activity', tone: 'running' },
};

function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return unit === 0 ? `${Math.round(value)} ${units[unit]}` : `${value.toFixed(1)} ${units[unit]}`;
}

function number(value: number | null | undefined): string {
  return value == null ? '—' : value.toLocaleString();
}

function nodeIcon(node: LineageNode): IconName {
  if (node.type === 'analysis') {
    const kind = String(node.metadata.kind ?? '');
    return KIND_META[kind]?.icon ?? 'chart';
  }
  switch (node.type) {
    case 'source_file':
      return 'database';
    case 'job':
      return 'wand';
    case 'cleaned_file':
      return 'file';
    case 'quarantine_file':
      return 'alert';
    case 'report':
      return 'file';
    default:
      return 'git-branch';
  }
}

function stageLabel(nodes: LineageNode[]): string {
  const types = new Set(nodes.map((node) => node.type));
  if (types.has('source_file')) return 'Source';
  if (types.has('job') && types.has('analysis')) return 'Processing / analysis';
  if (types.has('job')) return 'Processing';
  if (types.has('cleaned_file') || types.has('quarantine_file')) return 'Output';
  if (types.has('analysis')) return 'Analysis';
  if (types.has('report')) return 'Reporting';
  return 'Stage';
}

function metadataRows(metadata: Record<string, any>): Array<[string, string]> {
  return Object.entries(metadata)
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([key, value]) => {
      const label = key.replace(/_/g, ' ');
      if (Array.isArray(value)) return [label, value.join(', ')];
      if (typeof value === 'boolean') return [label, value ? 'yes' : 'no'];
      if (typeof value === 'object') return [label, JSON.stringify(value)];
      return [label, String(value)];
    });
}

export function LineagePage() {
  const { toast } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [meta, setMeta] = useState<LineageMeta | null>(null);
  const [datasetId, setDatasetId] = useState('');
  const [lineage, setLineage] = useState<DatasetLineage | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingLineage, setLoadingLineage] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [lineageError, setLineageError] = useState<string | null>(null);
  const [category, setCategory] = useState<'all' | LineageCategory>('all');
  const [showAllEvents, setShowAllEvents] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedRun, setSelectedRun] = useState<LineageTransformation | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [datasetList, lineageMeta] = await Promise.all([
        api.listDatasets(),
        api.getLineageMeta(),
      ]);
      setDatasets(datasetList);
      setMeta(lineageMeta);
      setDatasetId((previous) => previous || datasetList[0]?.id || '');
    } catch (err) {
      setLoadError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const fetchLineage = useCallback(async (id: string) => {
    if (!id) {
      setLineage(null);
      return;
    }
    setLoadingLineage(true);
    setLineageError(null);
    try {
      setLineage(await api.getDatasetLineage(id));
    } catch (err) {
      setLineage(null);
      setLineageError((err as Error).message);
    } finally {
      setLoadingLineage(false);
    }
  }, []);

  useEffect(() => {
    setSelectedNodeId(null);
    setSelectedRun(null);
    setCategory('all');
    setShowAllEvents(false);
    fetchLineage(datasetId);
  }, [datasetId, fetchLineage]);

  const selectedDataset = useMemo(
    () => datasets.find((dataset) => dataset.id === datasetId) ?? null,
    [datasets, datasetId],
  );

  const nodeMap = useMemo(() => {
    const map = new Map<string, LineageNode>();
    lineage?.nodes.forEach((node) => map.set(node.id, node));
    return map;
  }, [lineage]);

  const incoming = useMemo(() => {
    const map = new Map<string, LineageNode[]>();
    lineage?.edges.forEach((edge) => {
      const source = nodeMap.get(edge.source);
      if (!source) return;
      const list = map.get(edge.target) ?? [];
      if (!list.some((node) => node.id === source.id)) list.push(source);
      map.set(edge.target, list);
    });
    return map;
  }, [lineage, nodeMap]);

  const outgoing = useMemo(() => {
    const map = new Map<string, LineageNode[]>();
    lineage?.edges.forEach((edge) => {
      const target = nodeMap.get(edge.target);
      if (!target) return;
      const list = map.get(edge.source) ?? [];
      if (!list.some((node) => node.id === target.id)) list.push(target);
      map.set(edge.source, list);
    });
    return map;
  }, [lineage, nodeMap]);

  const stages = useMemo(() => {
    if (!lineage) return [] as Array<{ depth: number; label: string; nodes: LineageNode[] }>;
    const maxDepth = lineage.nodes.reduce((max, node) => Math.max(max, node.depth), 0);
    return Array.from({ length: maxDepth + 1 }, (_, depth) => {
      const nodes = lineage.nodes.filter((node) => node.depth === depth);
      return { depth, label: stageLabel(nodes), nodes };
    }).filter((stage) => stage.nodes.length > 0);
  }, [lineage]);

  const filteredEvents = useMemo(() => {
    if (!lineage) return [] as LineageEvent[];
    if (category === 'all') return lineage.events;
    return lineage.events.filter((event) => event.category === category);
  }, [lineage, category]);

  const visibleEvents = showAllEvents ? filteredEvents : filteredEvents.slice(0, 20);
  const selectedNode = selectedNodeId ? nodeMap.get(selectedNodeId) ?? null : null;

  const download = (format: 'json' | 'csv') => {
    if (!datasetId) return;
    const anchor = document.createElement('a');
    anchor.href = api.getLineageExportUrl(datasetId, format);
    anchor.download = '';
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    toast(`Exporting lineage as ${format.toUpperCase()}`, 'success');
  };

  const refresh = async () => {
    await load();
    await fetchLineage(datasetId);
    toast('Lineage refreshed from the persisted records', 'success');
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="git-branch" size={14} /> Workspace
          </span>
          <h1>Data Lineage</h1>
          <p className="sub">
            Trace every dataset from its original upload through cleaning runs, quality analyses
            and generated reports — derived from the records RailGuard actually persisted.
          </p>
        </div>
        <div className="row wrap">
          <Button
            variant="ghost"
            icon="refresh"
            onClick={refresh}
            disabled={loading || loadingLineage}
          >
            Refresh
          </Button>
          <Button
            variant="ghost"
            icon="download"
            onClick={() => download('json')}
            disabled={!datasetId}
          >
            JSON
          </Button>
          <Button
            variant="ghost"
            icon="download"
            onClick={() => download('csv')}
            disabled={!datasetId}
          >
            CSV
          </Button>
        </div>
      </div>

      <Reveal>
        <VisualBand
          src="./assets/rail-network-map.svg"
          kicker="Traceability"
          title="Every record has a route, and every route has a record."
          text="Uploads, cleaning runs, analyses and reports are linked into one lineage graph. Nothing is inferred — each node and edge comes from a job RailGuard actually persisted."
          position="center 45%"
          aside={
            <div className="vb-stats">
              <div className="vb-stat">
                <span className="vs-label">Nodes</span>
                <span className="vs-value">{lineage?.nodes.length ?? 0}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Edges</span>
                <span className="vs-value">{lineage?.edges.length ?? 0}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Transforms</span>
                <span className="vs-value">{lineage?.transformations.length ?? 0}</span>
              </div>
              <div className="vb-stat">
                <span className="vs-label">Reports</span>
                <span className="vs-value">{lineage?.reports.length ?? 0}</span>
              </div>
            </div>
          }
        />
      </Reveal>

      {loadError && (
        <div className="callout warn" style={{ marginBottom: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not load lineage</strong>
            <p>{loadError}</p>
          </div>
        </div>
      )}

      <Reveal>
        <Card>
          <CardHead
            icon="target"
            title="Choose a dataset"
            sub={
              meta?.description ??
              'Lineage is derived from real jobs, analyses and reports — never synthetic events.'
            }
            action={
              selectedDataset && (
                <Pill tone={statusTone(selectedDataset.status)}>{selectedDataset.status}</Pill>
              )
            }
          />
          {loading ? (
            <Skeleton lines={3} />
          ) : datasets.length === 0 ? (
            <EmptyState
              icon="database"
              title="No datasets to trace"
              message="Upload a CSV dataset first, then its full processing lineage will appear here."
            />
          ) : (
            <div className="stack" style={{ gap: 14 }}>
              <div className="row wrap between" style={{ gap: 12 }}>
                <select
                  className="select"
                  value={datasetId}
                  onChange={(event) => setDatasetId(event.target.value)}
                  style={{ minWidth: 320 }}
                  disabled={loadingLineage}
                  aria-label="Select dataset to trace"
                >
                  {datasets.map((dataset) => (
                    <option key={dataset.id} value={dataset.id}>
                      {datasetLabel(dataset)}
                    </option>
                  ))}
                </select>
                {selectedDataset && (
                  <div className="row wrap" style={{ gap: 6 }}>
                    <Pill tone="muted">{number(selectedDataset.row_count)} rows</Pill>
                    <Pill tone="muted">{number(selectedDataset.column_count)} columns</Pill>
                    {selectedDataset.quality_score != null && (
                      <Pill tone={selectedDataset.quality_score >= 85 ? 'success' : 'warning'}>
                        quality {selectedDataset.quality_score.toFixed(1)}
                      </Pill>
                    )}
                    <Pill tone={selectedDataset.has_cleaned ? 'success' : 'muted'}>
                      {selectedDataset.has_cleaned ? 'cleaned output' : 'original only'}
                    </Pill>
                  </div>
                )}
              </div>
              {lineage && (
                <div className="row wrap between" style={{ gap: 8 }}>
                  <span className="subtle text-sm">
                    Dataset <span className="mono">{shortId(lineage.dataset.id, 10)}</span> ·
                    uploaded {formatDateTime(lineage.dataset.created_at)}
                  </span>
                  <span className="subtle text-sm">
                    Generated {timeAgo(lineage.generated_at)}
                  </span>
                </div>
              )}
            </div>
          )}
        </Card>
      </Reveal>

      {lineageError && (
        <div className="callout warn" style={{ marginTop: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not build this lineage</strong>
            <p>{lineageError}</p>
            <Button
              variant="primary"
              size="sm"
              icon="refresh"
              onClick={() => fetchLineage(datasetId)}
              style={{ marginTop: 8 }}
            >
              Try again
            </Button>
          </div>
        </div>
      )}

      {loadingLineage && !lineage ? (
        <Card style={{ marginTop: 18 }}>
          <Skeleton lines={8} />
        </Card>
      ) : lineage ? (
        <LineageView
          lineage={lineage}
          stages={stages}
          incoming={incoming}
          outgoing={outgoing}
          category={category}
          onCategory={setCategory}
          filteredEvents={filteredEvents}
          visibleEvents={visibleEvents}
          showAllEvents={showAllEvents}
          onShowAll={() => setShowAllEvents((value) => !value)}
          onSelectNode={setSelectedNodeId}
          onSelectRun={setSelectedRun}
        />
      ) : null}

      {selectedNode && lineage && (
        <Modal
          wide
          title={`${selectedNode.label}`}
          onClose={() => setSelectedNodeId(null)}
          actions={
            <Button variant="primary" icon="close" onClick={() => setSelectedNodeId(null)}>
              Close
            </Button>
          }
        >
          <div className="stack" style={{ gap: 16 }}>
            <div className="row wrap" style={{ gap: 8 }}>
              <Pill tone={statusTone(selectedNode.status)}>{selectedNode.status}</Pill>
              <Pill tone="muted">{selectedNode.type.replace(/_/g, ' ')}</Pill>
              <Pill tone="muted">stage {selectedNode.depth + 1}</Pill>
              {selectedNode.timestamp && (
                <span className="subtle text-sm">{formatDateTime(selectedNode.timestamp)}</span>
              )}
            </div>

            <div>
              <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
                Details
              </div>
              <div className="table-wrap">
                <table className="tbl">
                  <caption className="sr-only">Node metadata</caption>
                  <tbody>
                    {metadataRows(selectedNode.metadata).map(([label, value]) => (
                      <tr key={label}>
                        <td className="td-muted text-sm" style={{ width: '38%', textTransform: 'capitalize' }}>
                          {label}
                        </td>
                        <td className="text-sm">{value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="grid" style={{ gridTemplateColumns: '1fr 1fr', gap: 14 }}>
              <div>
                <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
                  Upstream ({incoming.get(selectedNode.id)?.length ?? 0})
                </div>
                <div className="stack" style={{ gap: 6 }}>
                  {(incoming.get(selectedNode.id) ?? []).map((node) => (
                    <button
                      key={node.id}
                      type="button"
                      className="palette-item"
                      style={{ padding: '8px 10px' }}
                      onClick={() => setSelectedNodeId(node.id)}
                    >
                      <span className="palette-item-icon">
                        <Icon name={nodeIcon(node)} size={15} />
                      </span>
                      <span className="palette-item-text">
                        <span className="palette-item-label">{node.label}</span>
                        <span className="palette-item-desc">{node.subtitle}</span>
                      </span>
                    </button>
                  ))}
                  {(incoming.get(selectedNode.id)?.length ?? 0) === 0 && (
                    <span className="subtle text-sm">Origin of this lineage</span>
                  )}
                </div>
              </div>
              <div>
                <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
                  Downstream ({outgoing.get(selectedNode.id)?.length ?? 0})
                </div>
                <div className="stack" style={{ gap: 6 }}>
                  {(outgoing.get(selectedNode.id) ?? []).map((node) => (
                    <button
                      key={node.id}
                      type="button"
                      className="palette-item"
                      style={{ padding: '8px 10px' }}
                      onClick={() => setSelectedNodeId(node.id)}
                    >
                      <span className="palette-item-icon">
                        <Icon name={nodeIcon(node)} size={15} />
                      </span>
                      <span className="palette-item-text">
                        <span className="palette-item-label">{node.label}</span>
                        <span className="palette-item-desc">{node.subtitle}</span>
                      </span>
                    </button>
                  ))}
                  {(outgoing.get(selectedNode.id)?.length ?? 0) === 0 && (
                    <span className="subtle text-sm">No downstream artefacts</span>
                  )}
                </div>
              </div>
            </div>
          </div>
        </Modal>
      )}

      {selectedRun && (
        <Modal
          wide
          title={`Cleaning run ${selectedRun.run} · ${selectedRun.execution_mode}`}
          onClose={() => setSelectedRun(null)}
          actions={
            <Button variant="primary" icon="close" onClick={() => setSelectedRun(null)}>
              Close
            </Button>
          }
        >
          <TransformationDetails run={selectedRun} />
        </Modal>
      )}
    </div>
  );
}

function LineageView({
  lineage,
  stages,
  incoming,
  outgoing,
  category,
  onCategory,
  filteredEvents,
  visibleEvents,
  showAllEvents,
  onShowAll,
  onSelectNode,
  onSelectRun,
}: {
  lineage: DatasetLineage;
  stages: Array<{ depth: number; label: string; nodes: LineageNode[] }>;
  incoming: Map<string, LineageNode[]>;
  outgoing: Map<string, LineageNode[]>;
  category: 'all' | LineageCategory;
  onCategory: (category: 'all' | LineageCategory) => void;
  filteredEvents: LineageEvent[];
  visibleEvents: LineageEvent[];
  showAllEvents: boolean;
  onShowAll: () => void;
  onSelectNode: (id: string) => void;
  onSelectRun: (run: LineageTransformation) => void;
}) {
  const summary = lineage.summary;
  const delta = summary.quality_delta;
  const categories: Array<'all' | LineageCategory> = [
    'all',
    'upload',
    'processing',
    'analysis',
    'report',
  ];

  return (
    <>
      <Reveal delay={40}>
        <div className="grid grid-kpi" style={{ marginTop: 18 }}>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Processing runs</span>
              <span className="kpi-ico" style={{ color: 'var(--warning)' }}>
                <Icon name="wand" size={19} />
              </span>
            </div>
            <div className="kpi-value">{summary.processing_runs.toLocaleString()}</div>
            <span className="kpi-delta flat">
              {summary.completed_runs} completed · {summary.failed_runs} failed
            </span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Row flow</span>
              <span className="kpi-ico" style={{ color: 'var(--accent)' }}>
                <Icon name="trend-up" size={19} />
              </span>
            </div>
            <div className="kpi-value" style={{ fontSize: 24 }}>
              {number(summary.input_rows)} → {number(summary.latest_output_rows)}
            </div>
            <span className="kpi-delta flat">
              {summary.rows_removed == null
                ? 'no cleaning output yet'
                : `${summary.rows_removed.toLocaleString()} rows removed`}
            </span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Analysis runs</span>
              <span className="kpi-ico" style={{ color: 'var(--info)' }}>
                <Icon name="activity" size={19} />
              </span>
            </div>
            <div className="kpi-value">{summary.analysis_runs.toLocaleString()}</div>
            <span className="kpi-delta flat">
              {summary.profiles} profiles · {summary.rule_evaluations} rules · {summary.anomaly_runs} anomaly
            </span>
          </div>
          <div className="card kpi hover">
            <div className="kpi-top">
              <span className="kpi-label">Quality change</span>
              <span className="kpi-ico" style={{ color: 'var(--success)' }}>
                <Icon name="shield" size={19} />
              </span>
            </div>
            <div className="kpi-value">
              {delta == null ? '—' : `${delta > 0 ? '+' : ''}${delta.toFixed(1)}`}
            </div>
            <span className="kpi-delta flat">
              {summary.quality_before == null || summary.quality_after == null
                ? 'needs a completed cleaning run'
                : `${summary.quality_before.toFixed(1)} → ${summary.quality_after.toFixed(1)}`}
            </span>
          </div>
        </div>
      </Reveal>

      <Reveal delay={80}>
        <Card style={{ marginTop: 18 }}>
          <CardHead
            icon="git-branch"
            title="Lineage graph"
            sub={`${summary.nodes} nodes · ${summary.edges} relationships · ${summary.files} files`}
            action={
              <span className="subtle text-sm">
                Click any node for its full details
              </span>
            }
          />
          {stages.length === 0 ? (
            <EmptyState
              icon="git-branch"
              title="No lineage stages"
              message="This dataset has no recorded processing stages yet."
            />
          ) : (
            <div className="lineage-canvas">
              {stages.map((stage, index) => (
                <div className="lineage-column" key={stage.depth}>
                  <div className="lineage-column-head">
                    <span className="dot" />
                    {index + 1}. {stage.label}
                    <span className="subtle" style={{ marginLeft: 'auto', fontWeight: 500 }}>
                      {stage.nodes.length}
                    </span>
                  </div>
                  {stage.nodes.map((node) => {
                    const parents = incoming.get(node.id) ?? [];
                    const kind = KIND_META[String(node.metadata.kind ?? '')];
                    return (
                      <button
                        key={node.id}
                        type="button"
                        className="lineage-node"
                        onClick={() => onSelectNode(node.id)}
                      >
                        <div className="lineage-node-top">
                          <span className={`lineage-node-ico ${node.type}`}>
                            <Icon name={nodeIcon(node)} size={15} />
                          </span>
                          <Pill tone={statusTone(node.status)}>{node.status}</Pill>
                        </div>
                        <div className="lineage-node-label">{node.label}</div>
                        <div className="lineage-node-sub">{node.subtitle}</div>
                        {kind && (
                          <div style={{ marginTop: 8 }}>
                            <Pill tone={kind.tone}>{kind.label}</Pill>
                          </div>
                        )}
                        {parents.length > 0 && (
                          <div className="lineage-parents">
                            from {parents.slice(0, 2).map((parent) => parent.label).join(', ')}
                            {parents.length > 2 ? ` +${parents.length - 2}` : ''}
                          </div>
                        )}
                        {node.timestamp && (
                          <div className="lineage-node-foot">
                            <span className="subtle text-sm">{timeAgo(node.timestamp)}</span>
                            <Icon name="arrow-right" size={13} style={{ color: 'var(--subtle)' }} />
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              ))}
            </div>
          )}
        </Card>
      </Reveal>

      <Reveal delay={120}>
        <Card style={{ marginTop: 18 }}>
          <CardHead
            icon="clock"
            title="Processing history"
            sub={`${summary.events} recorded events, newest first — generated from real records`}
            action={
              <div className="seg" role="group" aria-label="Filter processing history by category">
                {categories.map((item) => {
                  const count =
                    item === 'all'
                      ? summary.events
                      : summary.category_counts[item] ?? 0;
                  return (
                    <button
                      key={item}
                      type="button"
                      className={`seg-btn ${category === item ? 'on' : ''}`}
                      aria-pressed={category === item}
                      onClick={() => onCategory(item)}
                    >
                      {item === 'all' ? 'All' : CATEGORY_META[item].label}
                      <span className="seg-count">{count}</span>
                    </button>
                  );
                })}
              </div>
            }
          />
          {filteredEvents.length === 0 ? (
            <EmptyState
              icon="clock"
              title="No events in this category"
              message="Choose another category or run a processing step for this dataset."
            />
          ) : (
            <>
              <div className="timeline">
                {visibleEvents.map((event) => {
                  const meta = CATEGORY_META[event.category] ?? CATEGORY_META.analysis;
                  return (
                    <div className="timeline-item" key={event.id}>
                      <div
                        className={`timeline-dot ${event.category === 'upload' ? 'dataset' : event.category === 'processing' ? 'job' : event.category === 'report' ? 'report' : ''}`}
                        style={
                          event.category === 'analysis'
                            ? { background: 'var(--info-soft)', color: 'var(--info)' }
                            : undefined
                        }
                      >
                        <Icon name={meta.icon} size={14} />
                      </div>
                      <div className="timeline-body">
                        <div className="row wrap between" style={{ gap: 8 }}>
                          <div>
                            <div className="td-strong text-sm">{event.title}</div>
                            <div className="muted text-sm">{event.description}</div>
                          </div>
                          <div className="row" style={{ gap: 6 }}>
                            <Pill tone={statusTone(event.status)}>{event.status}</Pill>
                            <span className="subtle text-sm">{formatDateTime(event.timestamp)}</span>
                          </div>
                        </div>
                        {event.node_id && (
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            style={{ marginTop: 6 }}
                            onClick={() => event.node_id && onSelectNode(event.node_id)}
                          >
                            <Icon name="eye" size={13} /> Inspect node
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
              {filteredEvents.length > 20 && (
                <div className="row" style={{ marginTop: 10, justifyContent: 'center' }}>
                  <Button variant="ghost" size="sm" onClick={onShowAll}>
                    {showAllEvents ? 'Show latest 20' : `Show all ${filteredEvents.length} events`}
                  </Button>
                </div>
              )}
            </>
          )}
        </Card>
      </Reveal>

      <Reveal delay={160}>
        <Card style={{ marginTop: 18 }}>
          <CardHead
            icon="layers"
            title="Transformations"
            sub="What each cleaning run actually changed in the data"
          />
          {lineage.transformations.length === 0 ? (
            <EmptyState
              icon="wand"
              title="No cleaning runs recorded"
              message="Start a cleaning job to capture row changes, quarantine counts and quality deltas here."
            />
          ) : (
            <div className="table-wrap" style={{ border: 'none' }}>
              <table className="tbl">
                <caption className="sr-only">Cleaning transformations with status, row changes and quality delta</caption>
                <thead>
                  <tr>
                    <th scope="col">Run</th>
                    <th scope="col">Status</th>
                    <th scope="col">Mode</th>
                    <th scope="col">Rows in → out</th>
                    <th scope="col">Removed</th>
                    <th scope="col">Duplicates</th>
                    <th scope="col">Quarantined</th>
                    <th scope="col">Quality Δ</th>
                    <th scope="col" style={{ textAlign: 'right' }}>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {lineage.transformations.map((run) => (
                    <tr key={run.job_id}>
                      <td className="td-strong text-sm">Run {run.run}</td>
                      <td>
                        <Pill tone={statusTone(run.status)}>{run.status}</Pill>
                      </td>
                      <td>
                        <Pill tone={run.mode === run.execution_mode ? 'muted' : 'warning'}>
                          {run.execution_mode}
                        </Pill>
                      </td>
                      <td className="td-muted text-sm">
                        {number(run.rows_in)} → {number(run.rows_out)}
                      </td>
                      <td className="td-muted text-sm">{number(run.rows_removed)}</td>
                      <td className="td-muted text-sm">{number(run.duplicates_removed)}</td>
                      <td className="td-muted text-sm">{number(run.quarantined_records)}</td>
                      <td>
                        {run.quality_delta == null ? (
                          <span className="subtle text-sm">—</span>
                        ) : (
                          <Pill tone={run.quality_delta >= 0 ? 'success' : 'danger'}>
                            {run.quality_delta > 0 ? '+' : ''}
                            {run.quality_delta.toFixed(1)}
                          </Pill>
                        )}
                      </td>
                      <td>
                        <div className="row-actions">
                          <button
                            className="icon-btn"
                            style={{ width: 30, height: 30 }}
                            title="View transformation details"
                            aria-label={`View details for run ${run.run}`}
                            onClick={() => onSelectRun(run)}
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
        </Card>
      </Reveal>

      <div className="grid grid-main" style={{ marginTop: 18 }}>
        <Reveal delay={200}>
          <Card>
            <CardHead
              icon="database"
              title="Files"
              sub={`${lineage.files.filter((file) => file.exists).length}/${lineage.files.length} present on disk`}
            />
            <FilesTable files={lineage.files} />
          </Card>
        </Reveal>

        <Reveal delay={240}>
          <Card>
            <CardHead
              icon="cpu"
              title="Analyses & reports"
              sub="Attach to the exact file version they were computed from"
            />
            <Artefacts
              analyses={lineage.analyses}
              reports={lineage.reports}
              onSelectNode={onSelectNode}
            />
          </Card>
        </Reveal>
      </div>
    </>
  );
}

function FilesTable({ files }: { files: LineageFile[] }) {
  if (files.length === 0) {
    return (
      <EmptyState
        icon="file"
        title="No files recorded"
        message="The original upload was not found in storage."
      />
    );
  }
  return (
    <div className="table-wrap" style={{ border: 'none' }}>
      <table className="tbl">
        <caption className="sr-only">Recorded lineage files with kind, rows, size and availability</caption>
        <thead>
          <tr>
            <th scope="col">File</th>
            <th scope="col">Kind</th>
            <th scope="col">Rows</th>
            <th scope="col">Size</th>
            <th scope="col">State</th>
          </tr>
        </thead>
        <tbody>
          {files.map((file) => (
            <tr key={file.id}>
              <td>
                <div className="td-strong text-sm" style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  {file.name ?? '—'}
                </div>
                <div className="subtle text-sm">{file.modified_at ? timeAgo(file.modified_at) : 'not on disk'}</div>
              </td>
              <td>
                <Pill tone={file.kind === 'quarantine' ? 'danger' : file.kind === 'cleaned' ? 'success' : 'info'}>
                  {file.kind}
                </Pill>
              </td>
              <td className="td-muted text-sm">{number(file.rows)}</td>
              <td className="td-muted text-sm">{formatBytes(file.size_bytes)}</td>
              <td>
                <Pill tone={file.exists ? 'success' : 'danger'}>
                  {file.exists ? 'available' : 'missing'}
                </Pill>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Artefacts({
  analyses,
  reports,
  onSelectNode,
}: {
  analyses: LineageAnalysis[];
  reports: LineageReport[];
  onSelectNode: (id: string) => void;
}) {
  if (analyses.length === 0 && reports.length === 0) {
    return (
      <EmptyState
        icon="activity"
        title="No analyses or reports yet"
        message="Run profiling, quality rules, anomaly detection or generate a report to extend this lineage."
      />
    );
  }
  return (
    <div className="stack" style={{ gap: 8 }}>
      {analyses.map((analysis) => {
        const kind = KIND_META[analysis.kind] ?? KIND_META.profile;
        return (
          <button
            key={analysis.node_id}
            type="button"
            className="palette-item"
            style={{ padding: '8px 10px' }}
            onClick={() => onSelectNode(analysis.node_id)}
          >
            <span className="palette-item-icon">
              <Icon name={kind.icon} size={15} />
            </span>
            <span className="palette-item-text">
              <span className="palette-item-label">{analysis.title}</span>
              <span className="palette-item-desc">
                {analysis.source} · {formatDateTime(analysis.timestamp)}
              </span>
            </span>
            <Pill tone={kind.tone}>{kind.label}</Pill>
          </button>
        );
      })}
      {reports.map((report) => (
        <button
          key={report.node_id}
          type="button"
          className="palette-item"
          style={{ padding: '8px 10px' }}
          onClick={() => onSelectNode(report.node_id)}
        >
          <span className="palette-item-icon">
            <Icon name="file" size={15} />
          </span>
          <span className="palette-item-text">
            <span className="palette-item-label">
              {report.report_type} report · {report.format.toUpperCase()}
            </span>
            <span className="palette-item-desc">{formatDateTime(report.created_at)}</span>
          </span>
          <Pill tone={report.exists ? 'success' : 'danger'}>
            {report.exists ? formatBytes(report.size_bytes) : 'missing'}
          </Pill>
        </button>
      ))}
    </div>
  );
}

function TransformationDetails({ run }: { run: LineageTransformation }) {
  const qualityBefore =
    run.quality_after != null && run.quality_delta != null
      ? run.quality_after - run.quality_delta
      : null;
  const counts: Array<[string, string]> = [
    ['Rows in', number(run.rows_in)],
    ['Rows out', number(run.rows_out)],
    ['Rows removed', number(run.rows_removed)],
    ['Duplicates removed', number(run.duplicates_removed)],
    ['Empty rows removed', number(run.empty_rows_removed)],
    ['Missing values handled', number(run.missing_values_handled)],
    ['Invalid dates', number(run.invalid_dates)],
    ['Invalid numeric', number(run.invalid_numeric)],
    ['Invalid categorical', number(run.invalid_categorical)],
    ['Quarantined records', number(run.quarantined_records)],
    ['Quality before', qualityBefore == null ? '—' : qualityBefore.toFixed(1)],
    ['Quality after', run.quality_after == null ? '—' : run.quality_after.toFixed(1)],
    ['Duration', run.duration_seconds == null ? '—' : `${run.duration_seconds}s`],
    ['Hadoop application', run.hadoop_app_id ?? '—'],
  ];
  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="row wrap" style={{ gap: 8 }}>
        <Pill tone={statusTone(run.status)}>{run.status}</Pill>
        <Pill tone="muted">requested {run.mode}</Pill>
        <Pill tone={run.mode === run.execution_mode ? 'muted' : 'warning'}>
          executed {run.execution_mode}
        </Pill>
        {run.completed_at && (
          <span className="subtle text-sm">{formatDateTime(run.completed_at)}</span>
        )}
      </div>

      {run.error && (
        <div className="callout warn">
          <Icon name="alert" size={17} />
          <div>
            <strong>Processing error</strong>
            <p>{run.error}</p>
          </div>
        </div>
      )}

      <div className="table-wrap">
        <table className="tbl">
          <caption className="sr-only">Transformation metrics for this run</caption>
          <tbody>
            {counts.map(([label, value]) => (
              <tr key={label}>
                <td className="td-muted text-sm" style={{ width: '45%' }}>
                  {label}
                </td>
                <td className="text-sm">{value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div>
        <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
          Operations applied
        </div>
        {run.operations.length === 0 ? (
          <span className="subtle text-sm">No operations recorded for this run.</span>
        ) : (
          <div className="row wrap" style={{ gap: 6 }}>
            {run.operations.map((operation) => (
              <Pill key={operation} tone="warning">
                {operation}
              </Pill>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
