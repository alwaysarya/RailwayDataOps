-- Phase 2.2-I initial PostgreSQL schema.
--
-- Parity choices (ADR-0010):
--   * identifiers stay TEXT (32-character hex values are not rewritten);
--   * timestamps stay TEXT ISO-8601 values so API shapes and ordering do not
--     change;
--   * JSON stays TEXT, preserving key order, whitespace and array/object shape;
--   * enabled/builtin stay SMALLINT 0/1 so service SQL needs no rewrite;
--   * REAL stays DOUBLE PRECISION so the 1e-6 source_mtime cache check works;
--   * reports intentionally has no foreign key, matching SQLite.

CREATE TABLE datasets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    cleaned_path TEXT,
    file_size BIGINT NOT NULL DEFAULT 0,
    encoding TEXT,
    delimiter TEXT,
    row_count BIGINT NOT NULL DEFAULT 0,
    column_count BIGINT NOT NULL DEFAULT 0,
    columns_json TEXT NOT NULL DEFAULT '[]',
    schema_json TEXT NOT NULL DEFAULT '{}',
    missing_values BIGINT NOT NULL DEFAULT 0,
    duplicate_count BIGINT NOT NULL DEFAULT 0,
    invalid_dates BIGINT NOT NULL DEFAULT 0,
    invalid_numeric BIGINT NOT NULL DEFAULT 0,
    quality_score DOUBLE PRECISION,
    completeness DOUBLE PRECISION,
    status TEXT NOT NULL DEFAULT 'uploaded',
    quality_json TEXT NOT NULL DEFAULT '{}',
    processing_mode TEXT,
    owner_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    job_type TEXT NOT NULL DEFAULT 'cleaning',
    mode TEXT NOT NULL DEFAULT 'local',
    execution_mode TEXT NOT NULL DEFAULT 'local',
    status TEXT NOT NULL DEFAULT 'queued',
    progress DOUBLE PRECISION,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    duration_seconds DOUBLE PRECISION,
    hadoop_app_id TEXT,
    output_path TEXT,
    quarantine_path TEXT,
    summary_json TEXT NOT NULL DEFAULT '{}',
    config_json TEXT NOT NULL DEFAULT '{}',
    logs TEXT NOT NULL DEFAULT '',
    error TEXT,
    CONSTRAINT fk_jobs_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

-- No foreign key on dataset_id/job_id: this matches the SQLite contract and the
-- service layer deletes reports explicitly.
CREATE TABLE reports (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    job_id TEXT,
    report_type TEXT NOT NULL DEFAULT 'quality',
    format TEXT NOT NULL DEFAULT 'json',
    path TEXT NOT NULL,
    summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE dataset_profiles (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'original',
    source_path TEXT NOT NULL DEFAULT '',
    source_mtime DOUBLE PRECISION NOT NULL DEFAULT 0,
    rows BIGINT NOT NULL DEFAULT 0,
    columns BIGINT NOT NULL DEFAULT 0,
    profile_json TEXT NOT NULL DEFAULT '{}',
    generated_at TEXT NOT NULL,
    CONSTRAINT uq_dataset_profiles_dataset_source UNIQUE (dataset_id, source),
    CONSTRAINT fk_dataset_profiles_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

CREATE TABLE quality_rules (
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
    max_violation_percentage DOUBLE PRECISION NOT NULL DEFAULT 0,
    enabled SMALLINT NOT NULL DEFAULT 1,
    builtin SMALLINT NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE rule_evaluations (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'original',
    source_mtime DOUBLE PRECISION NOT NULL DEFAULT 0,
    rules_signature TEXT NOT NULL DEFAULT '',
    rows BIGINT NOT NULL DEFAULT 0,
    rules_total BIGINT NOT NULL DEFAULT 0,
    rules_passed BIGINT NOT NULL DEFAULT 0,
    rules_failed BIGINT NOT NULL DEFAULT 0,
    rules_skipped BIGINT NOT NULL DEFAULT 0,
    overall_score DOUBLE PRECISION,
    summary_json TEXT NOT NULL DEFAULT '{}',
    results_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    CONSTRAINT fk_rule_evaluations_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

CREATE TABLE anomaly_runs (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'original',
    source_mtime DOUBLE PRECISION NOT NULL DEFAULT 0,
    signature TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT 'statistical',
    sensitivity TEXT NOT NULL DEFAULT 'medium',
    rows BIGINT NOT NULL DEFAULT 0,
    columns BIGINT NOT NULL DEFAULT 0,
    anomaly_count BIGINT NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    results_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    CONSTRAINT fk_anomaly_runs_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

CREATE INDEX idx_jobs_dataset ON jobs (dataset_id);
CREATE INDEX idx_datasets_created ON datasets (created_at);
CREATE INDEX idx_datasets_owner_id ON datasets (owner_id);
CREATE INDEX idx_profiles_dataset ON dataset_profiles (dataset_id);
CREATE INDEX idx_rules_dimension ON quality_rules (dimension);
CREATE INDEX idx_rule_evaluations_dataset ON rule_evaluations (dataset_id, source, created_at);
CREATE INDEX idx_anomaly_runs_dataset ON anomaly_runs (dataset_id, source, created_at);
