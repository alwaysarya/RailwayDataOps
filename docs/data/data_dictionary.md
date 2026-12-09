# RailGuard Data Dictionary — SQLite Baseline

> **Status:** Phase 2.2-P data dictionary, updated by Phase 2.2-I.
> **Scope:** documents the **SQLite** metadata schema and the application
> behaviour that writes and reads it, plus the implemented PostgreSQL mapping.
> **PostgreSQL column:** the types shown are implemented by
> [ADR-0010](../adr/0010-postgresql-type-mapping.md) and the initial PostgreSQL
> migration. JSONB, `timestamptz` and `BOOLEAN` conversion remains out of scope.
> Decisions and rationale are in [data_contracts.md](data_contracts.md).
> **Authority:** `backend/core/db/schema.py` is the DDL source of truth. Service
> SQL and the database tests define the behavioural contract.
> **Verified:** 2026-12-07 against `main` at
> `0ffee0e81cf2bfd68e5df066af1edfc9fd0a1db9`, by read-only source inspection.
> No database connection, migration, test run or code change was made during that
> inspection. The earlier documentation-writing session did run the full test
> suite (371 passed, 1 skipped, 4 pre-existing deprecation warnings); no tests
> were run during the subsequent independent read-only review.

Legend:

- **Verified** — read directly from source or asserted by an existing test.
- **ADR-0010** — PostgreSQL mapping implemented in Phase 2.2-I. JSONB,
  `timestamptz` and `BOOLEAN` conversion is a separate, later decision; see
  [data_contracts.md](data_contracts.md).

---

## 1. Scope and authority

This dictionary covers the seven tables created by the `SCHEMA` string in
`backend/core/db/schema.py:8-142`:

1. `datasets`
2. `jobs`
3. `reports`
4. `dataset_profiles`
5. `quality_rules`
6. `rule_evaluations`
7. `anomaly_runs`

It also covers the six explicit indexes (`schema.py:136-141`), the four declared
foreign keys, the intentional absence of a foreign key on `reports`, the legacy
`execution_mode` upgrade (`schema.py:144-153`) and startup recovery
(`schema.py:155-167`).

The actual schema is described here. No future or assumed column is invented.
Columns that exist but are not used by current application code are called out
explicitly.

---

## 2. Global conventions

### 2.1 Identifier convention — Verified

- Application-generated primary keys are `uuid.uuid4().hex`: a **32-character
  lowercase hexadecimal string, no dashes**. Call sites:
  `dataset_service.py:139`, `job_service.py:104`, `report_service.py:187`,
  `profiling_service.py:449`, `quality_rules_service.py:213,413,962`,
  `anomaly_service.py:679`.
- All identifiers are stored as SQLite `TEXT`, never as a native UUID type.
- `quality_rules.rule_key` is a separate unique business key. Built-in rules
  generate their keys in `_builtin_definitions`
  (`quality_rules_service.py:114-191`): the fixed keys `builtin.row_count`,
  `builtin.required_columns`, `builtin.duplicate_rows`, `builtin.valid_status`
  and `builtin.departure_after_arrival`, plus field-derived
  `builtin.not_null.{field}`, `builtin.numeric.{field}` and
  `builtin.valid_date.{field}`. `configs/quality_rules.yaml` supplies the field
  and status configuration those keys are generated from; it does not declare
  the rule keys themselves. Custom rules use `custom.{rule_id}`
  (`quality_rules_service.py:424`).
- No table uses a natural key as its primary key, and no table uses an
  auto-increment integer key.
- `reports.job_id` is nullable and references a job by its text id, but there is
  no declared foreign key on it (see section 6).

### 2.2 Timestamp convention — Verified (with one exception)

- Services write timestamps with `datetime.now(UTC).isoformat()`, for example
  `2026-12-07T12:34:56.789012+00:00`. Implementations:
  `dataset_service.py:33-34`, `job_service.py:39-40`, `report_service.py:30-31`,
  `profiling_service.py:39-40`, `quality_rules_service.py:62-63`,
  `anomaly_service.py:70-71`, `lineage_service.py:59-60`.
- Timestamps are stored as `TEXT`; there is no database default and no timestamp
  column type.
- Ordering relies on lexicographic comparison of the text values. That works
  while all values share the ISO-8601 `YYYY-MM-DDTHH:MM:SS...+00:00` shape.
- **Exception:** startup recovery uses SQLite `datetime('now')`
  (`schema.py:155-167`), which produces `YYYY-MM-DD HH:MM:SS` in UTC with a
  space separator, second precision and no offset. After a restart, a row can
  therefore contain a different timestamp shape from the rest.

### 2.3 JSON convention — Verified

- JSON is stored as `TEXT`. There is no JSON/JSONB column type in SQLite.
- `encode_value` serialises only `dict` and `list` values with `json.dumps`;
  every other value is passed through unchanged (`backend/core/db/rows.py:31-35`,
  pinned by `tests/database/test_rows.py:54-81`). Tuples and `datetime` values
  are **not** converted and must not be passed to the JSON helpers.
- `json_load(value, default=None)`:
  - returns `default` when `default is not None` for `None`, empty string or
    invalid JSON;
  - returns `{}` for `None`, empty string or invalid JSON when `default is
    None`;
  - returns an already-decoded `dict`/`list` unchanged;
  - decodes valid JSON text otherwise
    (`backend/core/db/rows.py:38-47`, pinned by
    `tests/database/test_rows.py:130-159`).
- JSON strings written by the application are produced by `json.dumps` with its
  default separators, which include a space after `,` and `:`
  (`'["a", "b"]'`, `'{"a": "int"}'`). The DDL defaults, by contrast, are the
  literal strings `'[]'` and `'{}'` and are not produced by `json.dumps`.
  Tests assert the encoded insert values, not the DDL defaults
  (`tests/database/test_sqlite_adapter.py:215-232`).
- The column name does not reliably describe the top-level JSON type. See
  section 10.

### 2.4 Boolean convention — Verified

- Booleans are stored as `INTEGER` values `0`/`1`. There is no native `BOOLEAN`
  column.
- `quality_rules.enabled` and `quality_rules.builtin` are the only boolean
  columns. Defaults are `1` and `0` respectively (`schema.py:95-96`).
- SQL writes integer literals (`VALUES (..., 1, 1, ...)`) and filters with
  `enabled = 1` (`quality_rules_service.py:210,248,407`).
- Reads are converted to Python booleans in `_rule_from_row`
  (`quality_rules_service.py:232-233`).
- `SQLITE_DIALECT.stores_booleans_as_int` is `True`
  (`backend/core/db/dialect.py:34`), pinned by
  `tests/database/test_dialect.py:43-53`.

### 2.5 Numeric convention — Verified

- SQLite `REAL` is an 8-byte IEEE-754 floating-point value. It is not the same
  width as PostgreSQL `real` (`float4`).
- `source_mtime` stores a POSIX file modification time as a float and is compared
  with a `1e-6` absolute tolerance in `profiling_service.py:474` and
  `quality_rules_service.py:989`. Preserving that precision is a hard
  compatibility requirement.
