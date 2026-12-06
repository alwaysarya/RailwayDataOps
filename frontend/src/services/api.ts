import { getAccessToken } from '../lib/supabase';

export interface QualityReport {
  total_records: number;
  total_columns: number;
  total_cells: number;
  missing_values: number;
  missing_per_column: Record<string, number>;
  duplicate_records: number;
  invalid_dates: number;
  invalid_numeric: number;
  invalid_categorical: number;
  unique_per_column: Record<string, number>;
  completeness: number;
  quality_score: number;
}

export interface ProfileBucket {
  label: string;
  count: number;
  percentage: number;
}

export interface ProfileTopValue {
  value: string;
  count: number;
  percentage: number;
}

export interface ProfileOutliers {
  method: string;
  count: number;
  percentage: number;
  lower_bound: number | null;
  upper_bound: number | null;
  samples: number[];
}

export interface ColumnProfile {
  name: string;
  position: number;
  type: string;
  semantic_type: string | null;
  missing: number;
  missing_percentage: number;
  present: number;
  unique: number;
  unique_percentage: number;
  duplicate_values: number;
  stats: Record<string, number | string | null>;
  outliers: ProfileOutliers | null;
  distribution: { type: string; bins: ProfileBucket[] };
  top_values: ProfileTopValue[];
}

export interface DatasetProfile {
  dataset_id: string;
  source: 'original' | 'cleaned';
  generated_at: string;
  cached: boolean;
  sampled: boolean;
  sample_size: number;
  total_rows: number;
  rows: number;
  columns: number;
  total_cells: number;
  missing_cells: number;
  missing_percentage: number;
  duplicate_rows: number;
  duplicate_percentage: number;
  unique_rows: number;
  memory_bytes: number;
  type_counts: Record<string, number>;
  outlier_columns: string[];
  warnings: string[];
  column_profiles: ColumnProfile[];
  file?: {
    encoding?: string | null;
    delimiter?: string | null;
    size_bytes?: number;
    modified_at?: string | null;
    name?: string | null;
  };
}

export type DatasetStatus = 'uploaded' | 'processing' | 'completed' | 'failed';

export type RuleStatus = 'pass' | 'fail' | 'skipped';
export type RuleSeverity = 'critical' | 'high' | 'medium' | 'low';
export type QualityDimension =
  | 'completeness'
  | 'uniqueness'
  | 'validity'
  | 'consistency'
  | 'accuracy'
  | 'timeliness';

export interface QualityRule {
  id: string;
  rule_key: string;
  name: string;
  description: string;
  dimension: QualityDimension;
  rule_type: string;
  target: 'column' | 'table';
  column_name: string | null;
  params: Record<string, any>;
  severity: RuleSeverity;
  max_violation_percentage: number;
  enabled: boolean;
  builtin: boolean;
  created_at: string;
  updated_at: string;
}

export interface RuleMeta {
  dimensions: QualityDimension[];
  severities: RuleSeverity[];
  severity_weights: Record<string, number>;
  rule_types: string[];
  column_rule_types: string[];
  table_rule_types: string[];
  comparison_operators: string[];
  comparison_modes: string[];
  targets: string[];
}

export interface RuleSample {
  row: number | string;
  values: Record<string, string>;
}

export interface RuleResult {
  rule_id: string;
  rule_key: string | null;
  name: string;
  description: string;
  dimension: QualityDimension;
  rule_type: string;
  severity: RuleSeverity;
  target: 'column' | 'table';
  column: string | null;
  status: RuleStatus;
  total: number;
  violations: number;
  violation_percentage: number;
  threshold: number;
  score: number | null;
  message: string;
  samples: RuleSample[];
  details: Record<string, any>;
}

export interface DimensionScore {
  rules: number;
  passed: number;
  failed: number;
  skipped: number;
  score: number | null;
  weight: number;
}

export interface RuleEvaluation {
  dataset_id: string;
  source: 'original' | 'cleaned';
  rows: number;
  columns: number;
  rules_total: number;
  rules_passed: number;
  rules_failed: number;
  rules_skipped: number;
  overall_score: number | null;
  dimensions: Record<string, DimensionScore>;
  severity_counts: Record<string, { passed: number; failed: number; skipped: number }>;
  top_failures: {
    rule_id: string;
    name: string;
    dimension: QualityDimension;
    severity: RuleSeverity;
    violation_percentage: number;
  }[];
  evaluated_at: string;
  cached: boolean;
  results: RuleResult[];
}

export interface RuleEvaluationSummary {
  id: string;
  dataset_id: string;
  source: string;
  rows: number;
  rules_total: number;
  rules_passed: number;
  rules_failed: number;
  rules_skipped: number;
  overall_score: number | null;
  dimensions: Record<string, DimensionScore>;
  severity_counts: Record<string, { passed: number; failed: number; skipped: number }>;
  top_failures: RuleEvaluation['top_failures'];
  created_at: string;
}

export type AnomalyMethod = 'hybrid' | 'isolation_forest' | 'statistical';
export type AnomalySensitivity = 'low' | 'medium' | 'high';

export interface AnomalyReason {
  column: string | null;
  kind: string;
  value: string;
  score: number;
  message: string;
}

export interface AnomalyRecord {
  row: number | string;
  index: number | string;
  risk_score: number;
  model_score: number | null;
  reasons: AnomalyReason[];
  values: Record<string, string>;
}

export interface AnomalyFeature {
  column: string;
  kind: string;
  flagged: number;
  max_score: number;
}

