import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  api,
  type Dataset,
  type QualityDimension,
  type QualityRule,
  type RuleEvaluation,
  type RuleEvaluationSummary,
  type RuleMeta,
  type RuleResult,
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
  ProgressBar,
  Skeleton,
  type PillTone,
} from '../components/ui';

const DIMENSION_LABEL: Record<string, string> = {
  completeness: 'Completeness',
  uniqueness: 'Uniqueness',
  validity: 'Validity',
  consistency: 'Consistency',
  accuracy: 'Accuracy',
  timeliness: 'Timeliness',
};

const DIMENSION_TONE: Record<string, PillTone> = {
  completeness: 'info',
  uniqueness: 'running',
  validity: 'success',
  consistency: 'warning',
  accuracy: 'danger',
  timeliness: 'muted',
};

const SEVERITY_TONE: Record<string, PillTone> = {
  critical: 'danger',
  high: 'warning',
  medium: 'info',
  low: 'muted',
};

const RULE_TYPE_LABEL: Record<string, string> = {
  not_null: 'Not null',
  unique: 'Unique values',
  numeric: 'Numeric range',
  allowed_values: 'Allowed values',
  regex: 'Regex pattern',
  date: 'Valid date',
  row_count_min: 'Minimum rows',
  required_columns: 'Required columns',
  duplicate_rows: 'No duplicate rows',
  comparison: 'Column comparison',
};

const EMPTY_FORM = {
  name: '',
  description: '',
  dimension: 'validity' as QualityDimension,
  rule_type: 'not_null',
  column_name: '',
  severity: 'medium',
  max_violation_percentage: 0,
  enabled: true,
  params: {} as Record<string, any>,
};

type RuleForm = typeof EMPTY_FORM;

function scoreTone(score: number | null): PillTone {
  if (score == null) return 'muted';
  if (score >= 90) return 'success';
  if (score >= 70) return 'warning';
  return 'danger';
}

function resultTone(status: string): PillTone {
  return status === 'pass' ? 'success' : status === 'fail' ? 'danger' : 'muted';
}

function dimensionLabel(dimension: string): string {
  return DIMENSION_LABEL[dimension] ?? dimension;
}

function ruleTypeLabel(ruleType: string): string {
  return RULE_TYPE_LABEL[ruleType] ?? ruleType.replace(/_/g, ' ');
}