- Scores and percentages (`quality_score`, `completeness`, `overall_score`,
  `max_violation_percentage`, `anomaly_percentage` inside JSON) are rounded to
  two decimals at write time.
- `jobs.duration_seconds` is rounded to three decimals
  (`job_service.py:290,303`).
- `jobs.progress` is written as `None` or `100` in the current job lifecycle; it
  is declared `REAL` but no intermediate percentage is persisted.
- Integer counters are SQLite `INTEGER` (64-bit signed in SQLite).

### 2.6 Nullability and defaults — Verified

- `NOT NULL DEFAULT ...` declarations in `schema.py` are the source of truth for
  every column below.
- SQLite does **not** implicitly add `NOT NULL` to a non-`INTEGER` `PRIMARY KEY`.
  Therefore `id TEXT PRIMARY KEY` is only application-enforced non-null. The
  application always supplies an id.
- There are no `CHECK` constraints. Allowed values (`status`, `mode`, `format`,
  etc.) are enforced in Python, not by the database.
- There are no database-level timestamp defaults. Recovery is the only writer
  that supplies a database-generated time value.

### 2.7 String domain values — Verified (application-enforced, not constrained)

| Column(s) | Observed domain | Enforced at |
| --- | --- | --- |
| `datasets.status` | `uploaded`, `processing`, `completed`, `failed` | `dataset_service.py:183,285,291`; `job_service.py:213,249,257,315,352`; recovery `schema.py:164-166` |
| `jobs.status` | `queued`, `running`, `completed`, `failed`, `cancelled` | `job_service.py:111,211,292,306,349` |
| `jobs.job_type` | `cleaning` (only value written by the persistent job service) | `job_service.py:108` |
| `jobs.mode` | `local`, `hadoop` | `job_service.py:93-95,109` |
| `jobs.execution_mode` | `local`, `hadoop` | `job_service.py:110,237,253,260,266` |
| `reports.report_type` | free text; default `quality` | `report_service.py:201`, route default `backend/api/v1/routes/reports.py:24` |
| `reports.format` | `csv`, `json`, `pdf` | `report_service.py:20,178` |
| `dataset_profiles.source`, `rule_evaluations.source`, `anomaly_runs.source` | `original`, `cleaned` | `profiling_service.py:395-397`; `quality_rules_service.py:911-914`; for anomalies, HTTP validation `backend/api/v1/routes/anomalies.py:27-29`, while `_resolve_source_path` (`anomaly_service.py:121-131`) maps any non-`cleaned` value to the raw file and does not reject unknown values |
| `quality_rules.dimension` | `completeness`, `uniqueness`, `validity`, `consistency`, `accuracy`, `timeliness` | `quality_rules_service.py:30` |
| `quality_rules.rule_type` | `not_null`, `unique`, `numeric`, `allowed_values`, `regex`, `date`, `row_count_min`, `required_columns`, `duplicate_rows`, `comparison` | `quality_rules_service.py:34-37` |
| `quality_rules.target` | `column`, `table` | `quality_rules_service.py:124,402` |
| `quality_rules.severity` | `critical`, `high`, `medium`, `low` | `quality_rules_service.py:31` |
| `anomaly_runs.method` | `hybrid`, `isolation_forest`, `statistical` (stored value is the method actually used) | `anomaly_service.py:43,450-457,684` |
| `anomaly_runs.sensitivity` | `low`, `medium`, `high` | `anomaly_service.py:44,618-619` |

### 2.8 API boundary versus column names — Verified

Database column names are not all exposed verbatim:

- `dataset_service._deserialize` renames `columns_json` → `columns`,
  `schema_json` → `schema`, `quality_json` → `quality`
  (`dataset_service.py:192-203`).
- `job_service._deserialize` renames `summary_json` → `summary`,
  `config_json` → `config` (`job_service.py:43-51`).
- `report_service` renames `summary_json` → `summary`
  (`report_service.py:211-218,228-231`).
- `quality_rules_service._rule_from_row` renames `params_json` → `params`
  (`quality_rules_service.py:228-235`).
- Serialisers remove server filesystem keys: `path`, `stored_filename` and any
  key ending in `_path` (`backend/api/v1/serializers.py:6-27`).
- `lineage_service` selects explicit column subsets
  (`lineage_service.py:137-165`).

An API response name is therefore not a persistence-contract name.

---

## 3. Table inventory

| Table | Purpose | Primary writer(s) | Primary reader(s) |
| --- | --- | --- | --- |
| `datasets` | One row per uploaded CSV and its latest quality summary | `dataset_service.create_dataset`, `set_cleaned_path`, `set_status` | `dataset_service`, `report_service`, `lineage_service`, `profiling_service`, `quality_rules_service`, `anomaly_service` |
| `jobs` | Processing-job history and control state | `job_service.create_job`, `run_job`, `cancel_job` | `job_service`, `report_service`, `lineage_service` |
| `reports` | Generated report file metadata | `report_service.generate_report` | `report_service`, `lineage_service`, `dataset_service.delete_dataset` |
| `dataset_profiles` | Latest structural/statistical profile per dataset + source | `profiling_service.build_profile` (upsert) | `profiling_service.get_profile`, `lineage_service` |
| `quality_rules` | Built-in and custom quality-rule catalog | `quality_rules_service.ensure_builtin_rules`, `create_rule`, `update_rule` | `quality_rules_service`, `lineage_service` |
| `rule_evaluations` | Quality-rule evaluation history | `quality_rules_service.evaluate_dataset` | `quality_rules_service.get_evaluation`, `list_evaluations`, `lineage_service` |
| `anomaly_runs` | Anomaly-detection run history and cache | `anomaly_service.get_anomalies` | `anomaly_service.get_anomalies` cache, `list_runs`, `lineage_service` |

---

## 4. Table dictionaries

### 4.1 `datasets`

- **DDL:** `backend/core/db/schema.py:9-34`.
- **Purpose:** metadata for one uploaded CSV and its current quality summary.
- **Created by:** `dataset_service.create_dataset` (`dataset_service.py:111-189`).
- **Updated by:** `set_cleaned_path` (`:282-287`), `set_status` (`:290-291`),
  and startup recovery (`schema.py:164-166`).