export interface AnomalyResult {
  dataset_id: string;
  source: 'original' | 'cleaned';
  method: AnomalyMethod;
  method_used: string;
  method_label: string;
  sensitivity: AnomalySensitivity;
  contamination: number;
  rows: number;
  analyzed_rows: number;
  columns: number;
  sampled: boolean;
  model_available: boolean;
  anomaly_count: number;
  anomaly_percentage: number;
  normal_count: number;
  mean_risk: number;
  max_risk: number;
  feature_summary: AnomalyFeature[];
  anomalies: AnomalyRecord[];
  notes: string[];
  evaluated_at: string;
  cached: boolean;
}

export interface AnomalyRunSummary {
  id: string;
  dataset_id: string;
  source: string;
  method: string;
  sensitivity: string;
  rows: number;
  analyzed_rows: number;
  columns: number;
  anomaly_count: number;
  anomaly_percentage: number;
  sampled: boolean;
  created_at: string;
}

export interface AnomalyMeta {
  methods: AnomalyMethod[];
  method_labels: Record<string, string>;
  default_method: AnomalyMethod;
  sensitivities: AnomalySensitivity[];
  default_sensitivity: AnomalySensitivity;
  sensitivity_config: Record<
    string,
    { contamination: number; z_threshold: number; rare_frequency: number; missing_rate: number }
  >;
  max_analysis_rows: number;
  minimum_forest_rows: number;
  description: string;
}

export type LineageCategory = 'upload' | 'processing' | 'analysis' | 'report';
export type LineageNodeType =
  | 'source_file'
  | 'job'
  | 'cleaned_file'
  | 'quarantine_file'
  | 'analysis'
  | 'report';

export interface LineageNode {
  id: string;
  type: LineageNodeType;
  category: string;
  label: string;
  subtitle: string;
  status: string;
  timestamp: string | null;
  depth: number;
  metadata: Record<string, any>;
}

export interface LineageEdge {
  id: string;
  source: string;
  target: string;
  label: string;
}

export interface LineageEvent {
  id: string;
  type: string;
  category: LineageCategory;
  title: string;
  description: string;
  status: string;
  timestamp: string | null;
  dataset_id: string;
  dataset_name: string;
  entity_id: string;
  node_id: string | null;
  metadata: Record<string, any>;
}

export interface LineageFile {
  id: string;
  kind: 'original' | 'cleaned' | 'quarantine';
  role: string;
  name: string | null;
  exists: boolean;
  rows: number | null;
  columns: number | null;
  size_bytes: number;
  modified_at: string | null;
  created_at: string | null;
  job_id: string | null;
}

export interface LineageTransformation {
  job_id: string;
  run: number;
  status: string;
  mode: string;
  execution_mode: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  duration_seconds: number | null;
  rows_in: number | null;
  rows_out: number | null;
  rows_removed: number | null;
  duplicates_removed: number | null;
  empty_rows_removed: number | null;
  missing_values_handled: number | null;
  invalid_dates: number | null;
  invalid_numeric: number | null;
  invalid_categorical: number | null;
  quarantined_records: number | null;
  operations: string[];
  quality_after: number | null;
  quality_delta: number | null;
  hadoop_app_id: string | null;
  error: string | null;
}

export interface LineageAnalysis {
  id: string;
  kind: 'profile' | 'rules' | 'anomaly';
  source: string;
  title: string;
  timestamp: string | null;
  node_id: string;
  summary: Record<string, any>;
}

export interface LineageReport {
  id: string;
  report_type: string;
  format: string;
  job_id: string | null;
  created_at: string;
  node_id: string;
  exists: boolean;
  size_bytes: number;
}

export interface LineageSummary {
  events: number;
  category_counts: Record<string, number>;
  processing_runs: number;
  completed_runs: number;
  failed_runs: number;
  analysis_runs: number;
  profiles: number;
  rule_evaluations: number;
  anomaly_runs: number;
  reports: number;
  transformations: number;
  nodes: number;
  edges: number;
  files: number;
  input_rows: number | null;
  latest_output_rows: number | null;
  rows_removed: number | null;
  quality_before: number | null;
  quality_after: number | null;
  quality_delta: number | null;
  latest_job_id: string | null;
  latest_job_status: string | null;
}

export interface DatasetLineage {
  dataset: {
    id: string;
    name: string;
    original_filename: string;
    row_count: number;
    column_count: number;
    file_size: number;
    encoding: string;
    delimiter: string;
    status: DatasetStatus;
    quality_score: number | null;
    completeness: number | null;
    duplicate_count: number;
    created_at: string;
    updated_at: string;
    has_cleaned: boolean;
  };
  summary: LineageSummary;
  nodes: LineageNode[];
  edges: LineageEdge[];
  events: LineageEvent[];
  files: LineageFile[];
  transformations: LineageTransformation[];
  analyses: LineageAnalysis[];
  reports: LineageReport[];
  generated_at: string;
}

export interface LineageMeta {
  categories: LineageCategory[];
  node_types: LineageNodeType[];
  event_types: string[];
  export_formats: Array<'json' | 'csv'>;
  default_history_limit: number;
  max_history_limit: number;
  description: string;
}

export interface LineageHistory {
  dataset?: DatasetLineage['dataset'];
  events: LineageEvent[];
  count: number;
  returned: number;
  category: string;
  dataset_id?: string | null;
}

export type ComparisonChange = 'improved' | 'worsened' | 'unchanged' | 'info';
export type ComparisonBetter = 'higher' | 'lower' | 'neutral';
export type ComparisonUnit = 'score' | 'percent' | 'cells' | 'rows';

