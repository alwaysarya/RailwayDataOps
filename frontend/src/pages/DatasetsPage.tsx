import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, type Dataset, type PreviewData } from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon } from '../components/Icons';
import { Button, Card, EmptyState, Modal, Pill, Skeleton, statusTone, type PillTone } from '../components/ui';
import { DataProfile } from '../components/DataProfile';
import { shortId } from '../utils/format';

function triggerDownload(url: string) {
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

const STATUS_FILTERS = ['all', 'uploaded', 'processing', 'completed', 'failed'] as const;

export function DatasetsPage() {
  const { toast, navigate, searchQuery } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState(searchQuery);
  const [statusFilter, setStatusFilter] = useState<(typeof STATUS_FILTERS)[number]>('all');
  const [confirm, setConfirm] = useState<Dataset | null>(null);

  const [view, setView] = useState<Dataset | null>(null);
  const [profileTarget, setProfileTarget] = useState<Dataset | null>(null);
  const [full, setFull] = useState<Dataset | null>(null);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [previewSource, setPreviewSource] = useState<'original' | 'cleaned'>('original');
  const [viewLoading, setViewLoading] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setDatasets(await api.listDatasets());
    } catch (err) {
      setDatasets([]);
      toast((err as Error).message, 'error');
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    setSearch(searchQuery);
  }, [searchQuery]);

  const openView = async (ds: Dataset) => {
    setView(ds);
    setFull(ds);
    setPreview(null);
    setPreviewSource(ds.has_cleaned ? 'cleaned' : 'original');
    setViewLoading(true);
    try {
      const data = await api.getDataset(ds.id);
      if (data) setFull(data);
    } catch (err) {
      toast((err as Error).message, 'error');
    } finally {
      setViewLoading(false);
    }
  };

  useEffect(() => {
    if (!view) return;
    let alive = true;
    setPreviewLoading(true);
    api
      .getDatasetPreview(view.id, { limit: 25, source: previewSource })
      .then((data) => {
        if (alive) setPreview(data);
      })
      .catch((err) => {
        if (alive) {
          setPreview(null);
          toast((err as Error).message, 'error');
        }
      })
      .finally(() => {
        if (alive) setPreviewLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [view, previewSource, toast]);

  const filtered = useMemo(() => {
    return datasets.filter((d) => {
      const matchesStatus = statusFilter === 'all' || d.status === statusFilter;
      const q = search.toLowerCase();
      const matchesSearch =
        !q ||
        d.name?.toLowerCase().includes(q) ||
        d.original_filename?.toLowerCase().includes(q) ||
        d.id?.toLowerCase().includes(q);
      return matchesStatus && matchesSearch;
    });
  }, [datasets, search, statusFilter]);

  const doDelete = async () => {
    if (!confirm) return;
    const target = confirm;
    setConfirm(null);
    try {
      await api.deleteDataset(target.id);
      if (view?.id === target.id) setView(null);
      toast(`"${target.name}" deleted`, 'success');
      await load();
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const stats = [
    { label: 'Total', value: datasets.length, tone: 'muted' as const },
    { label: 'Completed', value: datasets.filter((d) => d.status === 'completed').length, tone: 'success' as const },
    { label: 'Processing', value: datasets.filter((d) => d.status === 'processing').length, tone: 'running' as const },
    { label: 'Uploaded', value: datasets.filter((d) => d.status === 'uploaded').length, tone: 'info' as const },
    { label: 'Failed', value: datasets.filter((d) => d.status === 'failed').length, tone: 'danger' as const },
  ];

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="database" size={14} /> Workspace
          </span>
          <h1>Datasets</h1>
          <p className="sub">Browse, inspect and manage every dataset ingested into the platform.</p>
        </div>
        <div className="row wrap">
          <Button variant="ghost" icon="refresh" onClick={load} disabled={loading}>
            Refresh
          </Button>
          <Button variant="primary" icon="plus" onClick={() => navigate('upload')}>
            New dataset
          </Button>
        </div>
      </div>

      <Reveal>
        <div className="stat-strip mb-3">
          {stats.map((s) => (
            <div key={s.label} className="stat-chip">
              <Pill tone={s.tone}>{s.label}</Pill>
              <span className="stat-value">{s.value}</span>
            </div>
          ))}
        </div>
      </Reveal>

      <Reveal delay={80}>
        <Card pad={false}>
          <div style={{ padding: '20px 20px 14px' }} className="row wrap between">
            <div className="searchbox" style={{ flex: '1 1 260px', maxWidth: 380 }}>
              <Icon name="search" size={17} />
              <input
                placeholder="Search by name, file or id…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Search datasets"
              />
            </div>
            <div className="select-wrap" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Icon name="filter" size={16} style={{ color: 'var(--subtle)' }} />
              <select
                className="select"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as any)}
                style={{ width: 160 }}
                aria-label="Filter datasets by status"
              >
                {STATUS_FILTERS.map((s) => (
                  <option key={s} value={s}>
                    {s === 'all' ? 'All statuses' : s}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {loading ? (
            <div style={{ padding: 24 }}>
              <Skeleton lines={5} />
            </div>
          ) : filtered.length === 0 ? (
            <EmptyState
              icon="database"
              title={datasets.length === 0 ? 'No datasets yet' : 'No datasets match your filters'}
              message={
                datasets.length === 0
                  ? 'Upload a CSV file to start the quality pipeline.'
                  : 'Try a different search or status filter.'
              }
              action={
                <Button variant="primary" icon="upload" onClick={() => navigate('upload')}>
                  Upload dataset
                </Button>
              }
            />
          ) : (
            <div style={{ overflowX: 'auto', borderRadius: 14, border: 'none' }}>
              <table className="tbl">
                <caption className="sr-only">Datasets with row count, column count, quality score and status</caption>
                <thead>
                  <tr>
                    <th scope="col">Dataset</th>
                    <th scope="col">Rows</th>
                    <th scope="col">Columns</th>
                    <th scope="col">Quality</th>
                    <th scope="col">Status</th>
                    <th scope="col" style={{ textAlign: 'right' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((ds, i) => (
                    <tr
                      key={ds.id}
                      style={{ animation: `pageIn 0.4s var(--ease) both`, animationDelay: `${i * 45}ms` }}
                    >
                      <td>
                        <div className="row" style={{ gap: 10 }}>
                          <div className="card-ico" style={{ width: 34, height: 34, flex: '0 0 34px' }}>
                            <Icon name="file" size={16} />
                          </div>
                          <div style={{ minWidth: 0 }}>
                            <div className="td-strong truncate" style={{ maxWidth: 260 }}>
                              {ds.name || 'Untitled dataset'}
                            </div>
                            <div className="td-muted truncate" style={{ maxWidth: 260 }}>
                              {ds.original_filename} · {shortId(ds.id, 6)}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="mono">{ds.row_count?.toLocaleString()}</td>
                      <td className="mono">{ds.column_count ?? '—'}</td>
                      <td>
                        {ds.quality_score != null ? (
                          <div className="row" style={{ gap: 8 }}>
                            <div className="progress" style={{ width: 60, flex: '0 0 60px' }}>
                              <div
                                className="bar"
                                style={{
                                  width: `${Math.max(0, Math.min(100, ds.quality_score))}%`,
                                  background: qualityColor(ds.quality_score),
                                }}
                              />
                            </div>
                            <span className="text-sm td-strong">{ds.quality_score.toFixed(0)}%</span>
                          </div>
                        ) : (
                          <span className="subtle">—</span>
                        )}
                      </td>
                      <td>
                        <Pill tone={statusTone(ds.status)}>{ds.status}</Pill>
                      </td>
                      <td>
                        <div className="row-actions">
                          <button
                            className="icon-btn"
                            style={{ width: 32, height: 32 }}
                            title="Data profile"
                            aria-label={`Open data profile for ${ds.name}`}
                            onClick={() => setProfileTarget(ds)}
                          >
                            <Icon name="activity" size={15} />
                          </button>
                          <button
                            className="icon-btn"
                            style={{ width: 32, height: 32 }}
                            title="View details"
                            aria-label={`View details for ${ds.name}`}
                            onClick={() => openView(ds)}
                          >
                            <Icon name="eye" size={15} />
                          </button>
                          <button
                            className="icon-btn"
                            style={{ width: 32, height: 32 }}
                            title="Download original"
                            aria-label={`Download original file for ${ds.name}`}
                            disabled={!ds.has_original}
                            onClick={() => triggerDownload(api.datasetDownloadUrl(ds.id, 'original'))}
                          >
                            <Icon name="download" size={15} />
                          </button>
                          <button
                            className="icon-btn"
                            style={{ width: 32, height: 32, color: 'var(--danger)' }}
                            title="Delete"
                            aria-label={`Delete ${ds.name}`}
                            onClick={() => setConfirm(ds)}
                          >
                            <Icon name="trash" size={15} />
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

      {view && (
        <Modal
          title={full?.name ?? view.name}
          onClose={() => setView(null)}
          actions={
            <>
              <Button
                variant="ghost"
                icon="download"
                disabled={!full?.has_original}
                onClick={() => triggerDownload(api.datasetDownloadUrl(view.id, 'original'))}
              >
                Original
              </Button>
              <Button
                variant="ghost"
                icon="download"
                disabled={!full?.has_cleaned}
                onClick={() => triggerDownload(api.datasetDownloadUrl(view.id, 'cleaned'))}
              >
                Cleaned
              </Button>
              <Button
                variant="ghost"
                icon="activity"
                onClick={() => {
                  setProfileTarget(full ?? view);
                  setView(null);
                }}
              >
                Profile
              </Button>
              <Button variant="primary" icon="close" onClick={() => setView(null)}>
                Close
              </Button>
            </>
          }
        >
          {viewLoading ? (
            <Skeleton lines={4} />
          ) : (
            <div className="stack" style={{ gap: 12 }}>
              <div className="row wrap" style={{ gap: 18 }}>
                <Meta label="File" value={full?.original_filename ?? '—'} />
                <Meta label="Rows" value={(full?.row_count ?? 0).toLocaleString()} />
                <Meta label="Columns" value={String(full?.column_count ?? 0)} />
                <Meta label="Status" value={<Pill tone={statusTone(full?.status)}>{full?.status ?? '—'}</Pill>} />
                <Meta label="Encoding" value={full?.encoding ?? '—'} />
                <Meta label="Delimiter" value={full?.delimiter === '\t' ? 'tab' : full?.delimiter ?? '—'} />
              </div>

              {full?.quality && (
                <>
                  <div className="row between" style={{ borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                    <span className="td-strong">Quality metrics</span>
                    <Pill tone="info">{full.quality.quality_score.toFixed(2)}%</Pill>
                  </div>
                  <div className="grid grid-3" style={{ gap: 10 }}>
                    <Meta label="Missing cells" value={full.quality.missing_values.toLocaleString()} />
                    <Meta label="Duplicate rows" value={full.quality.duplicate_records.toLocaleString()} />
                    <Meta label="Invalid dates" value={full.quality.invalid_dates.toLocaleString()} />
                    <Meta label="Invalid numeric" value={full.quality.invalid_numeric.toLocaleString()} />
                    <Meta label="Invalid categorical" value={full.quality.invalid_categorical.toLocaleString()} />
                    <Meta label="Completeness" value={`${full.quality.completeness}%`} />
                  </div>
                </>
              )}

              <div className="row between" style={{ borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                <span className="td-strong">Data preview</span>
                <div className="row" style={{ gap: 6 }}>
                  <button
                    className={`btn btn-sm ${previewSource === 'original' ? 'btn-primary' : 'btn-ghost'}`}
                    onClick={() => setPreviewSource('original')}
                  >
                    Original
                  </button>
                  <button
                    className={`btn btn-sm ${previewSource === 'cleaned' ? 'btn-primary' : 'btn-ghost'}`}
                    onClick={() => setPreviewSource('cleaned')}
                    disabled={!full?.has_cleaned}
                  >
                    Cleaned
                  </button>
                </div>
              </div>

              {previewLoading ? (
                <Skeleton lines={4} />
              ) : !preview ? (
                <EmptyState icon="file" title="No preview available" message="This source could not be previewed." />
              ) : (
                <div className="table-wrap" style={{ maxHeight: 280, overflow: 'auto' }} data-lenis-prevent>
                  <table className="tbl">
                    <caption className="sr-only">Data preview with the first rows of this dataset</caption>
                    <thead>
                      <tr>
                        {preview.columns.map((c) => (
                          <th scope="col" key={c}>{c}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {preview.rows.map((row, i) => (
                        <tr key={i}>
                          {preview.columns.map((c) => (
                            <td key={c} className="text-sm">
                              {String(row[c] ?? '') || <span className="subtle">—</span>}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="subtle text-sm">
                Showing {preview?.preview_rows ?? 0} of {preview?.total_rows?.toLocaleString() ?? 0} rows from{' '}
                {preview?.source ?? previewSource} data.
              </div>
            </div>
          )}
        </Modal>
      )}

      {profileTarget && (
        <Modal
          wide
          title={`Data profile · ${profileTarget.name || profileTarget.original_filename}`}
          onClose={() => setProfileTarget(null)}
          actions={
            <Button variant="primary" icon="close" onClick={() => setProfileTarget(null)}>
              Close
            </Button>
          }
        >
          <DataProfile datasetId={profileTarget.id} hasCleaned={profileTarget.has_cleaned} />
        </Modal>
      )}

      {confirm && (
        <Modal
          title="Delete dataset"
          onClose={() => setConfirm(null)}
          actions={
            <>
              <Button variant="ghost" onClick={() => setConfirm(null)}>
                Cancel
              </Button>
              <Button variant="danger" icon="trash" onClick={doDelete}>
                Delete
              </Button>
            </>
          }
        >
          <p>
            Are you sure you want to delete <strong>{confirm.name}</strong>? This also removes its cleaned
            output and reports and cannot be undone.
          </p>
        </Modal>
      )}
    </div>
  );
}

function Meta({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <div className="subtle" style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
        {label}
      </div>
      <div className="td-strong text-sm" style={{ marginTop: 2 }}>
        {value}
      </div>
    </div>
  );
}

function qualityColor(score: number): string {
  if (score >= 95) return 'var(--success)';
  if (score >= 88) return 'var(--warning)';
  return 'var(--danger)';
}