| Column | SQLite type | Null | Default | Key / FK / unique | Kind | Actual application meaning | PostgreSQL type (ADR-0010) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | TEXT | NO (app-enforced; SQLite PK does not imply NOT NULL) | — | PK | identifier | 32-char `uuid4().hex` dataset id | `text` (ADR-0010) |
| `name` | TEXT | NO | — | — | text | Display name, derived from the upload filename stem (`Path(original).stem or 'dataset'`, `dataset_service.py:165`) | `text` (ADR-0010) |
| `original_filename` | TEXT | NO | — | — | text | Sanitised original upload filename (`dataset_service.py:117,166`) | `text` (ADR-0010) |
| `stored_filename` | TEXT | NO | — | — | text | On-disk filename `{dataset_id}_{safe_name}` (`dataset_service.py:140-141`); stripped from API payloads | `text` (ADR-0010) |
| `raw_path` | TEXT | NO | — | — | text (filesystem path) | Path to the stored raw CSV (`dataset_service.py:142-143`); stripped from API payloads | `text` (ADR-0010) |
| `cleaned_path` | TEXT | YES | — | — | text (filesystem path) | Path to the cleaned CSV, set when a job completes (`dataset_service.py:282-287`); `NULL` until then | `text` (ADR-0010) |
| `file_size` | INTEGER | NO | `0` | — | numeric (bytes) | Size in bytes of the uploaded file (`dataset_service.py:170`) | `bigint` (ADR-0010) |
| `encoding` | TEXT | YES | — | — | text | Detected encoding: `utf-8-sig`, `utf-8` or `latin-1` (`dataset_service.py:62-76,171`) | `text` (ADR-0010) |
| `delimiter` | TEXT | YES | — | — | text (single character) | Detected CSV delimiter: comma, semicolon, tab or vertical bar (`dataset_service.py:37-46,172`) | `text` (ADR-0010) |
| `row_count` | INTEGER | NO | `0` | — | numeric (count) | `quality['total_records']` = physical rows minus duplicate rows (`dataset_service.py:173`; `quality_service.py:199-202,255`). **Not** the raw physical row count. | `bigint` (ADR-0010) |
| `column_count` | INTEGER | NO | `0` | — | numeric (count) | Number of parsed columns (`dataset_service.py:174`) | `integer` (ADR-0010) |
| `columns_json` | TEXT | NO | `'[]'` | — | JSON array | JSON array of actual CSV header strings (`dataset_service.py:175`) | `text` (ADR-0010; JSONB deferred) |
| `schema_json` | TEXT | NO | `'{}'` | — | JSON object | `detect_schema` + `refine_schema` output: `mapping`, `recognized`, `unrecognized`, `numeric_columns`, `date_columns`, `status_column`, `is_railway_schema` (`quality_service.py:51-82,166-174`; `dataset_service.py:159,176`) | `text` (ADR-0010; JSONB deferred) |
| `missing_values` | INTEGER | NO | `0` | — | numeric (count) | Missing-cell count from `analyze_dataframe` | `bigint` (ADR-0010) |
| `duplicate_count` | INTEGER | NO | `0` | — | numeric (count) | Fully duplicated row count | `bigint` (ADR-0010) |
| `invalid_dates` | INTEGER | NO | `0` | — | numeric (count) | Invalid date values in recognised date columns | `bigint` (ADR-0010) |
| `invalid_numeric` | INTEGER | NO | `0` | — | numeric (count) | Invalid numeric values in recognised numeric columns | `bigint` (ADR-0010) |
| `quality_score` | REAL | YES | — | — | numeric (0–100) | Weighted quality score, rounded to two decimals (`quality_service.py:242-252`) | `double precision` (ADR-0010; `real` rejected) |
| `completeness` | REAL | YES | — | — | numeric (0–100) | Completeness percentage, rounded to two decimals (`quality_service.py:239-240`) | `double precision` (ADR-0010) |
| `status` | TEXT | NO | `'uploaded'` | — | enum text | Lifecycle status; see section 2.7 | `text` (ADR-0010) |
| `quality_json` | TEXT | NO | `'{}'` | — | JSON object | Full `analyze_dataframe` payload (`dataset_service.py:160,184`); exposed as `quality` | `text` (ADR-0010; JSONB deferred) |
| `processing_mode` | TEXT | YES | — | — | text (legacy) | Declared in the DDL and listed in the OpenAPI schema, but **no current application writer or reader** uses it. `_deserialize` returns the whole row, so API dataset payloads include `processing_mode: null`; rows created by current code always leave it `NULL`. | `text` (ADR-0010) |
| `created_at` | TEXT | NO | — | — | timestamp text | ISO-8601 UTC creation time (`dataset_service.py:162,185`) | `text` (ADR-0010; `timestamptz` deferred) |
| `updated_at` | TEXT | NO | — | — | timestamp text | ISO-8601 UTC last-update time (`dataset_service.py:186,286,291`); recovery writes `datetime('now')` format | `text` (ADR-0010; `timestamptz` deferred) |

Notes:

- `row_count` is deduplicated by construction. Do not use it as the physical CSV
  row count.
- `quality_json` has a `'{}'` default, but `create_dataset` always writes the
  full quality payload.
- `processing_mode` is a documented-but-unwritten column. Its presence is
  verified; its intended meaning is not recoverable from current code.

---

### 4.2 `jobs`

- **DDL:** `backend/core/db/schema.py:36-56`.
- **Purpose:** durable history and control state for CSV cleaning jobs.
- **Created by:** `job_service.create_job` (`job_service.py:85-129`).
- **Updated by:** `run_job` (`:202-319`), `cancel_job` (`:322-353`),
  `_append_log` (`:132-136`), startup recovery (`schema.py:158-163`).

| Column | SQLite type | Null | Default | Key / FK / unique | Kind | Actual application meaning | PostgreSQL type (ADR-0010) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | TEXT | NO (app-enforced) | — | PK | identifier | 32-char `uuid4().hex` job id | `text` (ADR-0010) |
| `dataset_id` | TEXT | NO | — | FK → `datasets.id` | identifier | Owning dataset | `text` (ADR-0010) |
| `job_type` | TEXT | NO | `'cleaning'` | — | enum text | Job category; current persistent writer always uses `cleaning` (`job_service.py:108`) | `text` (ADR-0010) |
| `mode` | TEXT | NO | `'local'` | — | enum text | Requested mode: `local` or `hadoop` (`job_service.py:93-95,109`) | `text` (ADR-0010) |
| `execution_mode` | TEXT | NO | `'local'` | — | enum text | Mode actually executed; set to `hadoop` or `local`, including Hadoop→local fallback (`job_service.py:110,237,253,260,266`) | `text` (ADR-0010) |
| `status` | TEXT | NO | `'queued'` | — | enum text | Job lifecycle; see section 2.7 | `text` (ADR-0010) |
| `progress` | REAL | YES | — | — | numeric | `NULL` at creation and while running; `100` on completion; `NULL` on failure/cancellation (`job_service.py:112,211,298,310,350`). No intermediate value is persisted. | `double precision` (ADR-0010) |
| `created_at` | TEXT | NO | — | — | timestamp text | ISO-8601 UTC creation time (`job_service.py:113`) | `text` (ADR-0010; `timestamptz` deferred) |
| `started_at` | TEXT | YES | — | — | timestamp text | ISO-8601 UTC start time (`job_service.py:211`) | `text` (ADR-0010; `timestamptz` deferred) |
| `completed_at` | TEXT | YES | — | — | timestamp text | ISO-8601 UTC completion/failure/cancel time (`job_service.py:293,307,349`); recovery writes `datetime('now')` format | `text` (ADR-0010; `timestamptz` deferred) |
| `duration_seconds` | REAL | YES | — | — | numeric (seconds) | Wall-clock duration rounded to three decimals (`job_service.py:290,303,308`) | `double precision` (ADR-0010) |
| `hadoop_app_id` | TEXT | YES | — | — | text | YARN application id when a Hadoop job ran (`job_service.py:251`) | `text` (ADR-0010) |
| `output_path` | TEXT | YES | — | — | text (filesystem path) | Cleaned output path (`job_service.py:252,259,295`); stripped from API payloads | `text` (ADR-0010) |
| `quarantine_path` | TEXT | YES | — | — | text (filesystem path) | Quarantine CSV path when invalid rows were written (`job_service.py:296`) | `text` (ADR-0010) |
| `summary_json` | TEXT | NO | `'{}'` | — | JSON object | Cleanup summary, including counts, operations, quality-after and Hadoop run details (`job_service.py:144-199,297`); exposed as `summary` | `text` (ADR-0010; JSONB deferred) |
| `config_json` | TEXT | NO | `'{}'` | — | JSON object | Request processing configuration (`job_service.py:115,297`); exposed as `config` | `text` (ADR-0010; JSONB deferred) |
| `logs` | TEXT | NO | `''` | — | text | Rolling job log, truncated to the last 20,000 characters (`job_service.py:132-136`) | `text` (ADR-0010) |
| `error` | TEXT | YES | — | — | text | Failure/cancellation message (`job_service.py:309`); recovery writes `Interrupted by application restart` when empty | `text` (ADR-0010) |