export interface ComparisonMetric {
  key: string;
  label: string;
  unit: ComparisonUnit;
  better: ComparisonBetter;
  description: string;
  before: number | null;
  after: number | null;
  delta: number | null;
  improvement_pct: number | null;
  change: ComparisonChange;
}

export interface ComparisonIssue {
  key: string;
  label: string;
  unit: ComparisonUnit;
  before: number;
  after: number;
  resolved: number;
  introduced: number;
  net_change: number;
  resolved_pct: number;
}

export interface ComparisonColumn {
  name: string;
  before_missing: number;
  after_missing: number;
  missing_delta: number;
  before_missing_pct: number;
  after_missing_pct: number;
  missing_fixed: number;
  missing_introduced: number;
  unique_before: number;
  unique_after: number;
  status: 'improved' | 'worsened' | 'unchanged';
}

export interface ComparisonAsset {
  role: string;
  name: string | null;
  exists: boolean;
  size_bytes: number;
  modified_at: string | null;
  rows: number;
  unique_rows: number;
  columns: number;
  cells: number;
  quality_score: number | null;
  completeness: number | null;
  duplicate_count: number;
  missing_values: number;
}

export interface ComparisonRun {
  job_id: string;
  status: string;
  mode: string;
  execution_mode: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  duration_seconds: number | null;
  hadoop_app_id: string | null;
  error: string | null;
  operations: string[];
  rows_before: number;
  rows_after: number;
  rows_removed: number;
  rows_removed_pct: number;
  duplicates_removed: number;
  missing_values_handled: number;
  quarantined_records: number;
  quality_before: number | null;
  quality_after: number | null;
  quality_delta: number | null;
  output_name: string | null;
  output_exists: boolean;
  output_size_bytes: number;
  quarantine_name: string | null;
  quarantine_exists: boolean;
}

export interface ComparisonSummary {
  verdict: 'improved' | 'worsened' | 'unchanged' | 'unavailable';
  headline: string;
  quality_before: number | null;
  quality_after: number | null;
  quality_delta: number | null;
  improved_metrics: string[];
  worsened_metrics: string[];
  unchanged_metrics: string[];
  improved_count: number;
  worsened_count: number;
  unchanged_count: number;
  resolved_total: number;
  introduced_total: number;
  changed_columns: number;
  improved_columns: number;
  worsened_columns: number;
  rows_removed: number;
  run_id: string;
}

export interface ComparisonDataset {
  id: string;
  name: string;
  original_filename: string;
  row_count: number;
  column_count: number;
  file_size: number;
  status: DatasetStatus;
  quality_score: number | null;
  completeness: number | null;
  duplicate_count: number;
  created_at: string;
  updated_at: string;
}

export interface QualityComparison {
  dataset: ComparisonDataset;
  run: ComparisonRun;
  summary: ComparisonSummary;
  metrics: ComparisonMetric[];
  issues: ComparisonIssue[];
  columns: ComparisonColumn[];
  sources: { before: ComparisonAsset; after: ComparisonAsset };
  operations: string[];
  generated_at: string;
}

export interface ComparisonRunSummary {
  job_id: string;
  status: string;
  mode: string;
  execution_mode: string;
  created_at: string;
  completed_at: string | null;
  duration_seconds: number | null;
  quality_before: number | null;
  quality_after: number | null;
  quality_delta: number | null;
  rows_before: number | null;
  rows_after: number | null;
  available: boolean;
  reason: string | null;
  hadoop_app_id: string | null;
  error: string | null;
}

export interface ComparisonRuns {
  dataset: ComparisonDataset;
  runs: ComparisonRunSummary[];
  count: number;
  available: number;
}

export interface ComparisonMeta {
  metrics: Array<{
    key: string;
    label: string;
    unit: ComparisonUnit;
    better: ComparisonBetter;
    description: string;
  }>;
  issues: Array<{ key: string; label: string; unit: ComparisonUnit }>;
  default_run: string;
  max_runs: number;
  default_run_limit: number;
  description: string;
}

export interface DistributedCluster {
  available: boolean;
  detail: string | null;
  execution_mode: string | null;
  java: { available?: boolean; version?: string | null; path?: string | null };
  hadoop: { available?: boolean; version?: string | null; path?: string | null };
  streaming_jar: { available?: boolean; path?: string | null };
  hdfs: { available?: boolean; detail?: string | null };
  yarn: { available?: boolean; detail?: string | null };
  checked_at?: number | null;
}

export interface DistributedMeta {
  engine: string;
  description: string;
  namespace: string;
  execution_modes: Array<{ id: string; label: string; distributed: boolean }>;
  cluster: DistributedCluster;
  settings: {
    integration_enabled: boolean;
    allow_local_fallback: boolean;
    configured_reducers: number;
    job_timeout_seconds: number;
    hdfs_namespace: string;
  };
  capabilities: string[];
  counter_labels: Array<{ key: string; label: string }>;
}

export interface DistributedPlan {
  mode: string;
  engine: string;
  hdfs_namespace: string;
  configured_reducers: number;
  estimated_mappers: number | null;
  estimated_mappers_note: string;
  fallback_available: boolean;
}

export interface DistributedReadiness {
  dataset: ComparisonDataset;
  ready: boolean;
  blockers: string[];
  cluster: DistributedCluster;
  input: {
    name: string | null;
    exists: boolean;
    size_bytes: number;
    rows: number | null;
    columns: number;
  };
  plan: DistributedPlan;
  checked_at: string;
}

export interface DistributedCounterRow {
  key: string;
  label: string;
  value: number;
}

