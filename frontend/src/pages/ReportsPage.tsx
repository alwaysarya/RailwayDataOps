import { useCallback, useEffect, useState } from 'react';
import { api, type Dataset, type Report } from '../services/api';
import { useApp } from '../context/AppContext';
import { Reveal } from '../hooks/Reveal';
import { Icon, type IconName } from '../components/Icons';
import { Button, Card, CardHead, EmptyState, Modal, Pill, Skeleton } from '../components/ui';
import { datasetLabel, formatDateTime } from '../utils/format';

function triggerDownload(url: string) {
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

const TYPE_META: Record<string, { icon: IconName; color: string; label: string }> = {
  quality: { icon: 'shield', color: 'var(--success)', label: 'Quality' },
  cleaning: { icon: 'wand', color: 'var(--accent)', label: 'Cleaning' },
  full: { icon: 'file', color: 'var(--warning)', label: 'Full audit' },
};

export function ReportsPage() {
  const { toast, navigate } = useApp();
  const [reports, setReports] = useState<Report[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [loading, setLoading] = useState(true);
  const [modal, setModal] = useState(false);
  const [datasetId, setDatasetId] = useState('');
  const [type, setType] = useState<'quality' | 'cleaning' | 'full'>('quality');
  const [format, setFormat] = useState<'json' | 'csv' | 'pdf'>('json');
  const [busy, setBusy] = useState(false);
  const [viewing, setViewing] = useState<Report | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [reportList, datasetList] = await Promise.all([api.listReports(), api.listDatasets()]);
      setReports(reportList);
      setDatasets(datasetList);
      setDatasetId((prev) => (prev && datasetList.some((d) => d.id === prev) ? prev : datasetList[0]?.id ?? ''));
    } catch (err) {
      setReports([]);
      toast((err as Error).message, 'error');
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  const openModal = () => {
    if (datasets.length === 0) {
      toast('Upload a dataset before generating a report', 'warning');
      return;
    }
    setModal(true);
  };

  const generate = async () => {
    if (!datasetId) {
      toast('Select a dataset first', 'warning');
      return;
    }
    setBusy(true);
    try {
      const report = await api.generateReport(datasetId, type, format);
      if (report) {
        setReports((prev) => [report, ...prev]);
      }
      toast('Report generated successfully', 'success');
      setModal(false);
    } catch (err) {
      toast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const datasetName = (id: string | null) => {
    if (!id) return '—';
    const dataset = datasets.find((d) => d.id === id);
    return dataset ? datasetLabel(dataset) : `Unknown dataset · ${id.slice(0, 8)}`;
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="file" size={14} /> Workspace
          </span>
          <h1>Reports</h1>
          <p className="sub">Generate and download quality, cleaning and full audit reports.</p>
        </div>
        <div className="row wrap">
          <Button variant="ghost" icon="refresh" onClick={load} disabled={loading}>
            Refresh
          </Button>
          <Button variant="primary" icon="plus" onClick={openModal}>
            Generate report
          </Button>
        </div>
      </div>

      <Reveal>
        <div className="stat-strip mb-3">
          {(['quality', 'cleaning', 'full'] as const).map((t) => {
            const meta = TYPE_META[t];
            const count = reports.filter((r) => r.report_type === t).length;
            return (
              <div key={t} className="stat-chip">
                <span className="row" style={{ gap: 6, color: meta.color }}>
                  <Icon name={meta.icon} size={14} />
                  <span className="text-sm">{meta.label}</span>
                </span>
                <span className="stat-value">{count}</span>
              </div>
            );
          })}
          <div className="stat-chip">
            <span className="text-sm muted">Total reports</span>
            <span className="stat-value">{reports.length}</span>
          </div>
        </div>
      </Reveal>

      <Card pad={false}>
        <CardHead icon="file" title="Report library" sub="All generated reports" />
        {loading ? (
          <div style={{ padding: '0 20px 20px' }}>
            <Skeleton lines={5} />
          </div>
        ) : reports.length === 0 ? (
          <EmptyState
            icon="file"
            title="No reports yet"
            message={
              datasets.length === 0
                ? 'Upload a dataset, then generate your first report.'
                : 'Generate your first report to see it here.'
            }
            action={
              <Button variant="primary" icon="plus" onClick={openModal}>
                Generate report
              </Button>
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="tbl">
              <caption className="sr-only">Generated reports with type, dataset, format and actions</caption>
              <thead>
                <tr>
                  <th scope="col">Type</th>
                  <th scope="col">Dataset</th>
                  <th scope="col">Format</th>
                  <th scope="col">Generated</th>
                  <th scope="col" style={{ textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((r, i) => {
                  const meta = TYPE_META[r.report_type] || TYPE_META.quality;
                  return (
                    <tr
                      key={r.id}
                      style={{ animation: `pageIn 0.4s var(--ease) both`, animationDelay: `${i * 45}ms` }}
                    >
                      <td>
                        <div className="row" style={{ gap: 10 }}>
                          <span className="card-ico" style={{ width: 32, height: 32, color: meta.color }}>
                            <Icon name={meta.icon} size={15} />
                          </span>
                          <span className="td-strong">{meta.label}</span>
                        </div>
                      </td>
                      <td className="td-muted">{datasetName(r.dataset_id)}</td>
                      <td>
                        <Pill tone="info">{r.format.toUpperCase()}</Pill>
                      </td>
                      <td className="td-muted text-sm">{formatDateTime(r.created_at)}</td>
                      <td>
                        <div className="row-actions">
                          <Button
                            size="sm"
                            variant="ghost"
                            icon="eye"
                            disabled={!r.summary}
                            onClick={() => setViewing(r)}
                          >
                            View
                          </Button>
                          <Button
                            size="sm"
                            variant="primary"
                            icon="download"
                            onClick={() => triggerDownload(api.reportDownloadUrl(r.id))}
                          >
                            Download
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>


      {modal && (
        <Modal
          title="Generate report"
          onClose={() => setModal(false)}
          actions={
            <>
              <Button variant="ghost" onClick={() => setModal(false)}>Cancel</Button>
              <Button variant="primary" icon="zap" onClick={generate} disabled={busy || !datasetId}>
                {busy ? 'Generating…' : 'Generate'}
              </Button>
            </>
          }
        >
          <div className="field">
            <label>Dataset</label>
            <select className="select" value={datasetId} onChange={(e) => setDatasetId(e.target.value)} aria-label="Report dataset">
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {datasetLabel(d)}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Report type</label>
            <select className="select" value={type} onChange={(e) => setType(e.target.value as any)} aria-label="Report type">
              <option value="quality">Quality report</option>
              <option value="cleaning">Cleaning report</option>
              <option value="full">Full audit</option>
            </select>
          </div>
          <div className="field" style={{ marginBottom: 8 }}>
            <label>Format</label>
            <select className="select" value={format} onChange={(e) => setFormat(e.target.value as any)} aria-label="Report format">
              <option value="json">JSON</option>
              <option value="csv">CSV</option>
              <option value="pdf">PDF</option>
            </select>
          </div>
          {datasets.length === 0 && (
            <p className="muted text-sm">
              No datasets available.{' '}
              <a
                href="#/upload"
                onClick={(e) => {
                  e.preventDefault();
                  setModal(false);
                  navigate('upload');
                }}
              >
                Upload one first
              </a>
              .
            </p>
          )}
        </Modal>
      )}

      {viewing && (
        <Modal
          title={`${TYPE_META[viewing.report_type]?.label ?? viewing.report_type} report`}
          onClose={() => setViewing(null)}
          actions={
            <>
              <Button
                variant="primary"
                icon="download"
                onClick={() => triggerDownload(api.reportDownloadUrl(viewing.id))}
              >
                Download
              </Button>
              <Button variant="ghost" onClick={() => setViewing(null)}>
                Close
              </Button>
            </>
          }
        >
          <pre
            className="mono text-sm"
            style={{
              margin: 0,
              padding: 12,
              maxHeight: 360,
              overflow: 'auto',
              background: 'var(--surface-2)',
              borderRadius: 10,
            }}
          >
            {JSON.stringify(viewing.summary ?? {}, null, 2)}
          </pre>
        </Modal>
      )}
    </div>
  );
}