Notes:

- `mode` is the requested mode; `execution_mode` is the actual mode. A Hadoop
  request that falls back to local pandas sets `execution_mode='local'` while
  `mode` stays `hadoop`.
- The FK has no `ON DELETE` action (SQLite default `NO ACTION`). Dataset deletion
  deletes `jobs` explicitly before deleting the dataset.

---

### 4.3 `reports`

- **DDL:** `backend/core/db/schema.py:58-67`.
- **Purpose:** metadata for a generated report file (CSV, JSON or PDF).
- **Created by:** `report_service.generate_report` (`report_service.py:175-208`).
- **Read by:** `report_service.get_report`/`list_reports`,
  `lineage_service`, `dataset_service.delete_dataset`.

| Column | SQLite type | Null | Default | Key / FK / unique | Kind | Actual application meaning | PostgreSQL type (ADR-0010) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | TEXT | NO (app-enforced) | — | PK | identifier | 32-char `uuid4().hex` report id | `text` (ADR-0010) |
| `dataset_id` | TEXT | NO | — | **No FK (intentional)** | identifier | Owning dataset; deleted explicitly with the dataset | `text` (ADR-0010); no FK (parity) |
| `job_id` | TEXT | YES | — | **No FK** | identifier | Job used to build the report, when one was found (`report_service.py:39-44,200`); `NULL` if no job was available | `text` (ADR-0010); no FK (parity) |
| `report_type` | TEXT | NO | `'quality'` | — | enum text (free-form) | Report kind requested by the caller; default route value is `quality` (`backend/api/v1/routes/reports.py:24`) | `text` (ADR-0010) |
| `format` | TEXT | NO | `'json'` | — | enum text | File format: `csv`, `json` or `pdf` (`report_service.py:20,177-195,202`) | `text` (ADR-0010) |
| `path` | TEXT | NO | — | — | text (filesystem path) | Generated report file path (`report_service.py:188,203`); stripped from API payloads | `text` (ADR-0010) |
| `summary_json` | TEXT | NO | `'{}'` | — | JSON object | **The entire report payload**, not a summary (`report_service.py:204`; payload built at `:47-86`); exposed as `summary` | `text` (ADR-0010; JSONB deferred) |
| `created_at` | TEXT | NO | — | — | timestamp text | ISO-8601 UTC creation time (`report_service.py:205`) | `text` (ADR-0010; `timestamptz` deferred) |

Notes:

- `reports.summary_json.generated_at` is a second `_now()` call
  (`report_service.py:49`) and can differ slightly from `created_at`.
- The report payload includes nested `dataset`, `quality` and `processing`
  objects (`report_service.py:47-86`). Job-summary fields such as
  `processing.hadoop_run` are not part of the report payload.

---

### 4.4 `dataset_profiles`

- **DDL:** `backend/core/db/schema.py:69-81`.
- **Purpose:** one cached structural/statistical profile per
  `(dataset_id, source)`.
- **Written by:** `profiling_service.build_profile` using an upsert
  (`profiling_service.py:435-459`).
- **Read by:** `profiling_service.get_profile` (`:463-481`), `lineage_service`.

| Column | SQLite type | Null | Default | Key / FK / unique | Kind | Actual application meaning | PostgreSQL type (ADR-0010) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | TEXT | NO (app-enforced) | — | PK | identifier | 32-char `uuid4().hex` on first insert; the upsert does **not** update `id`, so it remains stable after the first profile | `text` (ADR-0010) |
| `dataset_id` | TEXT | NO | — | FK → `datasets.id` | identifier | Owning dataset | `text` (ADR-0010) |
| `source` | TEXT | NO | `'original'` | UNIQUE with `dataset_id` | enum text | Profiled file: `original` or `cleaned` (`profiling_service.py:395-397,451`) | `text` (ADR-0010) |
| `source_path` | TEXT | NO | `''` | — | text (filesystem path) | Path of the profiled file (`profiling_service.py:452`) | `text` (ADR-0010) |
| `source_mtime` | REAL | NO | `0` | — | numeric (POSIX mtime) | File modification time used as a cache key; compared with `abs(stored - current) < 1e-6` (`profiling_service.py:453,467,474`) | `double precision` (ADR-0010; `real` rejected) |
| `rows` | INTEGER | NO | `0` | — | numeric (count) | Number of rows actually analysed; equals the sample size when `sampled` is true, not necessarily the full file (`profiling_service.py:379,426-433,454`) | `bigint` (ADR-0010) |
| `columns` | INTEGER | NO | `0` | — | numeric (count) | Number of analysed columns (`profiling_service.py:380,455`) | `integer` (ADR-0010) |
| `profile_json` | TEXT | NO | `'{}'` | — | JSON object | Full profile payload, including `file`, `column_profiles`, warnings and summary metrics (`profiling_service.py:371-392,456`); exposed by `get_profile` directly | `text` (ADR-0010; JSONB deferred) |
| `generated_at` | TEXT | NO | — | — | timestamp text | ISO-8601 UTC profile generation time (`profiling_service.py:374,457`) | `text` (ADR-0010; `timestamptz` deferred) |

Constraints:

- `UNIQUE(dataset_id, source)` (`schema.py:79`), used by
  `ON CONFLICT(dataset_id, source) DO UPDATE` (`profiling_service.py:440`).
- FK `dataset_id` → `datasets.id` with default `NO ACTION`.

Notes:

- There is no history table: rebuilding a profile overwrites the row for that
  source.
- `id` is supplied on every upsert attempt but is not part of the `DO UPDATE`
  list, so the first id is retained.

---

### 4.5 `quality_rules`

