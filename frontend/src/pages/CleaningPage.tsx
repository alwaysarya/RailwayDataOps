import { useCallback, useEffect, useState } from 'react';
import { api, type CleaningPreview, type Dataset } from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon, type IconName } from '../components/Icons';
import { Button, Card, CardHead, EmptyState, Pill, Skeleton, statusTone } from '../components/ui';
import { datasetLabel, formatDate, shortId } from '../utils/format';

interface Rule {
  id: string;
  name: string;
  desc: string;
  icon: IconName;
  on: boolean;
}

const DEFAULT_RULES: Rule[] = [
  { id: 'remove_duplicates', name: 'Remove Duplicates', desc: 'Drop fully duplicate rows', icon: 'layers', on: true },
  { id: 'normalize_whitespace', name: 'Trim Whitespace', desc: 'Clean leading/trailing spaces', icon: 'wand', on: true },
  { id: 'drop_empty_rows', name: 'Drop Empty Rows', desc: 'Remove rows that are entirely empty', icon: 'trash', on: true },
  { id: 'status_normalize', name: 'Normalize Status', desc: 'Canonicalise train status values', icon: 'check-circle', on: true },
  { id: 'fill_nulls', name: 'Handle Nulls', desc: 'Fill numeric nulls with 0 and text with Unknown', icon: 'alert', on: false },
  { id: 'quarantine_invalid', name: 'Remove Invalid Rows', desc: 'Move invalid rows to quarantine output', icon: 'shield', on: false },
];

function buildConfig(rules: Rule[]): Record<string, unknown> {
  const on = (id: string) => !!rules.find((r) => r.id === id)?.on;
  return {
    remove_duplicates: on('remove_duplicates'),
    normalize_whitespace: on('normalize_whitespace'),
    drop_empty_rows: on('drop_empty_rows'),
    status_normalize: on('status_normalize'),
    invalid_policy: on('quarantine_invalid') ? 'remove' : 'mark',
    numeric_missing: on('fill_nulls') ? 'zero' : 'leave',
    text_missing: on('fill_nulls') ? 'Unknown' : 'leave',
    date_missing: 'leave',
  };
}