export interface DistributedOutput {
  exists: boolean;
  name: string | null;
  size_bytes: number;
  modified_at: string | null;
  rows: number | null;
  quality_after: Record<string, any>;
}

export interface DistributedRun {
  job_id: string;
  dataset_id: string;
  dataset_name: string | null;
  status: string;
  requested_mode: string;
  execution_mode: string;
  distributed: boolean;
  engine: string;
  hadoop_job_id: string | null;
  tracking_url: string | null;
  configured_reducers: number | null;
  num_mappers: number | null;
  num_reducers: number | null;
  input_bytes: number | null;
  output_bytes: number | null;
  rows_in: number | null;
  rows_out: number | null;
  duplicates_removed: number | null;
  duration_seconds: number | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  fallback_reason: string | null;
  error: string | null;
  hdfs: {
    base: string;
    input: string;
    input_file: string;
    output: string;
  } | null;
  output: DistributedOutput;
  counter_rows: DistributedCounterRow[];
  counters: Record<string, number>;
}

export interface DistributedRuns {
  dataset: ComparisonDataset | null;
  runs: DistributedRun[];
  count: number;
  distributed: number;
  fallback: number;
  limit: number;
}

export interface DistributedHdfsEntry {
  path: string;
  name: string;
  type: 'file' | 'directory';
  permissions: string;
  replication: number | null;
  owner: string;
  group: string;
  size_bytes: number;
  modified: string;
}

export interface DistributedHdfs {
  path: string;
  namespace: string;
  available: boolean;
  detail: string | null;
  entries: DistributedHdfsEntry[];
  count: number;
  file_count: number;
  total_bytes: number;
  checked_at: string;
}

export interface DistributedJobDetail {
  run: DistributedRun;
  dataset: ComparisonDataset | null;
  logs: string[];
  hdfs_live: DistributedHdfs | null;
  generated_at: string;
}

export interface ClusterMeta {
  name: string;
  description: string;
  read_only: boolean;
  cache_ttl_seconds: number;
  probe_timeout_seconds: number;
  execution_mode: string;
  endpoints: { method: string; path: string; purpose: string }[];
  probes: { id: string; binary: string; command: string; purpose: string }[];
  warning_levels: string[];
  notes: string[];
}

export interface ClusterDataNode {
  name: string | null;
  hostname: string | null;
  decommission_status: string | null;
  capacity_bytes: number | null;
  used_bytes: number | null;
  non_dfs_used_bytes: number | null;
  remaining_bytes: number | null;
  used_percent: number | null;
  remaining_percent: number | null;
  blocks: number | null;
  last_contact: string | null;
}

export interface ClusterHdfs {
  available: boolean;
  detail: string | null;
  parsed?: boolean;
  safe_mode: string | null;
  safe_mode_detail?: string | null;
  capacity_bytes: number | null;
  present_capacity_bytes: number | null;
  used_bytes: number | null;
  remaining_bytes: number | null;
  used_percent: number | null;
  remaining_percent: number | null;
  blocks: {
    under_replicated: number | null;
    corrupt_replicas: number | null;
    missing: number | null;
    missing_with_replication_1: number | null;
    pending_deletion: number | null;
  };
  live_count: number;
  dead_count: number;
  datanodes: ClusterDataNode[];
}

export interface ClusterNodeManager {
  id: string;
  state: string;
  http_address: string;
  containers: number;
  memory_configured_mb: number | null;
  vcores_configured: number | null;
  memory_allocated_mb: number | null;
  vcores_allocated: number | null;
  labels: string | null;
}

export interface ClusterQueue {
  available: boolean;
  detail: string | null;
  scheduler?: string | null;
  name?: string | null;
  path?: string | null;
  state?: string | null;
  capacity_percent?: number | null;
  current_capacity_percent?: number | null;
  maximum_capacity_percent?: number | null;
  preemption?: string | null;
}

export interface ClusterApplication {
  id: string;
  name: string;
  type: string;
  user: string;
  queue: string;
  state: string;
  final_state: string;
  progress: number | null;
  tracking_url: string | null;
}

export interface ClusterApplicationCounts {
  total: number;
  active: number;
  running: number;
  accepted: number;
  submitted: number;
  finished: number;
  failed: number;
  killed: number;
}

export interface ClusterYarn {
  available: boolean;
  detail: string | null;
  total_nodes: number;
  running_nodes: number;
  unhealthy_nodes: number;
  decommissioned_nodes: number;
  lost_nodes: number;
  nodes: ClusterNodeManager[];
  queue: ClusterQueue;
  applications: ClusterApplication[];
  application_counts: ClusterApplicationCounts;
  application_detail: string | null;
}

export interface ClusterWarning {
  level: 'warning' | 'danger';
  code: string;
  message: string;
}

export interface ClusterOverview {
  available: boolean;
  detail: string;
  execution_mode: string;
  checked_at: string;
  cache_ttl_seconds: number;
  binaries: { hadoop: boolean; hdfs: boolean; yarn: boolean };
  hdfs: ClusterHdfs;
  yarn: ClusterYarn;
  warnings: ClusterWarning[];
}

export interface ClusterNodes {
  available: boolean;
  detail: string;
  checked_at: string;
  cache_ttl_seconds: number;
  hdfs: {
    available: boolean;
    detail: string | null;
    safe_mode: string | null;
    live_count: number;
    dead_count: number;
    datanodes: ClusterDataNode[];
  };
  yarn: {
    available: boolean;
    detail: string | null;
    total_nodes: number;
    running_nodes: number;
    unhealthy_nodes: number;
    decommissioned_nodes: number;
    lost_nodes: number;
    nodes: ClusterNodeManager[];
  };
  warnings: ClusterWarning[];
}