- **DDL:** `backend/core/db/schema.py:83-99`.
- **Purpose:** catalog of built-in and custom quality rules.
- **Seeded by:** `quality_rules_service.ensure_builtin_rules`
  (`quality_rules_service.py:194-221`).
- **Created/updated by:** `create_rule` (`:411-431`), `update_rule`
  (`:434-452`), `delete_rule` (`:455-460`).

| Column | SQLite type | Null | Default | Key / FK / unique | Kind | Actual application meaning | PostgreSQL type (ADR-0010) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | TEXT | NO (app-enforced) | — | PK | identifier | 32-char `uuid4().hex` rule id | `text` (ADR-0010) |
| `rule_key` | TEXT | NO | — | UNIQUE | text (natural key) | Stable rule key: generated built-in key (`quality_rules_service.py:114-191`), or `custom.{rule_id}` (`:424`) | `text` (ADR-0010) |
| `name` | TEXT | NO | — | — | text | Display name | `text` (ADR-0010) |
| `description` | TEXT | NO | `''` | — | text | Human description | `text` (ADR-0010) |
| `dimension` | TEXT | NO | — | — | enum text | Quality dimension; six values in section 2.7 | `text` (ADR-0010) |
| `rule_type` | TEXT | NO | — | — | enum text | Rule implementation type; ten values in section 2.7 | `text` (ADR-0010) |
| `target` | TEXT | NO | `'column'` | — | enum text | `column` or `table` (`quality_rules_service.py:124,402`) | `text` (ADR-0010) |
| `column_name` | TEXT | YES | — | — | text | Target column for column rules; `NULL` for table/comparison rules | `text` (ADR-0010) |
| `params_json` | TEXT | NO | `'{}'` | — | JSON object | Rule parameters (`quality_rules_service.py:216,426`); exposed as `params` | `text` (ADR-0010; JSONB deferred) |
| `severity` | TEXT | NO | `'medium'` | — | enum text | `critical`, `high`, `medium`, `low` | `text` (ADR-0010) |
| `max_violation_percentage` | REAL | NO | `0` | — | numeric (0–100) | Maximum allowed violation percentage, rounded to two decimals (`quality_rules_service.py:406`) | `double precision` (ADR-0010) |
| `enabled` | INTEGER | NO | `1` | — | boolean-as-int | `0`/`1`; filters `list_rules(enabled_only=True)` | `smallint` (ADR-0010; `boolean` deferred) |
| `builtin` | INTEGER | NO | `0` | — | boolean-as-int | `0`/`1`; built-in rules cannot be deleted (`quality_rules_service.py:457-458`) | `smallint` (ADR-0010; `boolean` deferred) |
| `created_at` | TEXT | NO | — | — | timestamp text | ISO-8601 UTC creation time (`quality_rules_service.py:197,217`) | `text` (ADR-0010; `timestamptz` deferred) |
| `updated_at` | TEXT | NO | — | — | timestamp text | ISO-8601 UTC last-update time (`quality_rules_service.py:217,449`) | `text` (ADR-0010; `timestamptz` deferred) |

Constraints:

- `UNIQUE(rule_key)` (`schema.py:85`).
- No FK. Rules are global, not dataset-scoped.

Notes:

- `enabled_only=True` is implemented as `enabled = 1`
  (`quality_rules_service.py:248`). This is the clearest boolean-portability
  hazard in the schema.
- `builtin` is written as literal `1` for seeded rules and literal `0` for
  custom rules.

---

### 4.6 `rule_evaluations`

- **DDL:** `backend/core/db/schema.py:101-117`.
- **Purpose:** append-only history of quality-rule evaluations, with the latest
  row used as a cache.
- **Written by:** `quality_rules_service.evaluate_dataset`
  (`quality_rules_service.py:931-969`).
- **Read by:** `get_evaluation` cache lookup (`:972-999`),
  `list_evaluations` (`:1002-...`), `lineage_service`.

| Column | SQLite type | Null | Default | Key / FK / unique | Kind | Actual application meaning | PostgreSQL type (ADR-0010) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | TEXT | NO (app-enforced) | — | PK | identifier | 32-char `uuid4().hex` evaluation id | `text` (ADR-0010) |
| `dataset_id` | TEXT | NO | — | FK → `datasets.id` | identifier | Evaluated dataset | `text` (ADR-0010) |
| `source` | TEXT | NO | `'original'` | — | enum text | `original` or `cleaned` (`quality_rules_service.py:912-914`) | `text` (ADR-0010) |
| `source_mtime` | REAL | NO | `0` | — | numeric (POSIX mtime) | File mtime at evaluation; cache key with `1e-6` tolerance (`quality_rules_service.py:962,976,989`) | `double precision` (ADR-0010; `real` rejected) |
| `rules_signature` | TEXT | NO | `''` | — | text | Signature of the enabled rule set (`_enabled_signature(rules)`) used as a cache key (`quality_rules_service.py:963,978,990`) | `text` (ADR-0010) |
| `rows` | INTEGER | NO | `0` | — | numeric (count) | Full file row count evaluated (`quality_rules_service.py:945,963`) | `bigint` (ADR-0010) |
| `rules_total` | INTEGER | NO | `0` | — | numeric (count) | Number of rules evaluated | `integer` (ADR-0010) |
| `rules_passed` | INTEGER | NO | `0` | — | numeric (count) | Rules that passed | `integer` (ADR-0010) |
| `rules_failed` | INTEGER | NO | `0` | — | numeric (count) | Rules that failed | `integer` (ADR-0010) |
| `rules_skipped` | INTEGER | NO | `0` | — | numeric (count) | Rules skipped (for example, missing column/not applicable) | `integer` (ADR-0010) |
| `overall_score` | REAL | YES | — | — | numeric (0–100) | Severity-weighted overall score, two decimals; `NULL` when no non-skipped rule contributed (`quality_rules_service.py:864,903`) | `double precision` (ADR-0010) |
| `summary_json` | TEXT | NO | `'{}'` | — | JSON object | Evaluation summary: counts, `overall_score`, per-dimension buckets, severity counts, top failures, `evaluated_at` (`quality_rules_service.py:894-908,965`) | `text` (ADR-0010; JSONB deferred) |
| `results_json` | TEXT | NO | `'[]'` | — | JSON array | Per-rule result objects (`quality_rules_service.py:944,965`) | `text` (ADR-0010; JSONB deferred) |
| `created_at` | TEXT | NO | — | — | timestamp text | `summary['evaluated_at']`, ISO-8601 UTC (`quality_rules_service.py:907,966`) | `text` (ADR-0010; `timestamptz` deferred) |

Constraints:

- FK `dataset_id` → `datasets.id`; no `ON DELETE` action.
- No uniqueness constraint. Each evaluation appends a row; the cache reads the
  latest `created_at` for `(dataset_id, source)` (`quality_rules_service.py:981-988`).

---

### 4.7 `anomaly_runs`

