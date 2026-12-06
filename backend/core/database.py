"""SQLite persistence layer for the Railway Data Quality System.

All dataset, job and report metadata is persisted so that history survives
Flask restarts. Connections are opened per-operation (thread-safe) with WAL mode
enabled to allow the background processing thread and request handlers to share
the database safely.
"""
import json
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from backend.core.config import BaseConfig

_WRITE_LOCK = threading.Lock()
_IDENTIFIER_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def _identifier(name: str) -> str:
    """Validate a SQL identifier before interpolating it into a statement.

    Table and column names cannot be bound as ``?`` parameters, so the only safe
    option is an allow-list. Callers pass internal schema names, never user
    input, but validating here makes that guarantee explicit.
    """
    if not isinstance(name, str) or not _IDENTIFIER_RE.match(name):
        raise ValueError(f'Unsafe SQL identifier: {name!r}')
    return name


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


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Return a new SQLite connection with row dict-like access."""
    path = Path(db_path or BaseConfig.DATABASE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    """Create the schema and recover any jobs interrupted by a restart."""
    BaseConfig.ensure_dirs()
    with _WRITE_LOCK:
        conn = get_connection(db_path)
        try:
            conn.executescript(SCHEMA)
            columns = {row['name'] for row in conn.execute('PRAGMA table_info(jobs)').fetchall()}
            if 'execution_mode' not in columns:
                conn.execute("ALTER TABLE jobs ADD COLUMN execution_mode TEXT NOT NULL DEFAULT 'local'")
                conn.execute("UPDATE jobs SET execution_mode = mode WHERE execution_mode = 'local' AND mode = 'hadoop'")
            # Any job left running/queued from a previous process is genuinely
            # interrupted; mark it honestly rather than leaving a false status.
            conn.execute(
                "UPDATE jobs SET status='failed', "
                "error=COALESCE(error, 'Interrupted by application restart'), "
                "completed_at=COALESCE(completed_at, datetime('now')) "
                "WHERE status IN ('running','queued')"
            )
            conn.execute(
                "UPDATE datasets SET status='failed', updated_at=datetime('now') "
                "WHERE status='processing'"
            )
            conn.commit()
        finally:
            conn.close()


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {k: row[k] for k in row.keys()}


def query_all(sql: str, params: Iterable[Any] = (), db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(sql, tuple(params)).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def query_one(sql: str, params: Iterable[Any] = (), db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    rows = query_all(sql, params, db_path)
    return rows[0] if rows else None


def execute(sql: str, params: Iterable[Any] = (), db_path: Optional[Path] = None) -> int:
    """Execute a write statement and return lastrowid / affected count."""
    with _WRITE_LOCK:
        conn = get_connection(db_path)
        try:
            cur = conn.execute(sql, tuple(params))
            conn.commit()
            return cur.rowcount if cur.rowcount and cur.rowcount > 0 else cur.lastrowid or 0
        finally:
            conn.close()


def insert_json_row(table: str, data: Dict[str, Any], db_path: Optional[Path] = None) -> None:
    """Insert a row whose dict values may include JSON-serialisable structures.

    Lists/dicts are JSON-encoded automatically. None stays None.
    """
    table = _identifier(table)
    cols = [_identifier(c) for c in data.keys()]
    values = []
    for c in cols:
        v = data[c]
        if isinstance(v, (dict, list)):
            v = json.dumps(v)
        values.append(v)
    placeholders = ', '.join(['?'] * len(cols))
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})"  # identifiers allow-listed above  # nosec B608
    execute(sql, values, db_path)


def update_json_row(table: str, row_id: str, data: Dict[str, Any], id_col: str = 'id',
                    db_path: Optional[Path] = None) -> None:
    if not data:
        return
    table = _identifier(table)
    id_col = _identifier(id_col)
    sets = []
    values = []
    for c, v in data.items():
        sets.append(f'{_identifier(c)} = ?')
        if isinstance(v, (dict, list)):
            v = json.dumps(v)
        values.append(v)
    values.append(row_id)
    sql = f"UPDATE {table} SET {', '.join(sets)} WHERE {id_col} = ?"  # identifiers allow-listed above  # nosec B608
    execute(sql, values, db_path)


def json_load(value: Any, default: Any = None) -> Any:
    if value is None or value == '':
        return default if default is not None else {}
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return default if default is not None else {}