export interface ClusterApplications {
  available: boolean;
  detail: string | null;
  checked_at: string;
  cache_ttl_seconds: number;
  state: string;
  count: number;
  total: number;
  counts: ClusterApplicationCounts;
  applications: ClusterApplication[];
}

export interface Dataset {
  id: string;
  name: string;
  original_filename: string;
  file_size: number;
  encoding: string;
  delimiter: string;
  row_count: number;
  column_count: number;
  columns: string[];
  schema: Record<string, unknown>;
  missing_values: number;
  duplicate_count: number;
  invalid_dates: number;
  invalid_numeric: number;
  quality_score: number | null;
  completeness: number | null;
  status: DatasetStatus;
  created_at: string;
  updated_at: string;
  has_original: boolean;
  has_cleaned: boolean;
  cleaned_path?: string | null;
  quality?: QualityReport | null;
}

export type JobStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';

export interface JobSummary {
  original_records?: number;
  cleaned_records?: number;
  duplicates_removed?: number;
  empty_rows_removed?: number;
  missing_cells_before?: number;
  missing_values_handled?: number;
  invalid_dates?: number;
  invalid_numeric?: number;
  invalid_categorical?: number;
  quarantined_records?: number;
  operations_applied?: string[];
  quality_after?: QualityReport;
  mode?: string;
  [key: string]: unknown;
}

export interface Job {
  id: string;
  dataset_id: string;
  job_type: string;
  mode: 'local' | 'hadoop';
  execution_mode: 'local' | 'hadoop';
  status: JobStatus;
  progress: number | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  duration_seconds?: number | null;
  logs?: string;
  summary?: JobSummary;
  config?: Record<string, unknown>;
  error?: string | null;
  hadoop_app_id?: string | null;
  has_output?: boolean;
}

export interface Report {
  id: string;
  dataset_id: string | null;
  job_id: string | null;
  report_type: string;
  format: 'csv' | 'json' | 'pdf';
  summary?: Record<string, unknown>;
  created_at: string;
}

export interface ChartData {
  labels: string[];
  data: number[];
  title: string;
  type: string;
  backgroundColor?: string | string[];
  borderColor?: string | string[];
}

export interface DatasetSummary {
  total_records: number;
  average_delay: number;
  total_passengers: number;
  on_time_percentage: number;
  stations_count: number;
  platforms_count: number;
  quality_score: number;
}

export interface DatasetAnalytics {
  dataset_id: string;
  source: string;
  summary: DatasetSummary;
  charts: Record<string, ChartData>;
  schema: Record<string, unknown>;
}

export interface AnalyticsOverview {
  total_datasets: number;
  total_records: number;
  processed_records: number;
  average_delay: number;
  total_passengers: number;
  overall_quality_score: number;
  recent_jobs: Job[];
  latest_dataset: Dataset | null;
}

export interface PreviewData {
  columns: string[];
  rows: Record<string, string>[];
  preview_rows: number;
  total_rows: number;
  source?: string;
  dataset_id?: string;
}

export interface CleaningPreview {
  summary: JobSummary;
  preview: Record<string, unknown>[];
  columns: string[];
  quarantine_count: number;
}

export interface SystemStatus {
  application: { status: string; name: string; python_version: string; platform: string };
  java: { available: boolean; version?: string | null };
  hadoop: { available: boolean; version?: string | null };
  streaming_jar: { available: boolean; path?: string | null };
  hdfs: { available: boolean; detail?: string | null };
  yarn: { available: boolean; detail?: string | null };
  hadoop_available: boolean;
  hadoop_detail?: string | null;
  execution_mode?: string;
  wsl?: {
    available: boolean;
    distro?: string | null;
    user?: string | null;
    hadoop_home?: string | null;
    java_home?: string | null;
    conf_dir?: string | null;
    hadoop_home_exists?: boolean;
    java_home_exists?: boolean;
    conf_dir_exists?: boolean;
    warnings?: string[];
  } | null;
  config: {
    execution_mode?: string;
    hadoop_home: string;
    native_hadoop_home?: string;
    wsl_distro?: string;
    wsl_user?: string;
    wsl_hadoop_home?: string;
    wsl_java_home?: string;
    wsl_conf_dir?: string;
    yarn_rm_address: string;
    hdfs_namenode_address: string;
    max_upload_mb: number;
    hadoop_integration_enabled: boolean;
  };
  storage: {
    raw: number;
    processed: number;
    quarantine: number;
    reports: number;
    total: number;
    total_human: string;
  };
  directories: Record<string, { path: string; exists: boolean; writable: boolean }>;
}

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  database: string;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status = 0) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const RAW_BASE = ((import.meta as any)?.env?.VITE_API_BASE_URL as string) || '/api/v1';
const BASE = RAW_BASE.replace(/\/+$/, '');
const ORIGIN = BASE.replace(/\/api\/v1$/, '');
const DEFAULT_TIMEOUT = 20000;

function unwrap<T>(body: any): T {
  return (body && typeof body === 'object' && 'data' in body ? body.data : body) as T;
}

function notifyUnauthorized() {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('railguard:unauthorized'));
  }
}

async function authHeaders(base?: HeadersInit): Promise<Headers> {
  const headers = new Headers(base || {});
  const token = await getAccessToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  return headers;
}