- **DDL:** `backend/core/db/schema.py:119-134`.
- **Purpose:** append-only anomaly-detection history and exact-signature cache.
- **Written by:** `anomaly_service.get_anomalies` (`anomaly_service.py:668-695`).
- **Read by:** exact-signature cache lookup (`:626-640`), `list_runs`
  (`:700-724`), `lineage_service`.

| Column | SQLite type | Null | Default | Key / FK / unique | Kind | Actual application meaning | PostgreSQL type (ADR-0010) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | TEXT | NO (app-enforced) | — | PK | identifier | 32-char `uuid4().hex` run id | `text` (ADR-0010) |
| `dataset_id` | TEXT | NO | — | FK → `datasets.id` | identifier | Analysed dataset | `text` (ADR-0010) |
| `source` | TEXT | NO | `'original'` | — | enum text | `original` or `cleaned`; the HTTP layer rejects other values (`backend/api/v1/routes/anomalies.py:27-29`), while `_resolve_source_path` (`anomaly_service.py:121-131`) maps any non-`cleaned` value to the raw file and does not validate | `text` (ADR-0010) |
| `source_mtime` | REAL | NO | `0` | — | numeric (POSIX mtime) | File mtime included in the cache signature (`anomaly_service.py:623-624,682`) | `double precision` (ADR-0010; `real` rejected) |
| `signature` | TEXT | NO | `''` | — | text | Signature of `source`, requested `method`, `sensitivity` and mtime (`anomaly_service.py:624,683`) | `text` (ADR-0010) |
| `method` | TEXT | NO | `'statistical'` | — | enum text | **Method actually used**, not necessarily requested. `hybrid` falls back to `statistical` when the model is unavailable (`anomaly_service.py:456-457`); `isolation_forest` raises `AnomalyError` instead of falling back (`:451-455`). Stored via `payload['method_used']` (`:684`) | `text` (ADR-0010) |
| `sensitivity` | TEXT | NO | `'medium'` | — | enum text | Requested sensitivity: `low`, `medium`, `high` (`anomaly_service.py:618-619,685`) | `text` (ADR-0010) |
| `rows` | INTEGER | NO | `0` | — | numeric (count) | Full file row count (`payload['rows']` = `file_rows`) (`anomaly_service.py:562,649,686`) | `bigint` (ADR-0010) |
| `columns` | INTEGER | NO | `0` | — | numeric (count) | Column count (`payload['columns']` = `df.shape[1]`) (`anomaly_service.py:564,687`) | `integer` (ADR-0010) |
| `anomaly_count` | INTEGER | NO | `0` | — | numeric (count) | Number of flagged rows (`anomaly_service.py:567,688`) | `bigint` (ADR-0010) |
| `summary_json` | TEXT | NO | `'{}'` | — | JSON object | Payload minus `anomalies`, plus `anomaly_percentage` (`anomaly_service.py:668-669,689`) | `text` (ADR-0010; JSONB deferred) |
| `results_json` | TEXT | NO | `'{}'` | — | JSON object | **Full detection payload**, including the `anomalies` array and summary fields (`anomaly_service.py:690`). Note the object default, unlike `rule_evaluations.results_json`. | `text` (ADR-0010; JSONB deferred) |
| `created_at` | TEXT | NO | — | — | timestamp text | `payload['evaluated_at']`, ISO-8601 UTC (`anomaly_service.py:575,691`) | `text` (ADR-0010; `timestamptz` deferred) |

Constraints:

- FK `dataset_id` → `datasets.id`; no `ON DELETE` action.
- No uniqueness constraint. Each run appends a row; the cache reads a row with
  an exact signature (`anomaly_service.py:626-634`).

Notes:

- Persistence failures are swallowed by `except Exception: pass`
  (`anomaly_service.py:694-695`). Results are still returned; only history is
  lost.

---

## 5. Explicit indexes — Verified

Six indexes are declared (`schema.py:136-141`) and asserted by
`tests/database/test_sqlite_adapter.py:26-33,107-108`.

| # | Index name | Table | Column(s) | Purpose |
| --- | --- | --- | --- | --- |
| 1 | `idx_jobs_dataset` | `jobs` | `dataset_id` | Job listing/filtering by dataset |
| 2 | `idx_datasets_created` | `datasets` | `created_at` | Dataset list ordering and date filters |
| 3 | `idx_profiles_dataset` | `dataset_profiles` | `dataset_id` | Profile lookup/lineage |
| 4 | `idx_rules_dimension` | `quality_rules` | `dimension` | Rule filtering by dimension |
| 5 | `idx_rule_evaluations_dataset` | `rule_evaluations` | `dataset_id`, `source`, `created_at` | Latest-evaluation cache and history |
| 6 | `idx_anomaly_runs_dataset` | `anomaly_runs` | `dataset_id`, `source`, `created_at` | Run history and cache support |

Additional implicit indexes:

- SQLite creates internal `sqlite_autoindex_*` entries for primary keys and
  `UNIQUE` constraints. The test helper filters names beginning with `sqlite_`,
  so those are deliberately absent from the expected-index set
  (`tests/database/test_sqlite_adapter.py:76-81,107-108`).
- `reports.dataset_id` has **no** index despite being used by
  `list_reports(dataset_id=...)` and dataset deletion
  (`report_service.py:223-224`; `dataset_service.py:255,262`). This is verified
  by the DDL; it is a potential performance gap, not a schema error. Phase 2.2-I
  preserved index parity (ADR-0010) and did **not** add this index; any addition
  needs its own performance decision.

---

## 6. Foreign keys and deletion — Verified

Declared foreign keys (`schema.py:55,80,116,133`; asserted by
`tests/database/test_sqlite_adapter.py:117-124`):

| Child table.column | Parent | On delete / on update |
| --- | --- | --- |
| `jobs.dataset_id` | `datasets.id` | none declared (SQLite default `NO ACTION`) |
| `dataset_profiles.dataset_id` | `datasets.id` | none declared |
| `rule_evaluations.dataset_id` | `datasets.id` | none declared |
| `anomaly_runs.dataset_id` | `datasets.id` | none declared |

Enforcement:

- `PRAGMA foreign_keys=ON` is executed on every new SQLite connection
  (`sqlite_adapter.py:43-44`), so the declared keys are enforced.
- `dataset_service.delete_dataset` performs a manual cascade in this order:
  `reports` → `jobs` → `dataset_profiles` → `rule_evaluations` →
  `anomaly_runs` → `datasets` (`dataset_service.py:262-267`).
- Report files, raw/cleaned files and the quarantine file are removed from disk
  separately (`dataset_service.py:240-261`).

---

## 7. Why `reports` has no foreign key — Verified

- The DDL declares no FK on `reports.dataset_id` or `reports.job_id`
  (`schema.py:58-67`).
- The test suite explicitly asserts that `PRAGMA foreign_key_list(reports)` is
  empty (`tests/database/test_sqlite_adapter.py:123-124`).
- Reports are deleted explicitly before the parent dataset
  (`dataset_service.py:262`), which is why the missing FK does not cause orphan
  children in the normal delete path.
