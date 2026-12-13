"""SQLite schema, legacy upgrade and startup-recovery statements.

The ``SCHEMA`` string is the SQLite DDL that shipped before the adapter seam.
It is moved here verbatim: seven tables, their constraints and six indexes.
Phase 2.1 does not introduce a migration system.
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    cleaned_path TEXT,
    file_size INTEGER NOT NULL DEFAULT 0,
    encoding TEXT,
    delimiter TEXT,
    row_count INTEGER NOT NULL DEFAULT 0,
    column_count INTEGER NOT NULL DEFAULT 0,
    columns_json TEXT NOT NULL DEFAULT '[]',
    schema_json TEXT NOT NULL DEFAULT '{}',
    missing_values INTEGER NOT NULL DEFAULT 0,
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    invalid_dates INTEGER NOT NULL DEFAULT 0,
    invalid_numeric INTEGER NOT NULL DEFAULT 0,
    quality_score REAL,
    completeness REAL,
    status TEXT NOT NULL DEFAULT 'uploaded',
    quality_json TEXT NOT NULL DEFAULT '{}',
    processing_mode TEXT,
    owner_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    job_type TEXT NOT NULL DEFAULT 'cleaning',
    mode TEXT NOT NULL DEFAULT 'local',
    execution_mode TEXT NOT NULL DEFAULT 'local',
    status TEXT NOT NULL DEFAULT 'queued',
    progress REAL,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    duration_seconds REAL,
    hadoop_app_id TEXT,
    output_path TEXT,
    quarantine_path TEXT,
    summary_json TEXT NOT NULL DEFAULT '{}',
    config_json TEXT NOT NULL DEFAULT '{}',
    logs TEXT NOT NULL DEFAULT '',
    error TEXT,
    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
);

CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    job_id TEXT,
    report_type TEXT NOT NULL DEFAULT 'quality',
    format TEXT NOT NULL DEFAULT 'json',
    path TEXT NOT NULL,
    summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dataset_profiles (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'original',
    source_path TEXT NOT NULL DEFAULT '',
    source_mtime REAL NOT NULL DEFAULT 0,
    rows INTEGER NOT NULL DEFAULT 0,
    columns INTEGER NOT NULL DEFAULT 0,
    profile_json TEXT NOT NULL DEFAULT '{}',
    generated_at TEXT NOT NULL,
    UNIQUE(dataset_id, source),
    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
);

CREATE TABLE IF NOT EXISTS quality_rules (
    id TEXT PRIMARY KEY,
    rule_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    dimension TEXT NOT NULL,
    rule_type TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT 'column',
    column_name TEXT,
    params_json TEXT NOT NULL DEFAULT '{}',
    severity TEXT NOT NULL DEFAULT 'medium',
    max_violation_percentage REAL NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    builtin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rule_evaluations (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'original',
    source_mtime REAL NOT NULL DEFAULT 0,
    rules_signature TEXT NOT NULL DEFAULT '',
    rows INTEGER NOT NULL DEFAULT 0,
    rules_total INTEGER NOT NULL DEFAULT 0,
    rules_passed INTEGER NOT NULL DEFAULT 0,
    rules_failed INTEGER NOT NULL DEFAULT 0,
    rules_skipped INTEGER NOT NULL DEFAULT 0,
    overall_score REAL,
    summary_json TEXT NOT NULL DEFAULT '{}',
    results_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
);

CREATE TABLE IF NOT EXISTS anomaly_runs (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'original',
    source_mtime REAL NOT NULL DEFAULT 0,
    signature TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT 'statistical',
    sensitivity TEXT NOT NULL DEFAULT 'medium',
    rows INTEGER NOT NULL DEFAULT 0,
    columns INTEGER NOT NULL DEFAULT 0,
    anomaly_count INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    results_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY(dataset_id) REFERENCES datasets(id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_dataset ON jobs(dataset_id);
CREATE INDEX IF NOT EXISTS idx_datasets_created ON datasets(created_at);
CREATE INDEX IF NOT EXISTS idx_profiles_dataset ON dataset_profiles(dataset_id);
CREATE INDEX IF NOT EXISTS idx_rules_dimension ON quality_rules(dimension);
CREATE INDEX IF NOT EXISTS idx_rule_evaluations_dataset ON rule_evaluations(dataset_id, source, created_at);
CREATE INDEX IF NOT EXISTS idx_anomaly_runs_dataset ON anomaly_runs(dataset_id, source, created_at);
"""

# The application tables every usable RailGuard metadata database must contain.
TABLES = (
    'anomaly_runs',
    'dataset_profiles',
    'datasets',
    'jobs',
    'quality_rules',
    'reports',
    'rule_evaluations',
)

# Legacy upgrade applied to databases created before ``execution_mode`` existed.
JOBS_TABLE_INFO_SQL = 'PRAGMA table_info(jobs)'
EXECUTION_MODE_COLUMN = 'execution_mode'
ADD_EXECUTION_MODE_SQL = (
    "ALTER TABLE jobs ADD COLUMN execution_mode TEXT NOT NULL DEFAULT 'local'"
)
BACKFILL_EXECUTION_MODE_SQL = (
    "UPDATE jobs SET execution_mode = mode "
    "WHERE execution_mode = 'local' AND mode = 'hadoop'"
)
DATASETS_TABLE_INFO_SQL = 'PRAGMA table_info(datasets)' 
OWNER_ID_COLUMN = 'owner_id'
ADD_OWNER_ID_SQL = 'ALTER TABLE datasets ADD COLUMN owner_id TEXT'
OWNER_ID_INDEX_SQL = (
    'CREATE INDEX IF NOT EXISTS idx_datasets_owner_id ON datasets(owner_id)'
)

# Any job left running/queued from a previous process is genuinely interrupted;
# it is marked failed rather than left with a false status. ``{now}`` is rendered
# from the active dialect so the SQLite output stays exactly ``datetime('now')``.
RECOVER_INTERRUPTED_JOBS_SQL = (
    "UPDATE jobs SET status='failed', "
    "error=COALESCE(error, 'Interrupted by application restart'), "
    "completed_at=COALESCE(completed_at, {now}) "
    "WHERE status IN ('running','queued')"
)
RECOVER_PROCESSING_DATASETS_SQL = (
    "UPDATE datasets SET status='failed', updated_at={now} "
    "WHERE status='processing'"
)