function filenameFromDisposition(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8?.[1]) {
    try {
      return decodeURIComponent(utf8[1].trim());
    } catch {
      return utf8[1].trim();
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain?.[1]?.trim() || fallback;
}

async function request<T>(path: string, options: RequestInit = {}, timeout = DEFAULT_TIMEOUT): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const headers = await authHeaders(options.headers);
    const res = await fetch(`${BASE}${path}`, {
      ...options,
      headers,
      signal: controller.signal,
    });
    const text = await res.text();
    let body: any = {};
    if (text) {
      try {
        body = JSON.parse(text);
      } catch {
        body = { error: text };
      }
    }
    if (!res.ok || body?.success === false) {
      if (res.status === 401) notifyUnauthorized();
      throw new ApiError(body?.error || `Request failed (HTTP ${res.status})`, res.status);
    }
    return body as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if ((err as any)?.name === 'AbortError') {
      throw new ApiError('The request timed out. Please try again.', 0);
    }
    throw new ApiError('Could not reach the backend API. Is the server running?', 0);
  } finally {
    clearTimeout(timer);
  }
}

async function rawRequest<T>(url: string, timeout = 10000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const res = await fetch(url, { signal: controller.signal });
    if (!res.ok) throw new ApiError(`Request failed (HTTP ${res.status})`, res.status);
    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if ((err as any)?.name === 'AbortError') {
      throw new ApiError('The request timed out.', 0);
    }
    throw new ApiError('Could not reach the backend API.', 0);
  } finally {
    clearTimeout(timer);
  }
}

function pickArray<T>(data: any, key: string): T[] {
  if (Array.isArray(data)) return data;
  if (data && Array.isArray(data[key])) return data[key];
  return [];
}

export class ApiService {
  /* -------- auth -------- */
  async me(): Promise<{ id: string; email: string; role: 'user' | 'admin' }> {
    const body = await request<any>('/auth/me');
    return unwrap<any>(body)?.user;
  }

  /* -------- health -------- */
  async healthCheck(): Promise<HealthStatus> {
    return rawRequest<HealthStatus>(`${ORIGIN}/health`);
  }