- Phase 2.2-I reproduces the omission: `reports` has no declared foreign key in
  PostgreSQL, and adapter startup rejects a schema that adds one (ADR-0010,
  `backend/core/db/postgres_adapter.py`). Reports are still deleted explicitly
  before their dataset.

---

## 8. Legacy `execution_mode` upgrade — Verified

Defined at `schema.py:144-153`; executed by `SQLiteAdapter.initialise`
(`sqlite_adapter.py:53-76`); tested at
`tests/database/test_sqlite_adapter.py:282-330`.

Sequence:

1. `CREATE TABLE IF NOT EXISTS ...` from `SCHEMA` (creates the table with
   `execution_mode` on a fresh database).
2. `PRAGMA table_info(jobs)`.
3. If `execution_mode` is absent:
   - `ALTER TABLE jobs ADD COLUMN execution_mode TEXT NOT NULL DEFAULT 'local'`
   - `UPDATE jobs SET execution_mode = mode WHERE execution_mode = 'local' AND mode = 'hadoop'`
4. Recovery statements run.
5. Commit.

Properties:

- Idempotent: re-running `initialise` does not re-add or corrupt the column.
- Only Hadoop rows are backfilled; local rows use the column default.
- Finished jobs are not resurrected; only recovery touches `queued`/`running`
  jobs.

This is an ad-hoc upgrade, not a migration framework. There is no schema-version
table.

---

## 9. Startup recovery — Verified

Defined at `schema.py:155-167`; executed on every `initialise()` call
(`sqlite_adapter.py:66-73`); tested at
`tests/database/test_sqlite_adapter.py:336-404`.

Statements:

```sql
UPDATE jobs SET status='failed',
  error=COALESCE(error, 'Interrupted by application restart'),
  completed_at=COALESCE(completed_at, datetime('now'))
WHERE status IN ('running','queued');

UPDATE datasets SET status='failed', updated_at=datetime('now')
WHERE status='processing';
```

Behaviour:

- Any `queued` or `running` job is marked `failed`, preserving an existing
  `error` and `completed_at`.
- Any `processing` dataset is marked `failed`.
- `datetime('now')` produces `YYYY-MM-DD HH:MM:SS` UTC, not the ISO-8601 form
  used by services. A restarted row can therefore carry a mixed timestamp
  format.
- Terminal jobs (`completed`, `failed`, `cancelled`) are untouched.
- Recovery is global, not instance-scoped. `init_db()` is called by
  `backend/app/factory.py:47`, `scripts/setup_environment.py:22`,
  `scripts/validate_environment.py:73`, `scripts/run_hadoop_job.py:24`, and
  tests. Starting a second application process would fail another process's
  live work. The single-instance restriction in ADR-0008 remains in force.

---

## 10. JSON payload shapes — Verified

| Table.column | DDL default | Top-level shape | Payload description | Writer |
| --- | --- | --- | --- | --- |
| `datasets.columns_json` | `'[]'` | array | CSV header strings | `dataset_service.py:175` |
| `datasets.schema_json` | `'{}'` | object | `mapping`, `recognized`, `unrecognized`, `numeric_columns`, `date_columns`, `status_column`, `is_railway_schema` | `dataset_service.py:159,176` |
| `datasets.quality_json` | `'{}'` | object | `analyze_dataframe` output: totals, missing/duplicate/invalid counts, `quality_score`, `completeness`, `schema` | `dataset_service.py:160,184` |
| `jobs.summary_json` | `'{}'` | object | Cleaning counts, operations, quality-after, Hadoop run details | `job_service.py:144-199,297` |
| `jobs.config_json` | `'{}'` | object | Processing configuration passed by the caller | `job_service.py:115` |
| `reports.summary_json` | `'{}'` | object | Full report document with `report_type`, `generated_at`, `dataset`, `quality`, `processing` | `report_service.py:47-86,204` |
| `dataset_profiles.profile_json` | `'{}'` | object | Full profile: `dataset_id`, `source`, `generated_at`, sample flags, totals, type counts, warnings, `file`, `column_profiles` | `profiling_service.py:371-392,456` |
| `quality_rules.params_json` | `'{}'` | object | Rule parameters | `quality_rules_service.py:216,426` |
| `rule_evaluations.summary_json` | `'{}'` | object | Counts, `overall_score`, `dimensions`, `severity_counts`, `top_failures`, `evaluated_at` | `quality_rules_service.py:894-908,965` |
| `rule_evaluations.results_json` | `'[]'` | array | Per-rule result objects | `quality_rules_service.py:944,965` |
| `anomaly_runs.summary_json` | `'{}'` | object | Detection payload minus `anomalies`, plus `anomaly_percentage` | `anomaly_service.py:668-669,689` |
| `anomaly_runs.results_json` | `'{}'` | object | Full detection payload, including the `anomalies` array | `anomaly_service.py:690` |

Serialisation details:

- `insert_json_row`/`update_json_row` call `encode_value` on each value, which
  JSON-encodes only `dict` and `list` (`backend/core/db/base.py:43-53,55-71`;
  `backend/core/db/rows.py:31-35`).
- `anomaly_service` and `report_service` call `json.dumps` directly where they
  need `default=str` or indentation (`anomaly_service.py:689-690`; report file
  content at `report_service.py:191`).
- `json_load` is used on read for all `*_json` columns.

---

## 11. Timestamp inventory — Verified

| Column | Format written by current code | Nullable | Notes |
| --- | --- | --- | --- |
| `datasets.created_at` | ISO-8601 UTC with `+00:00` | NO | `dataset_service.py:162` |
| `datasets.updated_at` | ISO-8601 UTC with `+00:00`; `datetime('now')` on recovery | NO | Mixed after restart |
| `jobs.created_at` | ISO-8601 UTC | NO | `job_service.py:113` |
| `jobs.started_at` | ISO-8601 UTC | YES | `job_service.py:211` |
| `jobs.completed_at` | ISO-8601 UTC; `datetime('now')` on recovery | YES | Mixed after restart |
| `reports.created_at` | ISO-8601 UTC | NO | `report_service.py:205` |
| `dataset_profiles.generated_at` | ISO-8601 UTC | NO | `profiling_service.py:457` |
| `quality_rules.created_at` | ISO-8601 UTC | NO | `quality_rules_service.py:217` |
| `quality_rules.updated_at` | ISO-8601 UTC | NO | `quality_rules_service.py:217,449` |
| `rule_evaluations.created_at` | ISO-8601 UTC | NO | `quality_rules_service.py:966` |
| `anomaly_runs.created_at` | ISO-8601 UTC | NO | `anomaly_service.py:691` |

Ordering assumptions:

- `ORDER BY created_at DESC/ASC` appears in dataset, job, report, evaluation,
  anomaly and lineage queries. It is lexicographic and assumes one consistent
  timestamp shape.
- The recovery format sorts before ISO strings that begin with the same date
  because a space (`0x20`) sorts before `T` (`0x54`). Mixing formats can
  therefore change order. This is a verified consequence of the two writers, not
  a current test assertion.

---

## 12. Identifier inventory — Verified