function defaultParams(ruleType: string): Record<string, any> {
  switch (ruleType) {
    case 'numeric':
      return { allow_negative: false };
    case 'allowed_values':
      return { values: '', case_insensitive: true };
    case 'regex':
      return { pattern: '', match_mode: 'full' };
    case 'date':
      return {};
    case 'row_count_min':
      return { min_rows: 1 };
    case 'required_columns':
      return { columns: '' };
    case 'comparison':
      return { left: '', right: '', operator: '>=', as: 'datetime' };
    default:
      return {};
  }
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—';
  if (Array.isArray(value)) return value.join(', ');
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

export function RulesPage() {
  const { toast } = useApp();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [rules, setRules] = useState<QualityRule[]>([]);
  const [meta, setMeta] = useState<RuleMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [datasetId, setDatasetId] = useState<string>('');
  const [source, setSource] = useState<'original' | 'cleaned'>('original');
  const [evaluation, setEvaluation] = useState<RuleEvaluation | null>(null);
  const [evaluating, setEvaluating] = useState(false);
  const [evalError, setEvalError] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [history, setHistory] = useState<RuleEvaluationSummary[]>([]);

  const [dimensionFilter, setDimensionFilter] = useState<string>('all');
  const [editing, setEditing] = useState<QualityRule | 'new' | null>(null);
  const [form, setForm] = useState<RuleForm>(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<QualityRule | null>(null);
  const [result, setResult] = useState<RuleResult | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [datasetList, ruleList, ruleMeta] = await Promise.all([
        api.listDatasets(),
        api.listRules(),
        api.getRuleMeta(),
      ]);
      setDatasets(datasetList);
      setRules(ruleList);
      setMeta(ruleMeta);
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

  const selectedDataset = datasets.find((d) => d.id === datasetId) ?? null;

  const openEvaluation = useCallback(
    async (refresh: boolean) => {
      if (!datasetId) return;
      setEvaluating(true);
      setEvalError(null);
      try {
        const data = await api.getDatasetEvaluation(datasetId, { source, refresh });
        setEvaluation(data);
        setStale(false);
        try {
          setHistory(await api.getEvaluationHistory(datasetId, 6));
        } catch {
          setHistory([]);
        }
        if (refresh) toast('Rules re-evaluated against the real dataset', 'success');
      } catch (err) {
        setEvaluation(null);
        setEvalError((err as Error).message);
      } finally {
        setEvaluating(false);
      }
    },
    [datasetId, source, toast],
  );

  useEffect(() => {
    setEvaluation(null);
    setEvalError(null);
    setStale(false);
    setHistory([]);
    if (datasetId) {
      api
        .getEvaluationHistory(datasetId, 6)
        .then(setHistory)
        .catch(() => setHistory([]));
    }
  }, [datasetId]);

  const openCreate = () => {
    setForm({ ...EMPTY_FORM, params: defaultParams(EMPTY_FORM.rule_type) });
    setFormError(null);
    setEditing('new');
  };

  const openEdit = (rule: QualityRule) => {
    setForm({
      name: rule.name,
      description: rule.description,
      dimension: rule.dimension,
      rule_type: rule.rule_type,
      column_name: rule.column_name ?? '',
      severity: rule.severity,
      max_violation_percentage: rule.max_violation_percentage,
      enabled: rule.enabled,
      params: { ...rule.params },
    });
    setFormError(null);
    setEditing(rule);
  };

  const save = async () => {
    if (!form.name.trim()) {
      setFormError('Rule name is required.');
      return;
    }
    if (meta?.column_rule_types.includes(form.rule_type) && !String(form.column_name).trim()) {
      setFormError('Choose the column this rule applies to.');
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      const payload = {
        ...form,
        max_violation_percentage: Number(form.max_violation_percentage) || 0,
        params: form.params,
      };
      if (editing === 'new') {
        await api.createRule(payload);
        toast('Rule created', 'success');
      } else if (editing) {
        await api.updateRule(editing.id, payload);
        toast('Rule updated', 'success');
      }
      setEditing(null);
      setRules(await api.listRules());
      setStale(true);
    } catch (err) {
      setFormError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const toggleRule = async (rule: QualityRule) => {
    try {
      const updated = await api.updateRule(rule.id, { enabled: !rule.enabled });
      setRules((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setStale(true);
      toast(updated.enabled ? 'Rule enabled' : 'Rule disabled', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const removeRule = async () => {
    if (!confirmDelete) return;
    const target = confirmDelete;
    setConfirmDelete(null);
    try {
      await api.deleteRule(target.id);
      setRules((prev) => prev.filter((r) => r.id !== target.id));
      setStale(true);
      toast('Rule deleted', 'success');
    } catch (err) {
      toast((err as Error).message, 'error');
    }
  };

  const filteredRules = useMemo(
    () =>
      dimensionFilter === 'all'
        ? rules
        : rules.filter((rule) => rule.dimension === dimensionFilter),
    [rules, dimensionFilter],
  );

  const counts = useMemo(() => {
    const byDimension: Record<string, number> = {};
    for (const rule of rules) byDimension[rule.dimension] = (byDimension[rule.dimension] ?? 0) + 1;
    return byDimension;
  }, [rules]);

  const updateForm = (patch: Partial<RuleForm>) => setForm((prev) => ({ ...prev, ...patch }));
  const updateParam = (key: string, value: any) =>
    setForm((prev) => ({ ...prev, params: { ...prev.params, [key]: value } }));

  const changeRuleType = (ruleType: string) => {
    setForm((prev) => ({
      ...prev,
      rule_type: ruleType,
      column_name: meta?.column_rule_types.includes(ruleType) ? prev.column_name : '',
      params: defaultParams(ruleType),
    }));
  };

  const builtin = editing !== 'new' && editing ? editing.builtin : false;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            <Icon name="shield" size={14} /> Workspace
          </span>
          <h1>Quality Rules</h1>
          <p className="sub">
            A configurable rule engine that validates every record against real dataset contents.
          </p>
        </div>
        <div className="row wrap">
          <Button variant="ghost" icon="refresh" onClick={load} disabled={loading}>
            Refresh
          </Button>
          <Button variant="primary" icon="plus" onClick={openCreate} disabled={!meta}>
            New rule
          </Button>
        </div>
      </div>

      {loadError && (
        <div className="callout warn" style={{ marginBottom: 18 }}>
          <Icon name="alert" size={18} />
          <div>
            <strong>Could not load the rule engine</strong>
            <p>{loadError}</p>
          </div>
        </div>
      )}

      <Reveal>
        <Card>
          <CardHead
            icon="target"
            title="Evaluate a dataset"
            sub="Run every enabled rule and score the result by dimension and severity"
            action={
              evaluation && (
                <Pill tone={evaluation.cached ? 'muted' : 'success'}>
                  {evaluation.cached ? 'Cached run' : 'Fresh run'}
                </Pill>
              )
            }
          />

          {loading ? (
            <Skeleton lines={4} />
          ) : datasets.length === 0 ? (
            <EmptyState
              icon="database"
              title="No datasets to evaluate"
              message="Upload a CSV dataset first, then come back to run the rule engine."
            />
          ) : (
            <div className="stack" style={{ gap: 18 }}>
              <div className="row wrap between" style={{ gap: 12 }}>
                <div className="row wrap" style={{ gap: 10, minWidth: 0 }}>
                  <select
                    className="select"
                    value={datasetId}
                    onChange={(e) => setDatasetId(e.target.value)}
                    style={{ minWidth: 230 }}
                    aria-label="Select dataset to evaluate"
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
                        onClick={() => setSource('original')}
                      >
                        Original
                      </button>
                      <button
                        type="button"
                        className={`seg-btn ${source === 'cleaned' ? 'on' : ''}`}
                        aria-pressed={source === 'cleaned'}
                        onClick={() => setSource('cleaned')}
                      >
                        Cleaned
                      </button>
                    </div>
                  )}
                </div>
                <div className="row wrap" style={{ gap: 8 }}>
                  <Button
                    variant="primary"
                    icon="play"
                    onClick={() => openEvaluation(false)}
                    disabled={evaluating || !datasetId}
                  >
                    {evaluating ? 'Evaluating…' : 'Run evaluation'}
                  </Button>
                  {evaluation && (
                    <Button
                      variant="ghost"
                      icon="refresh"
                      onClick={() => openEvaluation(true)}
                      disabled={evaluating}
                    >
                      Re-run
                    </Button>
                  )}
                </div>
              </div>

              {stale && evaluation && (
                <div className="callout warn">
                  <Icon name="alert" size={18} />
                  <div>
                    <strong>Rules changed since this run</strong>
                    <p>Re-run the evaluation to score the dataset with the latest rule definitions.</p>
                  </div>
                </div>
              )}

              {evaluating && !evaluation ? (
                <Skeleton lines={6} />
              ) : evalError ? (
                <EmptyState
                  icon="alert"
                  title="Evaluation failed"
                  message={evalError}
                  action={
                    <Button variant="primary" icon="refresh" onClick={() => openEvaluation(false)}>
                      Try again
                    </Button>
                  }
                />
              ) : !evaluation ? (
                <EmptyState
                  icon="shield"
                  title="No evaluation yet"
                  message="Run the rule engine to check this dataset against every enabled rule."
                  action={
                    <Button variant="primary" icon="play" onClick={() => openEvaluation(false)}>
                      Run evaluation
                    </Button>
                  }
                />
              ) : (
                <EvaluationPanel evaluation={evaluation} onInspect={setResult} />
              )}
            </div>
          )}
        </Card>
      </Reveal>

      {history.length > 0 && (
        <Reveal delay={70}>
          <Card style={{ marginTop: 18 }}>
            <CardHead icon="clock" title="Recent evaluations" sub="Every run is persisted for this dataset" />
            <div className="table-wrap" style={{ border: 'none' }}>
              <table className="tbl">
                <caption className="sr-only">Recent rule evaluations for this dataset</caption>
                <thead>
                  <tr>
                    <th scope="col">Evaluated</th>
                    <th scope="col">Source</th>
                    <th scope="col">Rows</th>
                    <th scope="col">Score</th>
                    <th scope="col">Passed</th>
                    <th scope="col">Failed</th>
                    <th scope="col">Skipped</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((run) => (
                    <tr key={run.id}>
                      <td className="td-muted text-sm">{new Date(run.created_at).toLocaleString()}</td>
                      <td>
                        <Pill tone="muted">{run.source}</Pill>
                      </td>
                      <td className="td-muted text-sm">{run.rows.toLocaleString()}</td>
                      <td>
                        <Pill tone={scoreTone(run.overall_score)}>
                          {run.overall_score == null ? '—' : `${run.overall_score}%`}
                        </Pill>
                      </td>
                      <td className="td-muted text-sm">{run.rules_passed}</td>
                      <td className="td-muted text-sm">{run.rules_failed}</td>
                      <td className="td-muted text-sm">{run.rules_skipped}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </Reveal>
      )}

      <Reveal delay={110}>
        <Card style={{ marginTop: 18 }} pad={false}>
          <div style={{ padding: '18px 20px' }} className="row wrap between">
            <div className="row wrap" style={{ gap: 6 }}>
              <button
                type="button"
                className={`btn btn-sm ${dimensionFilter === 'all' ? 'btn-primary' : 'btn-ghost'}`}
                onClick={() => setDimensionFilter('all')}
              >
                All <span className="subtle">({rules.length})</span>
              </button>
              {(meta?.dimensions ?? []).map((dimension) => (
                <button
                  key={dimension}
                  type="button"
                  className={`btn btn-sm ${dimensionFilter === dimension ? 'btn-primary' : 'btn-ghost'}`}
                  onClick={() => setDimensionFilter(dimension)}
                >
                  {dimensionLabel(dimension)}{' '}
                  <span className="subtle">({counts[dimension] ?? 0})</span>
                </button>
              ))}
            </div>
            <span className="subtle text-sm">{filteredRules.length} rules</span>
          </div>

          {loading ? (
            <div style={{ padding: 24 }}>
              <Skeleton lines={6} />
            </div>
          ) : filteredRules.length === 0 ? (
            <EmptyState
              icon="shield"
              title="No rules in this dimension"
              message="Create a custom rule or pick another dimension."
              action={
                <Button variant="primary" icon="plus" onClick={openCreate}>
                  New rule
                </Button>
              }
            />
          ) : (
            <div className="grid grid-2" style={{ padding: 20, gap: 14 }}>
              {filteredRules.map((rule) => (
                <RuleCard
                  key={rule.id}
                  rule={rule}
                  onEdit={() => openEdit(rule)}
                  onToggle={() => toggleRule(rule)}
                  onDelete={() => setConfirmDelete(rule)}
                />
              ))}
            </div>
          )}
        </Card>
      </Reveal>

      {editing && (
        <Modal
          wide
          title={editing === 'new' ? 'New quality rule' : `Edit rule · ${editing.name}`}
          onClose={() => setEditing(null)}
          actions={
            <>
              <Button variant="ghost" onClick={() => setEditing(null)} disabled={saving}>
                Cancel
              </Button>
              <Button variant="primary" icon="check" onClick={save} disabled={saving}>
                {saving ? 'Saving…' : editing === 'new' ? 'Create rule' : 'Save changes'}
              </Button>
            </>
          }
        >
          <div className="stack" style={{ gap: 4 }}>
            {formError && (
              <div className="callout warn" style={{ marginBottom: 12 }}>
                <Icon name="alert" size={18} />
                <div>
                  <strong>Rule could not be saved</strong>
                  <p>{formError}</p>
                </div>
              </div>
            )}
            {builtin && (
              <div className="callout" style={{ marginBottom: 12 }}>
                <Icon name="lock" size={18} />
                <div>
                  <strong>Built-in rule</strong>
                  <p>
                    Its identity and check type are fixed. You can tune severity, tolerance,
                    parameters and whether it is enabled.
                  </p>
                </div>
              </div>
            )}

            <div className="grid grid-2" style={{ gap: 14 }}>
              <div className="field">
                <label>Rule name</label>
                <input
                  className="input"
                  value={form.name}
                  maxLength={120}
                  disabled={builtin}
                  onChange={(e) => updateForm({ name: e.target.value })}
                  placeholder="e.g. Platform is between 1 and 20"
                />
              </div>
              <div className="field">
                <label>Severity</label>
                <select
                  className="select"
                  value={form.severity}
                  onChange={(e) => updateForm({ severity: e.target.value })}
                  aria-label="Rule severity"
                >
                  {(meta?.severities ?? []).map((severity) => (
                    <option key={severity} value={severity}>
                      {severity}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="field">
              <label>Description</label>
              <input
                className="input"
                value={form.description}
                maxLength={500}
                disabled={builtin}
                onChange={(e) => updateForm({ description: e.target.value })}
                placeholder="What this rule protects against"
              />
            </div>

            <div className="grid grid-3" style={{ gap: 14 }}>
              <div className="field">
                <label>Dimension</label>
                <select
                  className="select"
                  value={form.dimension}
                  disabled={builtin}
                  onChange={(e) => updateForm({ dimension: e.target.value as QualityDimension })}
                  aria-label="Quality dimension"
                >
                  {(meta?.dimensions ?? []).map((dimension) => (
                    <option key={dimension} value={dimension}>
                      {dimensionLabel(dimension)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Rule type</label>
                <select
                  className="select"
                  value={form.rule_type}
                  disabled={builtin}
                  onChange={(e) => changeRuleType(e.target.value)}
                  aria-label="Rule type"
                >
                  {(meta?.rule_types ?? []).map((ruleType) => (
                    <option key={ruleType} value={ruleType}>
                      {ruleTypeLabel(ruleType)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Allowed violation %</label>
                <input
                  className="input"
                  type="number"
                  min={0}
                  max={100}
                  step={0.01}
                  value={form.max_violation_percentage}
                  onChange={(e) =>
                    updateForm({ max_violation_percentage: Number(e.target.value) })
                  }
                />
              </div>
            </div>

            {meta?.column_rule_types.includes(form.rule_type) && (
              <div className="field">
                <label>Column</label>
                <input
                  className="input"
                  value={form.column_name}
                  list="rule-column-options"
                  disabled={builtin}
                  onChange={(e) => updateForm({ column_name: e.target.value })}
                  placeholder="status"
                />
                <datalist id="rule-column-options">
                  {(selectedDataset?.columns ?? []).map((column) => (
                    <option key={column} value={column} />
                  ))}
                </datalist>
              </div>
            )}

            <ParamFields
              ruleType={form.rule_type}
              params={form.params}
              meta={meta}
              onChange={updateParam}
            />

            <label className="switch" style={{ marginTop: 4 }}>
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => updateForm({ enabled: e.target.checked })}
              />
              <span className="track" />
              <span className="sw-label">Rule is enabled during evaluations</span>
            </label>
          </div>
        </Modal>
      )}

      {confirmDelete && (
        <Modal
          title="Delete rule"
          onClose={() => setConfirmDelete(null)}
          actions={
            <>
              <Button variant="ghost" onClick={() => setConfirmDelete(null)}>
                Keep rule
              </Button>
              <Button variant="danger" icon="trash" onClick={removeRule}>
                Delete rule
              </Button>
            </>
          }
        >
          <p>
            Deleting <strong>{confirmDelete.name}</strong> removes it from every future evaluation.
            Past evaluation records keep their stored results.
          </p>
        </Modal>
      )}

      {result && (
        <Modal
          wide
          title={`Rule result · ${result.name}`}
          onClose={() => setResult(null)}
          actions={
            <Button variant="primary" icon="close" onClick={() => setResult(null)}>
              Close
            </Button>
          }
        >
          <div className="stack" style={{ gap: 16 }}>
            <div className="row wrap" style={{ gap: 8 }}>
              <Pill tone={resultTone(result.status)}>{result.status}</Pill>
              <Pill tone={DIMENSION_TONE[result.dimension] ?? 'muted'}>
                {dimensionLabel(result.dimension)}
              </Pill>
              <Pill tone={SEVERITY_TONE[result.severity] ?? 'muted'}>{result.severity}</Pill>
              <Pill tone="muted">{ruleTypeLabel(result.rule_type)}</Pill>
              {result.column && <Pill tone="info">{result.column}</Pill>}
            </div>
            <p className="text-sm" style={{ margin: 0 }}>
              {result.message}
            </p>

            <div className="stat-strip">
              <div className="stat-chip">
                <Pill tone="muted">Checked</Pill>
                <span className="stat-value">{result.total.toLocaleString()}</span>
              </div>
              <div className="stat-chip">
                <Pill tone={result.violations ? 'danger' : 'success'}>Violations</Pill>
                <span className="stat-value">{result.violations.toLocaleString()}</span>
              </div>
              <div className="stat-chip">
                <Pill tone="muted">Violation %</Pill>
                <span className="stat-value">{result.violation_percentage}%</span>
              </div>
              <div className="stat-chip">
                <Pill tone="muted">Tolerance</Pill>
                <span className="stat-value">{result.threshold}%</span>
              </div>
              <div className="stat-chip">
                <Pill tone={scoreTone(result.score)}>Score</Pill>
                <span className="stat-value">{result.score == null ? '—' : `${result.score}%`}</span>
              </div>
            </div>

            {Object.keys(result.details ?? {}).length > 0 && (
              <div>
                <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
                  Details
                </div>
                <div className="grid grid-2" style={{ gap: 8 }}>
                  {Object.entries(result.details).map(([key, value]) => (
                    <div key={key} className="stat-chip" style={{ justifyContent: 'space-between' }}>
                      <span className="subtle text-sm">{key.replace(/_/g, ' ')}</span>
                      <span className="td-strong text-sm mono" style={{ wordBreak: 'break-word' }}>
                        {formatValue(value)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div>
              <div className="td-strong text-sm" style={{ marginBottom: 8 }}>
                Offending rows
              </div>
              {result.samples.length === 0 ? (
                <p className="subtle text-sm" style={{ margin: 0 }}>
                  No row samples are available for this rule.
                </p>
              ) : (
                <div className="table-wrap">
                  <table className="tbl">
                    <caption className="sr-only">Sample rows that violated this rule</caption>
                    <thead>
                      <tr>
                        <th scope="col">Row</th>
                        {Object.keys(result.samples[0].values).map((column) => (
                          <th scope="col" key={column}>{column}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {result.samples.map((sample, index) => (
                        <tr key={`${sample.row}-${index}`}>
                          <td className="td-muted mono">{sample.row}</td>
                          {Object.entries(sample.values).map(([column, value]) => (
                            <td key={column} className="text-sm">
                              {value || <span className="subtle">(empty)</span>}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

function ParamFields({
  ruleType,
  params,
  meta,
  onChange,
}: {
  ruleType: string;
  params: Record<string, any>;
  meta: RuleMeta | null;
  onChange: (key: string, value: any) => void;
}) {
  if (ruleType === 'numeric') {
    return (
      <div className="grid grid-3" style={{ gap: 14 }}>
        <div className="field">
          <label>Minimum (optional)</label>
          <input
            className="input"
            type="number"
            value={params.min ?? ''}
            onChange={(e) => onChange('min', e.target.value)}
          />
        </div>
        <div className="field">
          <label>Maximum (optional)</label>
          <input
            className="input"
            type="number"
            value={params.max ?? ''}
            onChange={(e) => onChange('max', e.target.value)}
          />
        </div>
        <div className="field">
          <label>Negative values</label>
          <label className="switch" style={{ marginTop: 6 }}>
            <input
              type="checkbox"
              checked={Boolean(params.allow_negative)}
              onChange={(e) => onChange('allow_negative', e.target.checked)}
            />
            <span className="track" />
            <span className="sw-label">Allowed</span>
          </label>
        </div>
      </div>
    );
  }

  if (ruleType === 'allowed_values') {
    return (
      <div className="stack" style={{ gap: 4 }}>
        <div className="field">
          <label>Allowed values</label>
          <textarea
            className="input"
            rows={3}
            value={params.values ?? ''}
            onChange={(e) => onChange('values', e.target.value)}
            placeholder="on_time, delayed, cancelled, early"
          />
        </div>
        <label className="switch">
          <input
            type="checkbox"
            checked={Boolean(params.case_insensitive)}
            onChange={(e) => onChange('case_insensitive', e.target.checked)}
          />
          <span className="track" />
          <span className="sw-label">Compare case-insensitively</span>
        </label>
      </div>
    );
  }

  if (ruleType === 'regex') {
    return (
      <div className="grid grid-2" style={{ gap: 14 }}>
        <div className="field">
          <label>Pattern</label>
          <input
            className="input mono"
            value={params.pattern ?? ''}
            onChange={(e) => onChange('pattern', e.target.value)}
            placeholder="[A-Z]{2}[0-9]{4}"
          />
        </div>
        <div className="field">
          <label>Match mode</label>
          <select
            className="select"
            value={params.match_mode ?? 'full'}
            onChange={(e) => onChange('match_mode', e.target.value)}
            aria-label="Match mode"
          >
            <option value="full">Full value must match</option>
            <option value="search">Any substring match</option>
          </select>
        </div>
      </div>
    );
  }

  if (ruleType === 'date') {
    return (
      <div className="grid grid-2" style={{ gap: 14 }}>
        <div className="field">
          <label>Earliest allowed (optional)</label>
          <input
            className="input"
            value={params.min_date ?? ''}
            onChange={(e) => onChange('min_date', e.target.value)}
            placeholder="2024-01-01"
          />
        </div>
        <div className="field">
          <label>Latest allowed (optional)</label>
          <input
            className="input"
            value={params.max_date ?? ''}
            onChange={(e) => onChange('max_date', e.target.value)}
            placeholder="2024-12-31"
          />
        </div>
      </div>
    );
  }

  if (ruleType === 'row_count_min') {
    return (
      <div className="field" style={{ maxWidth: 220 }}>
        <label>Minimum rows</label>
        <input
          className="input"
          type="number"
          min={0}
          value={params.min_rows ?? 1}
          onChange={(e) => onChange('min_rows', e.target.value)}
        />
      </div>
    );
  }

  if (ruleType === 'required_columns') {
    return (
      <div className="field">
        <label>Required columns</label>
        <textarea
          className="input"
          rows={2}
          value={
            Array.isArray(params.columns) ? params.columns.join(', ') : params.columns ?? ''
          }
          onChange={(e) => onChange('columns', e.target.value)}
          placeholder="train_id, station, status"
        />
      </div>
    );
  }

  if (ruleType === 'comparison') {
    return (
      <div className="grid grid-2" style={{ gap: 14 }}>
        <div className="field">
          <label>Left column</label>
          <input
            className="input"
            value={params.left ?? ''}
            onChange={(e) => onChange('left', e.target.value)}
            placeholder="departure_time"
          />
        </div>
        <div className="field">
          <label>Right column</label>
          <input
            className="input"
            value={params.right ?? ''}
            onChange={(e) => onChange('right', e.target.value)}
            placeholder="arrival_time"
          />
        </div>
        <div className="field">
          <label>Operator</label>
          <select
            className="select"
            value={params.operator ?? '>='}
            onChange={(e) => onChange('operator', e.target.value)}
            aria-label="Comparison operator"
          >
            {(meta?.comparison_operators ?? ['>=', '>', '<=', '<', '==', '!=']).map((op) => (
              <option key={op} value={op}>
                {op}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label>Compare as</label>
          <select
            className="select"
            value={params.as ?? 'number'}
            onChange={(e) => onChange('as', e.target.value)}
            aria-label="Compare as"
          >
            {(meta?.comparison_modes ?? ['number', 'datetime']).map((mode) => (
              <option key={mode} value={mode}>
                {mode}
              </option>
            ))}
          </select>
        </div>
      </div>
    );
  }

  return null;
}

function RuleCard({
  rule,
  onEdit,
  onToggle,
  onDelete,
}: {
  rule: QualityRule;
  onEdit: () => void;
  onToggle: () => void;
  onDelete: () => void;
}) {
  return (
    <div
      className="card pad"
      style={{ display: 'flex', flexDirection: 'column', gap: 10, opacity: rule.enabled ? 1 : 0.62 }}
    >
      <div className="row wrap between" style={{ gap: 8 }}>
        <div className="row wrap" style={{ gap: 6 }}>
          <Pill tone={DIMENSION_TONE[rule.dimension] ?? 'muted'}>
            {dimensionLabel(rule.dimension)}
          </Pill>
          <Pill tone={SEVERITY_TONE[rule.severity] ?? 'muted'}>{rule.severity}</Pill>
          {rule.builtin && <Pill tone="muted">built-in</Pill>}
          {!rule.enabled && <Pill tone="warning">disabled</Pill>}
        </div>
        <div className="row" style={{ gap: 4 }}>
          <button className="icon-btn" title="Edit rule" aria-label={`Edit rule ${rule.name}`} onClick={onEdit}>
            <Icon name="settings" size={15} />
          </button>
          <button
            className="icon-btn"
            title={rule.enabled ? 'Disable rule' : 'Enable rule'}
            aria-label={`${rule.enabled ? 'Disable' : 'Enable'} rule ${rule.name}`}
            onClick={onToggle}
          >
            <Icon name={rule.enabled ? 'check-circle' : 'x-circle'} size={15} />
          </button>
          {!rule.builtin && (
            <button
              className="icon-btn"
              title="Delete rule"
              aria-label={`Delete rule ${rule.name}`}
              style={{ color: 'var(--danger)' }}
              onClick={onDelete}
            >
              <Icon name="trash" size={15} />
            </button>
          )}
        </div>
      </div>

      <div>
        <div className="td-strong" style={{ fontSize: 14 }}>
          {rule.name}
        </div>
        {rule.description && (
          <div className="subtle text-sm" style={{ marginTop: 3 }}>
            {rule.description}
          </div>
        )}
      </div>

      <div className="row wrap" style={{ gap: 8, marginTop: 'auto' }}>
        <Pill tone="muted">{ruleTypeLabel(rule.rule_type)}</Pill>
        {rule.column_name && <Pill tone="info">{rule.column_name}</Pill>}
        <span className="subtle text-sm">tolerance {rule.max_violation_percentage}%</span>
      </div>
    </div>
  );
}

function EvaluationPanel({
  evaluation,
  onInspect,
}: {
  evaluation: RuleEvaluation;
  onInspect: (result: RuleResult) => void;
}) {
  const dimensions = Object.entries(evaluation.dimensions).filter(([, value]) => value.rules > 0);

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div className="grid grid-kpi">
        <div className="card kpi hover">
          <div className="kpi-top">
            <span className="kpi-label">Overall score</span>
            <span className="kpi-ico" style={{ color: `var(--${scoreTone(evaluation.overall_score)})` }}>
              <Icon name="shield" size={19} />
            </span>
          </div>
          <div className="kpi-value">
            {evaluation.overall_score == null ? '—' : `${evaluation.overall_score}%`}
          </div>
          <span className="kpi-delta flat">
            {evaluation.rows.toLocaleString()} rows · {evaluation.columns} columns
          </span>
        </div>
        <div className="card kpi hover">
          <div className="kpi-top">
            <span className="kpi-label">Passed</span>
            <span className="kpi-ico" style={{ color: 'var(--success)' }}>
              <Icon name="check-circle" size={19} />
            </span>
          </div>
          <div className="kpi-value">{evaluation.rules_passed}</div>
          <span className="kpi-delta flat">{evaluation.rules_total} rules evaluated</span>
        </div>
        <div className="card kpi hover">
          <div className="kpi-top">
            <span className="kpi-label">Failed</span>
            <span className="kpi-ico" style={{ color: 'var(--danger)' }}>
              <Icon name="x-circle" size={19} />
            </span>
          </div>
          <div className="kpi-value">{evaluation.rules_failed}</div>
          <span className="kpi-delta flat">past the configured tolerance</span>
        </div>
        <div className="card kpi hover">
          <div className="kpi-top">
            <span className="kpi-label">Skipped</span>
            <span className="kpi-ico" style={{ color: 'var(--muted)' }}>
              <Icon name="info" size={19} />
            </span>
          </div>
          <div className="kpi-value">{evaluation.rules_skipped}</div>
          <span className="kpi-delta flat">missing column or no data</span>
        </div>
      </div>

      <div className="grid grid-3" style={{ gap: 12 }}>
        {dimensions.map(([dimension, value]) => (
          <div key={dimension} className="card pad" style={{ padding: 14 }}>
            <div className="row between" style={{ gap: 8 }}>
              <Pill tone={DIMENSION_TONE[dimension] ?? 'muted'}>{dimensionLabel(dimension)}</Pill>
              <span className="td-strong text-sm">
                {value.score == null ? '—' : `${value.score}%`}
              </span>
            </div>
            <div className="progress" style={{ height: 7, marginTop: 10 }}>
              <div
                className="bar"
                style={{
                  width: `${value.score == null ? 0 : value.score}%`,
                  background:
                    value.score == null
                      ? 'var(--muted)'
                      : value.score >= 90
                        ? 'var(--success)'
                        : value.score >= 70
                          ? 'var(--warning)'
                          : 'var(--danger)',
                }}
              />
            </div>
            <div className="subtle text-sm" style={{ marginTop: 8 }}>
              {value.passed} passed · {value.failed} failed · {value.skipped} skipped
            </div>
          </div>
        ))}
      </div>

      <div className="row wrap" style={{ gap: 6 }}>
        {Object.entries(evaluation.severity_counts).map(([severity, counts]) => (
          <Pill key={severity} tone={SEVERITY_TONE[severity] ?? 'muted'}>
            {severity}: {counts.passed} pass / {counts.failed} fail
            {counts.skipped ? ` / ${counts.skipped} skip` : ''}
          </Pill>
        ))}
        <span className="subtle text-sm" style={{ marginLeft: 'auto' }}>
          Evaluated {new Date(evaluation.evaluated_at).toLocaleString()}
        </span>
      </div>

      <div className="table-wrap">
        <table className="tbl">
          <caption className="sr-only">Rule results with dimension, severity, violations and tolerance</caption>
          <thead>
            <tr>
              <th scope="col">Rule</th>
              <th scope="col">Dimension</th>
              <th scope="col">Severity</th>
              <th scope="col">Status</th>
              <th scope="col">Violations</th>
              <th scope="col">Tolerance</th>
              <th scope="col" style={{ textAlign: 'right' }}>Details</th>
            </tr>
          </thead>
          <tbody>
            {evaluation.results.map((item) => (
              <tr key={item.rule_id}>
                <td>
                  <div className="td-strong">{item.name}</div>
                  <div className="td-muted text-sm">
                    {ruleTypeLabel(item.rule_type)}
                    {item.column ? ` · ${item.column}` : ''}
                  </div>
                </td>
                <td>
                  <Pill tone={DIMENSION_TONE[item.dimension] ?? 'muted'}>
                    {dimensionLabel(item.dimension)}
                  </Pill>
                </td>
                <td>
                  <Pill tone={SEVERITY_TONE[item.severity] ?? 'muted'}>{item.severity}</Pill>
                </td>
                <td>
                  <Pill tone={resultTone(item.status)}>{item.status}</Pill>
                </td>
                <td className="text-sm">
                  {item.violations.toLocaleString()}
                  <span className="subtle"> / {item.total.toLocaleString()} · {item.violation_percentage}%</span>
                </td>
                <td className="td-muted text-sm">{item.threshold}%</td>
                <td>
                  <div className="row-actions">
                    <button
                      className="icon-btn"
                      style={{ width: 30, height: 30 }}
                      title="View result details"
                      aria-label={`View result details for rule ${item.name}`}
                      onClick={() => onInspect(item)}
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

      {evaluation.top_failures.length > 0 && (
        <div className="callout warn">
          <Icon name="alert" size={18} />
          <div>
            <strong>Most significant failures</strong>
            {evaluation.top_failures.map((failure) => (
              <p key={failure.rule_id}>
                {failure.name} — {failure.violation_percentage}% violating rows ({failure.severity})
              </p>
            ))}
          </div>
        </div>
      )}

      <div className="subtle text-sm">
        Scores are weighted by rule severity and computed from {evaluation.source} data ·{' '}
        {evaluation.rules_total} rules · cached results respect the source file and rule signatures.
      </div>
    </div>
  );
}