  /** Download a protected file with the current bearer token. */
  async download(url: string, fallbackName = 'download.csv', timeout = 120000): Promise<void> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    try {
      const headers = await authHeaders();
      const res = await fetch(url, { headers, signal: controller.signal });
      if (!res.ok) {
        if (res.status === 401) notifyUnauthorized();
        throw new ApiError(`Download failed (HTTP ${res.status})`, res.status);
      }
      const blob = await res.blob();
      const name = filenameFromDisposition(res.headers.get('Content-Disposition'), fallbackName);
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = objectUrl;
      link.download = name;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(objectUrl);
    } catch (err) {
      if (err instanceof ApiError) throw err;
      if ((err as any)?.name === 'AbortError') {
        throw new ApiError('The download timed out. Please try again.', 0);
      }
      throw new ApiError('The download could not be completed.', 0);
    } finally {
      clearTimeout(timer);
    }
  }

  async getSystemStatus(refresh = false): Promise<SystemStatus> {
    // Probing Hadoop inside WSL can take a while on a cold JVM, so allow more
    // time than the default for this one endpoint.
    const body = await request<any>(
      refresh ? '/system/status?refresh=1' : '/system/status',
      {},
      45000,
    );
    return unwrap<SystemStatus>(body);
  }

  /* -------- datasets -------- */
  async listDatasets(filters?: { status?: string; search?: string }): Promise<Dataset[]> {
    let url = '/datasets';
    if (filters) {
      const p = new URLSearchParams();
      if (filters.status && filters.status !== 'all') p.append('status', filters.status);
      if (filters.search) p.append('search', filters.search);
      if (p.toString()) url += `?${p}`;
    }
    const body = await request<any>(url);
    return pickArray<Dataset>(unwrap<any>(body), 'datasets');
  }

  async getDataset(id: string): Promise<Dataset | null> {
    const body = await request<any>(`/datasets/${id}`);
    const data = unwrap<any>(body);
    return data?.dataset ?? null;
  }

  async getDatasetQuality(id: string): Promise<{ quality: QualityReport | null; dataset: any }> {
    const body = await request<any>(`/datasets/${id}/quality`);
    return unwrap(body);
  }

  async getDatasetProfile(
    id: string,
    opts: { source?: 'original' | 'cleaned'; refresh?: boolean } = {},
  ): Promise<DatasetProfile> {
    const p = new URLSearchParams({ source: opts.source ?? 'original' });
    if (opts.refresh) p.append('refresh', '1');
    const body = await request<any>(`/datasets/${id}/profile?${p}`, {}, 60000);
    return unwrap<{ profile: DatasetProfile }>(body).profile;
  }

  /* -------- quality rules -------- */
  async listRules(filters: { dimension?: string; enabled?: boolean } = {}): Promise<QualityRule[]> {
    const p = new URLSearchParams();
    if (filters.dimension) p.append('dimension', filters.dimension);
    if (filters.enabled) p.append('enabled', '1');
    const body = await request<any>(`/rules${p.toString() ? `?${p}` : ''}`);
    return pickArray<QualityRule>(unwrap<any>(body), 'rules');
  }

  async getRuleMeta(): Promise<RuleMeta> {
    const body = await request<any>('/rules/meta');
    return unwrap<RuleMeta>(body);
  }

  async createRule(payload: Record<string, any>): Promise<QualityRule> {
    const body = await request<any>('/rules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return unwrap<{ rule: QualityRule }>(body).rule;
  }

  async updateRule(id: string, payload: Record<string, any>): Promise<QualityRule> {
    const body = await request<any>(`/rules/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return unwrap<{ rule: QualityRule }>(body).rule;
  }

  async deleteRule(id: string): Promise<void> {
    await request(`/rules/${id}`, { method: 'DELETE' });
  }

  async getDatasetEvaluation(
    id: string,
    opts: { source?: 'original' | 'cleaned'; refresh?: boolean } = {},
  ): Promise<RuleEvaluation> {
    const p = new URLSearchParams({ source: opts.source ?? 'original' });
    if (opts.refresh) p.append('refresh', '1');
    const body = await request<any>(`/datasets/${id}/rules/evaluation?${p}`, {}, 90000);
    return unwrap<{ evaluation: RuleEvaluation }>(body).evaluation;
  }

  async getEvaluationHistory(id: string, limit = 10): Promise<RuleEvaluationSummary[]> {
    const body = await request<any>(`/datasets/${id}/rules/history?limit=${limit}`);
    return pickArray<RuleEvaluationSummary>(unwrap<any>(body), 'evaluations');
  }

  /* -------- anomaly detection -------- */
  async getAnomalyMeta(): Promise<AnomalyMeta> {
    const body = await request<any>('/anomalies/meta');
    return unwrap<AnomalyMeta>(body);
  }

  async getDatasetAnomalies(
    id: string,
    opts: {
      source?: 'original' | 'cleaned';
      method?: AnomalyMethod;
      sensitivity?: AnomalySensitivity;
      refresh?: boolean;
    } = {},
  ): Promise<AnomalyResult> {
    const p = new URLSearchParams({
      source: opts.source ?? 'original',
      method: opts.method ?? 'hybrid',
      sensitivity: opts.sensitivity ?? 'medium',
    });
    if (opts.refresh) p.append('refresh', '1');
    const body = await request<any>(`/datasets/${id}/anomalies?${p}`, {}, 90000);
    return unwrap<{ anomalies: AnomalyResult }>(body).anomalies;
  }

  async getAnomalyHistory(id: string, limit = 10): Promise<AnomalyRunSummary[]> {
    const body = await request<any>(`/datasets/${id}/anomalies/history?limit=${limit}`);
    return unwrap<{ runs: AnomalyRunSummary[]; count: number }>(body).runs;
  }

  /* -------- data lineage -------- */
  async getLineageMeta(): Promise<LineageMeta> {
    const body = await request<any>('/lineage/meta');
    return unwrap<LineageMeta>(body);
  }

  async getDatasetLineage(id: string): Promise<DatasetLineage> {
    const body = await request<any>(`/datasets/${id}/lineage`, {}, 45000);
    return unwrap<{ lineage: DatasetLineage }>(body).lineage;
  }

  async getLineageHistory(
    id: string,
    opts: { limit?: number; category?: string } = {},
  ): Promise<LineageHistory> {
    const p = new URLSearchParams({ limit: String(opts.limit ?? 50) });
    if (opts.category && opts.category !== 'all') p.append('category', opts.category);
    const body = await request<any>(`/datasets/${id}/lineage/history?${p}`);
    return unwrap<LineageHistory>(body);
  }

  async getGlobalLineageHistory(
    opts: { limit?: number; category?: string; datasetId?: string } = {},
  ): Promise<LineageHistory> {
    const p = new URLSearchParams({ limit: String(opts.limit ?? 50) });
    if (opts.category && opts.category !== 'all') p.append('category', opts.category);
    if (opts.datasetId) p.append('dataset_id', opts.datasetId);
    const body = await request<any>(`/lineage/history?${p}`);
    return unwrap<LineageHistory>(body);
  }

  getLineageExportUrl(id: string, format: 'json' | 'csv'): string {
    return `${BASE}/datasets/${id}/lineage/export?format=${format}`;
  }

  /* -------- before vs after comparison -------- */
  async getComparisonMeta(): Promise<ComparisonMeta> {
    const body = await request<any>('/comparison/meta');
    return unwrap<ComparisonMeta>(body);
  }

  async getDatasetComparison(id: string, jobId?: string): Promise<QualityComparison> {
    const query = jobId ? `?job_id=${encodeURIComponent(jobId)}` : '';
    const body = await request<any>(`/datasets/${id}/comparison${query}`, {}, 45000);
    return unwrap<{ comparison: QualityComparison }>(body).comparison;
  }

  async getComparisonRuns(id: string, limit = 25): Promise<ComparisonRuns> {
    const body = await request<any>(`/datasets/${id}/comparison/runs?limit=${limit}`);
    return unwrap<ComparisonRuns>(body);
  }

  /* -------- real Hadoop distributed processing -------- */
  async getDistributedMeta(): Promise<DistributedMeta> {
    const body = await request<any>('/distributed/meta');
    return unwrap<DistributedMeta>(body);
  }

  async getDistributedReadiness(id: string): Promise<DistributedReadiness> {
    const body = await request<any>(
      `/distributed/readiness?dataset_id=${encodeURIComponent(id)}`,
      {},
      45000,
    );
    return unwrap<DistributedReadiness>(body);
  }

  async getDistributedRuns(datasetId?: string, limit = 25): Promise<DistributedRuns> {
    const p = new URLSearchParams({ limit: String(limit) });
    if (datasetId) p.append('dataset_id', datasetId);
    const body = await request<any>(`/distributed/runs?${p}`);
    return unwrap<DistributedRuns>(body);
  }

  async getDistributedJob(id: string, live = false): Promise<DistributedJobDetail> {
    const body = await request<any>(
      `/jobs/${id}/distributed${live ? '?live=1' : ''}`,
      {},
      60000,
    );
    return unwrap<DistributedJobDetail>(body);
  }

  async getHdfsInventory(path = '/railguard/jobs'): Promise<DistributedHdfs> {
    const body = await request<any>(
      `/distributed/hdfs?path=${encodeURIComponent(path)}`,
      {},
      45000,
    );
    return unwrap<DistributedHdfs>(body);
  }

  /* -------- Hadoop cluster monitoring -------- */
  async getClusterMeta(): Promise<ClusterMeta> {
    const body = await request<any>('/cluster/meta');
    return unwrap<ClusterMeta>(body);
  }

  async getClusterOverview(refresh = false): Promise<ClusterOverview> {
    const body = await request<any>(
      `/cluster/overview${refresh ? '?refresh=1' : ''}`,
      {},
      90000,
    );
    return unwrap<ClusterOverview>(body);
  }

  async getClusterNodes(refresh = false): Promise<ClusterNodes> {
    const body = await request<any>(
      `/cluster/nodes${refresh ? '?refresh=1' : ''}`,
      {},
      90000,
    );
    return unwrap<ClusterNodes>(body);
  }

  async getClusterApplications(
    opts: { limit?: number; state?: 'all' | 'active'; refresh?: boolean } = {},
  ): Promise<ClusterApplications> {
    const p = new URLSearchParams({ limit: String(opts.limit ?? 25), state: opts.state ?? 'all' });
    if (opts.refresh) p.append('refresh', '1');
    const body = await request<any>(`/cluster/applications?${p}`, {}, 90000);
    return unwrap<ClusterApplications>(body);
  }

  async getDatasetPreview(id: string, opts: { limit?: number; source?: 'original' | 'cleaned' } = {}): Promise<PreviewData> {
    const p = new URLSearchParams();
    p.append('limit', String(opts.limit ?? 50));
    if (opts.source) p.append('source', opts.source);
    const body = await request<any>(`/datasets/${id}/preview?${p}`);
    return unwrap<PreviewData>(body);
  }

  async deleteDataset(id: string): Promise<void> {
    await request(`/datasets/${id}`, { method: 'DELETE' });
  }

  datasetDownloadUrl(id: string, kind: 'original' | 'cleaned'): string {
    return `${BASE}/datasets/${id}/download/${kind}`;
  }

  /* -------- uploads -------- */
  async uploadDataset(formData: FormData): Promise<Dataset> {
    const body = await request<any>(
      '/uploads',
      { method: 'POST', body: formData },
      120000,
    );
    const data = unwrap<any>(body);
    return data?.dataset as Dataset;
  }

  /* -------- cleaning -------- */
  async previewCleaning(datasetId: string, config: Record<string, unknown>): Promise<CleaningPreview> {
    const body = await request<any>(
      '/cleaning/preview',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dataset_id: datasetId, config }),
      },
      60000,
    );
    return unwrap<CleaningPreview>(body);
  }

  /* -------- jobs -------- */
  async listJobs(filters?: { status?: string; dataset_id?: string }): Promise<Job[]> {
    let url = '/jobs';
    if (filters) {
      const p = new URLSearchParams();
      if (filters.status && filters.status !== 'all') p.append('status', filters.status);
      if (filters.dataset_id) p.append('dataset_id', filters.dataset_id);
      if (p.toString()) url += `?${p}`;
    }
    const body = await request<any>(url);
    return pickArray<Job>(unwrap<any>(body), 'jobs');
  }

  async getJob(id: string): Promise<Job | null> {
    const body = await request<any>(`/jobs/${id}`);
    const data = unwrap<any>(body);
    return data?.job ?? null;
  }

  async startJob(datasetId: string, config: Record<string, unknown>, mode: 'local' | 'hadoop' = 'local'): Promise<Job> {
    const body = await request<any>(
      '/jobs',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dataset_id: datasetId, mode, config }),
      },
      30000,
    );
    const data = unwrap<any>(body);
    return data?.job as Job;
  }

  async cancelJob(id: string): Promise<Job> {
    const body = await request<any>(`/jobs/${id}/cancel`, { method: 'POST' });
    const data = unwrap<any>(body);
    return data?.job as Job;
  }

  jobOutputUrl(id: string): string {
    return `${BASE}/jobs/${id}/output`;
  }

  /* -------- analytics -------- */
  async getAnalyticsOverview(): Promise<AnalyticsOverview> {
    const body = await request<any>('/analytics/overview', {}, 60000);
    return unwrap<AnalyticsOverview>(body);
  }

  async getCharts(datasetId: string, source: 'auto' | 'original' | 'cleaned' = 'auto'): Promise<DatasetAnalytics> {
    const p = new URLSearchParams({ dataset_id: datasetId, source });
    const body = await request<any>(`/analytics/charts?${p}`, {}, 60000);
    return unwrap<DatasetAnalytics>(body);
  }

  /* -------- reports -------- */
  async listReports(filters?: { dataset_id?: string }): Promise<Report[]> {
    let url = '/reports';
    if (filters?.dataset_id) {
      url += `?dataset_id=${encodeURIComponent(filters.dataset_id)}`;
    }
    const body = await request<any>(url);
    return pickArray<Report>(unwrap<any>(body), 'reports');
  }

  async generateReport(
    datasetId: string,
    reportType: 'quality' | 'cleaning' | 'full',
    format: 'json' | 'csv' | 'pdf',
  ): Promise<Report> {
    const body = await request<any>(
      '/reports',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dataset_id: datasetId, report_type: reportType, format }),
      },
      60000,
    );
    const data = unwrap<any>(body);
    return data?.report as Report;
  }

  reportDownloadUrl(id: string): string {
    return `${BASE}/reports/${id}/download`;
  }
}

export const api = new ApiService();