| Table | `id` generation | Natural/business key |
| --- | --- | --- |
| `datasets` | `uuid.uuid4().hex` (`dataset_service.py:139`) | None |
| `jobs` | `uuid.uuid4().hex` (`job_service.py:104`) | None |
| `reports` | `uuid.uuid4().hex` (`report_service.py:187`) | None |
| `dataset_profiles` | `uuid.uuid4().hex` per build (`profiling_service.py:449`); first id retained by upsert | `UNIQUE(dataset_id, source)` |
| `quality_rules` | `uuid.uuid4().hex` (`quality_rules_service.py:213,413`) | `UNIQUE(rule_key)` |
| `rule_evaluations` | `uuid.uuid4().hex` (`quality_rules_service.py:962`) | None (history) |
| `anomaly_runs` | `uuid.uuid4().hex` (`anomaly_service.py:679`) | None (history) |

Cross-table identifiers:

- `jobs.dataset_id` → `datasets.id`.
- `dataset_profiles.dataset_id` → `datasets.id`.
- `rule_evaluations.dataset_id` → `datasets.id`.
- `anomaly_runs.dataset_id` → `datasets.id`.
- `reports.dataset_id` and `reports.job_id` are loose references with no FK.

---

## 13. Documentation coverage and cross-check

| Table | Columns in DDL | Columns documented | DDL line | Column-shape test |
| --- | --- | --- | --- | --- |
| `datasets` | 24 | 24 | `schema.py:9-34` | `test_sqlite_adapter.py:35-42,111-112` |
| `jobs` | 18 | 18 | `schema.py:36-56` | `test_sqlite_adapter.py:44-49,113-114` |
| `reports` | 8 | 8 | `schema.py:58-67` | Not column-pinned by a test |
| `dataset_profiles` | 9 | 9 | `schema.py:69-81` | Not column-pinned; uniqueness/upsert pinned |
| `quality_rules` | 15 | 15 | `schema.py:83-99` | Not column-pinned |
| `rule_evaluations` | 14 | 14 | `schema.py:101-117` | Not column-pinned |
| `anomaly_runs` | 13 | 13 | `schema.py:119-134` | Not column-pinned |
| **Total** | **101** | **101** | — | — |

Verification notes:

- The width and names above are counted directly from `SCHEMA`.
- `tests/database/test_sqlite_adapter.py` pins the seven table names, the six
  explicit indexes, the `datasets`/`jobs` column sets, the four declared FKs,
  `reports` having no FK, the profile unique/upsert behaviour, the legacy
  upgrade, and recovery.
- It does **not** pin the full column set of `reports`, `dataset_profiles`,
  `quality_rules`, `rule_evaluations` or `anomaly_runs`. This dictionary
  compensates by inspecting the DDL and every writer directly; it is not a
  substitute for adding those assertions later.

---

## 14. Known source inconsistencies and hazards — Verified

These are observations, not approvals to change anything.

1. **Architecture diagram overstates `reports` constraints.**
   `docs/architecture/backend_architecture.md:140-147,195-204` draws
   `datasets ||--o{ reports` and `jobs ||--o{ reports` and labels
   `reports.dataset_id`/`reports.job_id` as `FK`. The actual DDL declares no
   report foreign keys (`schema.py:58-67`), and the test asserts none
   (`tests/database/test_sqlite_adapter.py:123-124`).
2. **`datasets.processing_mode` is declared and exposed but unused.**
   It appears in `schema.py:31`, `tests/database/test_sqlite_adapter.py:40` and
   `docs/api/openapi.yaml:1724`, but no service writes or reads it. Because
   `_deserialize` returns the full row, it surfaces as `processing_mode: null`
   in dataset API payloads. Current rows always leave it `NULL`.
3. **`reports.summary_json` stores the whole report.** The name suggests a
   summary; `report_service.py:204` stores the complete `build_report_data`
   payload.
4. **`results_json` has two different shapes.** `rule_evaluations.results_json`
   is a JSON **array** with default `'[]'`; `anomaly_runs.results_json` is a JSON
   **object** with default `'{}'` holding the full payload. Both names are
   identical.
5. **Timestamp formats are mixed after recovery.** Services write ISO-8601 with
   `+00:00`; recovery writes `datetime('now')` (`YYYY-MM-DD HH:MM:SS`). This
   affects `datasets.updated_at` and `jobs.completed_at`.
6. **`datasets.row_count` is a deduplicated count.** It is
   `len(df) - duplicate_count` (`quality_service.py:199-202,255`), not the
   physical file row count. `dataset_profiles.rows` and `anomaly_runs.rows`
   describe analysed/full rows under different sampling rules.
7. **`jobs.progress` is not a real progress percentage.** Current code persists
   only `NULL` or `100`.
8. **No foreign key on `reports`.** Documented as intentional and tested, but the
   migration runbook expects this question to be decided explicitly before
   PostgreSQL.
9. **No index on `reports.dataset_id`.** Report listing and dataset deletion
   filter by it (`report_service.py:223-224`; `dataset_service.py:255,262`).
10. **No CHECK constraints.** Invalid `status`, `mode`, `format`, `severity`,
    `enabled` or `builtin` values are rejected only by Python validation, and
    recovery performs raw `UPDATE`s.
11. **`anomaly_runs` persistence errors are swallowed**
    (`anomaly_service.py:694-695`). History loss is silent by design; the live
    result is still returned.
12. **`dataset_profiles` keeps the first `id` on update.** A new uuid is passed
    to every upsert, but `id` is not in the `DO UPDATE` list
    (`profiling_service.py:440-446`).
13. **`quality_rules.enabled`/`builtin` are integers but API-facing values are
    booleans.** `_rule_from_row` converts with `bool(...)`
    (`quality_rules_service.py:232-233`).
14. **`datasets.quality_json` default is `'{}'`, but `_deserialize` passes a
    `None` default to `json_load`.** Because `json_load` substitutes `{}` when
    the default is `None`, `quality` is `{}` rather than `None` for an empty or
    invalid value (`dataset_service.py:198`; `rows.py:40-47`).

---

## 15. PostgreSQL mapping decisions

Resolved by [ADR-0010](../adr/0010-postgresql-type-mapping.md) and recorded in
[data_contracts.md](data_contracts.md) section 17.14. The implemented mapping is
representation-preserving:

- identifiers stay `TEXT`;
- booleans stay `SMALLINT` `0`/`1`;
- timestamps stay `TEXT` ISO-8601 (recovery uses the same `YYYY-MM-DD
  HH24:MI:SS` shape);
- JSON stays `TEXT`;
- numerics are `DOUBLE PRECISION` (`REAL` remains rejected for mtime);
- `reports` keeps no foreign key;
- the same six indexes exist;
- the adapter translates `?` → `%s` and `LIKE` → `ILIKE` outside literals;
- migrations are versioned SQL with startup verification.

`JSONB`, `timestamptz` and `BOOLEAN` conversion is **not** part of Phase 2.2-I:
it changes API representations and requires a later, separately approved phase.
