import { useRef, useState } from 'react';
import { api, type Dataset } from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon } from '../components/Icons';
import { Button, Card, CardHead, Pill, ProgressBar } from '../components/ui';

export function UploadPage() {
  const { toast, navigate } = useApp();
  const [drag, setDrag] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<Dataset | null>(null);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const pick = () => inputRef.current?.click();

  const onFiles = (files: FileList | null) => {
    if (!files || !files.length) return;
    const f = files[0];
    if (!f.name.toLowerCase().endsWith('.csv')) {
      toast('Only CSV files are supported', 'error');
      return;
    }
    if (f.size > 50 * 1024 * 1024) {
      toast('File exceeds the 50MB limit', 'error');
      return;
    }
    setFile(f);
    setResult(null);
    setError(null);
  };

  const upload = async () => {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const dataset = await api.uploadDataset(fd);
      if (!dataset) throw new Error('The server did not return the uploaded dataset.');
      setResult(dataset);
      toast('Upload complete — dataset analysed successfully', 'success');
    } catch (err) {
      const message = (err as Error).message;
      setError(message);
      toast(message, 'error');
    } finally {
      setUploading(false);
    }
  };

  const reset = () => {
    setFile(null);
    setResult(null);
    setError(null);
    if (inputRef.current) inputRef.current.value = '';
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="upload" size={14} /> Workspace
          </span>
          <h1>Upload Dataset</h1>
          <p className="sub">Drag &amp; drop a CSV file to ingest it into the quality pipeline. Max 50MB.</p>
        </div>
      </div>

      <div className="grid grid-main">
        <Reveal>
          <Card>
            <CardHead icon="cloud" title="Ingest File" sub="CSV format · UTF-8 encoding" />
            {!result && (
              <div
                className={`dropzone ${drag ? 'drag' : ''}`}
                role="button"
                tabIndex={0}
                onClick={pick}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    pick();
                  }
                }}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDrag(true);
                }}
                onDragLeave={() => setDrag(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDrag(false);
                  onFiles(e.dataTransfer.files);
                }}
              >
                <div className="dz-icon">
                  <Icon name="upload" size={34} />
                </div>
                <div className="dz-title">{file ? file.name : 'Drop your CSV here'}</div>
                <div className="dz-sub">
                  {file ? `${(file.size / 1024).toFixed(1)} KB · ready to upload` : 'or click to browse your files'}
                </div>
                <div className="dz-hint">Supports .csv up to 50MB</div>
                <input
                  ref={inputRef}
                  type="file"
                  accept=".csv"
                  style={{ display: 'none' }}
                  onChange={(e) => onFiles(e.target.files)}
                />
              </div>
            )}

            {file && !result && (
              <div className="mt-3">
                <div className="row between mb-1">
                  <span className="text-sm muted">
                    {uploading ? 'Uploading and analysing…' : `${formatBytes(file.size)} · ready`}
                  </span>
                  {uploading && <span className="spinner" aria-hidden="true" />}
                </div>
                {uploading && <ProgressBar value={null} />}
                {error && (
                  <div className="row mt-2" style={{ gap: 8 }}>
                    <Icon name="alert" size={16} style={{ color: 'var(--danger)' }} />
                    <span className="text-sm" style={{ color: 'var(--danger)' }}>
                      {error}
                    </span>
                  </div>
                )}
                <div className="row mt-3" style={{ gap: 10 }}>
                  <Button variant="primary" icon="upload" onClick={upload} disabled={uploading}>
                    {uploading ? 'Uploading…' : 'Start upload'}
                  </Button>
                  <Button variant="ghost" onClick={reset} disabled={uploading}>
                    Clear
                  </Button>
                </div>
              </div>
            )}

            {result && (
              <div>
                <div className="callout ok">
                  <Icon name="check-circle" size={20} />
                  <div>
                    <strong>{result.name || 'Dataset uploaded'}</strong>
                    <p className="text-sm">
                      {result.original_filename} · {result.row_count?.toLocaleString()} rows ·{' '}
                      {result.column_count} columns
                    </p>
                  </div>
                  <Pill tone="success">Analysed</Pill>
                </div>
                <div className="grid" style={{ gridTemplateColumns: 'repeat(3, 1fr)', gap: 12, marginTop: 16 }}>
                  <MiniStat
                    label="Quality"
                    value={result.quality_score != null ? `${result.quality_score.toFixed(0)}%` : '—'}
                  />
                  <MiniStat label="Rows" value={result.row_count?.toLocaleString() ?? '0'} />
                  <MiniStat label="Columns" value={String(result.column_count ?? 0)} />
                </div>
                <div className="row mt-3" style={{ gap: 10 }}>
                  <Button variant="primary" icon="wand" onClick={() => navigate('cleaning')}>
                    Clean this dataset
                  </Button>
                  <Button variant="ghost" icon="database" onClick={() => navigate('datasets')}>
                    View datasets
                  </Button>
                  <Button variant="ghost" icon="plus" onClick={reset}>
                    Upload another
                  </Button>
                </div>
              </div>
            )}
          </Card>
        </Reveal>

        <Reveal delay={120}>
          <div className="stack">
            <Card>
              <CardHead icon="shield" title="Upload Guidelines" />
              <ul style={{ margin: 0, paddingLeft: 0, listStyle: 'none' }} className="stack">
                {[
                  { icon: 'check-circle', text: 'Comma-separated values (.csv)' },
                  { icon: 'check-circle', text: 'First row should contain headers' },
                  { icon: 'check-circle', text: 'UTF-8 encoded text' },
                  { icon: 'alert', text: 'Maximum file size 50MB' },
                ].map((g, i) => (
                  <li key={i} className="row" style={{ gap: 10, fontSize: 13.5 }}>
                    <Icon
                      name={g.icon as any}
                      size={17}
                      style={{ color: g.icon === 'alert' ? 'var(--warning)' : 'var(--success)', flex: '0 0 17px' }}
                    />
                    <span className="muted">{g.text}</span>
                  </li>
                ))}
              </ul>
            </Card>
            <Card>
              <CardHead icon="zap" title="Automatic Validation" />
              <p className="muted text-sm" style={{ margin: 0 }}>
                Every upload is analysed on the server for schema consistency, missing values, duplicate rows
                and format violations before it enters the pipeline.
              </p>
            </Card>
          </div>
        </Reveal>
      </div>
    </div>
  );

  function MiniStat({ label, value }: { label: string; value: string }) {
    return (
      <div className="card" style={{ padding: 14, textAlign: 'center' }}>
        <div style={{ fontFamily: 'var(--font-display)', fontSize: 20, fontWeight: 700 }}>{value}</div>
        <div className="subtle" style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.08em' }}>
          {label}
        </div>
      </div>
    );
  }
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}