export function CleaningPage() {
  const { toast, navigate } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState('');
  const [rules, setRules] = useState<Rule[]>(DEFAULT_RULES);
  const [preview, setPreview] = useState<CleaningPreview | null>(null);
  const [busyPreview, setBusyPreview] = useState(false);
  const [busyJob, setBusyJob] = useState(false);
  const [mode, setMode] = useState<'local' | 'hadoop'>('local');
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.listDatasets();
      setDatasets(list);
      setSelected((prev) => (prev && list.some((d) => d.id === prev) ? prev : list[0]?.id ?? ''));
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

  const toggle = (id: string) =>
    setRules((prev) => prev.map((r) => (r.id === id ? { ...r, on: !r.on } : r)));

  const runPreview = async () => {
    if (!selected) return;
    setBusyPreview(true);
    setError(null);
    setPreview(null);
    try {
      const result = await api.previewCleaning(selected, buildConfig(rules));
      setPreview(result);
      toast('Cleaning preview computed', 'success');
    } catch (err) {
      setError((err as Error).message);
      toast((err as Error).message, 'error');
    } finally {
      setBusyPreview(false);
    }
  };

  const runJob = async () => {
    if (!selected) return;
    setBusyJob(true);
    setError(null);
    try {
      const job = await api.startJob(selected, buildConfig(rules), mode);
      toast(`Job ${job.id.slice(0, 8)} started in ${mode} mode`, 'success');
      navigate('jobs');
    } catch (err) {
      setError((err as Error).message);
      toast((err as Error).message, 'error');
    } finally {
      setBusyJob(false);
    }
  };

  const selectedDs = datasets.find((d) => d.id === selected);
  const summary = preview?.summary;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="wand" size={14} /> Workspace
          </span>
          <h1>Data Cleaning</h1>
          <p className="sub">Compose cleaning rules, preview their real impact and launch a processing job.</p>
        </div>
        <div className="row wrap">
          <Button variant="ghost" icon="refresh" onClick={load} disabled={loading}>
            Refresh
          </Button>
        </div>
      </div>

      <div className="stage-rail mb-3">
        <div className="stage-card lit">
          <span className="sc-num">1</span>
          <span className="sc-name">Select dataset</span>
          <span className="sc-desc">Choose the uploaded CSV to transform</span>
        </div>
        <div className={`stage-card ${selected ? 'lit' : ''}`}>
          <span className="sc-num">2</span>
          <span className="sc-name">Compose rules</span>
          <span className="sc-desc">Toggle duplicates, trimming, dates and more</span>
        </div>
        <div className="stage-card lit">
          <span className="sc-num">3</span>
          <span className="sc-name">Preview &amp; run</span>
          <span className="sc-desc">Review the real impact, then launch the job</span>
        </div>
      </div>

      {loading ? (
        <Card>
          <Skeleton lines={3} />
        </Card>
      ) : datasets.length === 0 ? (
        <Card>
          <EmptyState
            icon="database"
            title="No datasets to clean"
            message="Upload a CSV dataset first, then return here to clean it."
            action={
              <Button variant="primary" icon="upload" onClick={() => navigate('upload')}>
                Upload dataset
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="grid grid-main">
          <Reveal>
            <Card>
              <CardHead icon="database" title="1 · Select Dataset" sub="Choose the dataset to clean" />
              <div className="field" style={{ marginBottom: 22 }}>
                <select
                  className="select"
                  value={selected}
                  onChange={(e) => setSelected(e.target.value)}
                  aria-label="Select dataset to clean"
                >
                  {datasets.map((ds) => (
                    <option key={ds.id} value={ds.id}>
                      {datasetLabel(ds)} · {ds.row_count?.toLocaleString()} rows
                    </option>
                  ))}
                </select>
              </div>

              <CardHead icon="wand" title="2 · Cleaning Rules" sub="Toggle the transformations to apply" />
              <div className="rule-grid">
                {rules.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    className={`rule ${r.on ? 'on' : ''}`}
                    aria-pressed={r.on}
                    onClick={() => toggle(r.id)}
                  >
                    <span className="check">{r.on && <Icon name="check" size={13} stroke={3} />}</span>
                    <span style={{ color: r.on ? 'var(--accent)' : 'var(--subtle)' }}>
                      <Icon name={r.icon} size={17} />
                    </span>
                    <div>
                      <div className="rule-name">{r.name}</div>
                      <div className="rule-desc">{r.desc}</div>
                    </div>
                  </button>
                ))}
              </div>

              <div className="field" style={{ marginTop: 16 }}>
                <label>Processing mode</label>
                <select
                  className="select"
                  value={mode}
                  onChange={(e) => setMode(e.target.value as any)}
                  aria-label="Select processing mode"
                >
                  <option value="local">Local (pandas)</option>
                  <option value="hadoop">Hadoop Streaming</option>
                </select>
                <div className="subtle text-sm mt-1">
                  Hadoop jobs fall back to the local pandas pipeline when the cluster is unavailable.
                </div>
              </div>

              {error && (
                <div className="row mt-2" style={{ gap: 8 }}>
                  <Icon name="alert" size={16} style={{ color: 'var(--danger)' }} />
                  <span className="text-sm" style={{ color: 'var(--danger)' }}>
                    {error}
                  </span>
                </div>
              )}

              <Button
                variant="primary"
                icon="play"
                block
                onClick={runPreview}
                disabled={busyPreview || !selected}
              >
                {busyPreview ? 'Computing preview…' : 'Preview cleaning impact'}
              </Button>
            </Card>
          </Reveal>

          <Reveal delay={120}>
            <div className="stack">
              <Card>
                <CardHead icon="target" title="Impact Preview" sub="Computed on the real dataset" />
                {!preview ? (
                  <div className="empty" style={{ padding: '32px 12px' }}>
                    <div className="e-ico">
                      <Icon name="target" size={28} />
                    </div>
                    <h3>No preview yet</h3>
                    <p>Select rules and run a preview to see the exact impact.</p>
                  </div>
                ) : (
                  <div className="stack" style={{ gap: 14 }}>
                    <div className="diff">
                      <div className="diff-cell">
                        <div className="dc-label">Rows before</div>
                        <div className="dc-value">{(summary?.original_records ?? 0).toLocaleString()}</div>
                      </div>
                      <div className="diff-arrow" aria-hidden="true">
                        <Icon name="arrow-right" size={18} />
                      </div>
                      <div className="diff-cell after">
                        <div className="dc-label">Rows after</div>
                        <div className="dc-value">{(summary?.cleaned_records ?? 0).toLocaleString()}</div>
                      </div>
                    </div>
                    <PreviewRow label="Rows before" value={(summary?.original_records ?? 0).toLocaleString()} />
                    <PreviewRow
                      label="Rows after"
                      value={(summary?.cleaned_records ?? 0).toLocaleString()}
                      tone="success"
                    />
                    <PreviewRow
                      label="Duplicates removed"
                      value={(summary?.duplicates_removed ?? 0).toLocaleString()}
                      tone="warning"
                    />
                    <PreviewRow
                      label="Empty rows removed"
                      value={(summary?.empty_rows_removed ?? 0).toLocaleString()}
                      tone="warning"
                    />
                    <PreviewRow
                      label="Missing values handled"
                      value={(summary?.missing_values_handled ?? 0).toLocaleString()}
                      tone="info"
                    />
                    <PreviewRow
                      label="Quarantined records"
                      value={(preview.quarantine_count ?? 0).toLocaleString()}
                      tone="info"
                    />
                    <div className="row between">
                      <span className="muted text-sm">Quality after</span>
                      <span className="td-strong">
                        {summary?.quality_after?.quality_score != null
                          ? `${summary.quality_after.quality_score.toFixed(2)}%`
                          : '—'}
                      </span>
                    </div>
                    <div className="row" style={{ gap: 10, marginTop: 6 }}>
                      <Button variant="primary" icon="play" onClick={runJob} disabled={busyJob}>
                        {busyJob ? 'Starting…' : 'Run cleaning job'}
                      </Button>
                      <Button variant="ghost" onClick={() => setPreview(null)}>
                        Clear
                      </Button>
                    </div>
                  </div>
                )}
              </Card>

              {selectedDs && (
                <Card>
                  <CardHead icon="file" title="Dataset info" sub="Everything known about the selected upload" />
                  <div className="stack" style={{ gap: 12 }}>
                    <InfoRow label="Name" value={selectedDs.name || 'Untitled dataset'} />
                    <InfoRow label="ID" value={<span className="mono">{shortId(selectedDs.id, 10)}</span>} />
                    <InfoRow label="File" value={selectedDs.original_filename || '—'} />
                    <InfoRow label="Uploaded" value={formatDate(selectedDs.created_at)} />
                    <InfoRow label="Rows / columns" value={`${selectedDs.row_count?.toLocaleString() ?? 0} / ${selectedDs.column_count ?? 0}`} />
                    <InfoRow
                      label="Status"
                      value={<Pill tone={statusTone(selectedDs.status)}>{selectedDs.status}</Pill>}
                    />
                    <InfoRow
                      label="Cleaned output"
                      value={<Pill tone={selectedDs.has_cleaned ? 'success' : 'muted'}>{selectedDs.has_cleaned ? 'Available' : 'None'}</Pill>}
                    />
                  </div>
                </Card>
              )}
            </div>
          </Reveal>
        </div>

      )}
    </div>
  );
}

function PreviewRow({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="kv">
      <span className="k">{label}</span>
      <span
        className="v"
        style={{
          color: tone
            ? `var(--${tone === 'info' ? 'info' : tone === 'warning' ? 'warning' : 'success'})`
            : undefined,
        }}
      >
        {value}
      </span>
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