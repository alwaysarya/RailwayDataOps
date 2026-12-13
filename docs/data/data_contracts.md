# RailGuard Persistence and Schema Contract — SQLite Baseline

> **Status:** Phase 2.2-P, milestone P1 (schema contract). Planning/documentation
> only.
> **Baseline:** SQLite at `backend/core/db/schema.py`, adapter seam at
> `backend/core/db/`, façade at `backend/core/database.py`.
> **Verified:** 2026-12-07 against `main` at
> `0ffee0e81cf2bfd68e5df066af1edfc9fd0a1db9`, by read-only source inspection.
> **PostgreSQL:** the mappings in section 17 are **RESOLVED** by
> [ADR-0010](../adr/0010-postgresql-type-mapping.md). Phase 2.2-I implements a
> representation-preserving PostgreSQL schema (`TEXT` ids/timestamps/JSON,
> `SMALLINT` booleans, `DOUBLE PRECISION` numerics, no `reports` foreign key).
> JSONB, `timestamptz` and `BOOLEAN` conversion are explicitly **not** part of
> Phase 2.2-I.
> **Companion:** [data_dictionary.md](data_dictionary.md) documents every
> column and payload shape.

Legend:

- **Verified** — established by source or an existing test.
- **Current contract** — behaviour the SQLite implementation provides today and
  that regression work must preserve.
- **PROPOSED** / **OPEN** — historical Phase 2.2-P option text; superseded where
  section 17.14 records a decision.
- **RESOLVED** — decided and implemented in Phase 2.2-I; see ADR-0010.

---

## 1. Scope and authority

This contract fixes the **current SQLite persistence contract** for the seven
metadata tables and records the decisions that Phase 2.2-I must not guess.

Authoritative sources, in order:

1. `backend/core/db/schema.py` — DDL, legacy upgrade, recovery statements.
2. `backend/core/db/sqlite_adapter.py` — connection, execute and initialise
   behaviour.
3. `backend/core/database.py` and `backend/core/db/base.py` — public façade and
   adapter contract.
4. `backend/core/db/rows.py` and `backend/core/db/dialect.py` — value and
   dialect conventions.
5. Service SQL — actual reads and writes.
6. `tests/database/` and `tests/architecture/test_layering.py` — pinned
   behaviour.

Where this document and the code disagree, the code wins and this document must
be corrected. No behaviour is asserted here without a source reference.

---

## 2. Non-goals and explicit non-claims

When Phase 2.2-P was written, this contract did **not** implement or approve
PostgreSQL support. Phase 2.2-I has since implemented the adapter and schema
described in section 17.14 under [ADR-0010](../adr/0010-postgresql-type-mapping.md).
This document still:

- does **not** approve JSONB, `timestamptz` or `BOOLEAN` conversion;
- does **not** assert that production cutover or data import is ready;
- does **not** move, rewrite or import existing SQLite data.

It also does not invent columns, constraints, indexes or defaults. Columns that
exist but are unused are identified as such.

---

## 3. Persistence API contract — Verified

### 3.1 Public façade

`backend/core/database.py` exports (`__all__`, `database.py:19-29`):

| Name | Signature (defaults preserved) | Contract |
| --- | --- | --- |
| `get_connection` | `(db_path: Optional[Path] = None) -> Any` | Returns an open SQLite connection with `sqlite3.Row`; caller closes it (`database.py:32-34`). Used only by `tests/database/test_facade_compatibility.py:133`. |
| `init_db` | `(db_path: Optional[Path] = None) -> None` | Creates schema, applies the legacy upgrade and runs startup recovery (`database.py:37-39`). |
| `query_all` | `(sql, params=(), db_path=None) -> List[Dict]` | Returns plain dictionaries in column order. |
| `query_one` | `(sql, params=(), db_path=None) -> Optional[Dict]` | First row or `None`. |
| `execute` | `(sql, params=(), db_path=None) -> int` | Executes one write, commits it and returns an integer (see 3.2). |
| `insert_json_row` | `(table, data, db_path=None) -> None` | Inserts a dict, JSON-encoding `dict`/`list` values. |
| `update_json_row` | `(table, row_id, data, id_col='id', db_path=None) -> None` | Updates by id, JSON-encoding `dict`/`list`; empty `data` is a no-op. |
| `json_load` | `(value, default=None)` | Tolerant JSON decoder (see 3.4). |
| `SCHEMA` | string | Re-exported verbatim from `schema.py`. |

These names and signatures are pinned by
`tests/database/test_facade_compatibility.py`. Services, routes and scripts
depend on them. They are the compatibility seam.

### 3.2 `execute` return semantics — Current contract

`SQLiteAdapter.execute` (`sqlite_adapter.py:92-102`):

1. acquires the process-local write lock;
2. opens a fresh connection;
3. executes the statement and commits;
4. returns `cur.rowcount` when it is positive, otherwise `cur.lastrowid or 0`;
5. closes the connection.

Pinned cases (`tests/database/test_sqlite_adapter.py:196-212`):

| Statement | Return |
| --- | --- |
| `INSERT` one row | `1` |
| `UPDATE` that matches one row | `1` |
| `UPDATE` that matches two rows | `2` |
| `UPDATE` that matches no row | `0` |
| `DELETE` that matches one row | `1` |
| `DELETE` that matches no row | `0` |

Important verified facts:

- No service consumes the return value. Every service call to
  `database.execute` ignores it (for example
  `dataset_service.py:262-267`, `profiling_service.py:435`,
  `quality_rules_service.py:204,415,437,459,953`,
  `anomaly_service.py:671`).
- The only consumers of the return value are tests.
- PostgreSQL has no `lastrowid`. The return contract must be decided before a
  PostgreSQL adapter can claim parity (OPEN, section 17.13).

### 3.3 `db_path` semantics — Current contract

- Every public helper accepts `db_path` and forwards it to the adapter
  (`database.py:32-69`; `base.py:21-41`).
- `None` means `BaseConfig.DATABASE_PATH` (`sqlite_adapter.py:39`).
- An explicit path is used for the whole call, including schema creation
  (`tests/database/test_facade_compatibility.py:105-142`).
- The value is a filesystem path. It has no meaning for a server database.
  Its PostgreSQL semantics are OPEN (section 17.13).

### 3.4 `insert_json_row` / `update_json_row` / `json_load`

- `insert_row` validates table and column names with `identifier`
  (allow-list regex) before interpolation (`base.py:43-53`;
  `rows.py:14-23`). Values are always bound with the dialect placeholder.
- `update_row` does the same and returns immediately for an empty payload
  (`base.py:55-71`).
- `encode_value` JSON-serialises only `dict` and `list`; `None`, scalars,
  tuples and `datetime` pass through unchanged (`rows.py:31-35`;
  `tests/database/test_rows.py:60-81`).
- `json_load` returns a supplied non-`None` default for missing/invalid input;
  otherwise it returns `{}` (`rows.py:38-47`;
  `tests/database/test_rows.py:130-159`).

### 3.5 Result normalisation

- `normalise_row` returns a plain `dict` and requires `row.keys()`
  (`rows.py:26-28`). `sqlite3.Row` provides this; a default tuple cursor does
  not.
- Query results are plain Python scalars (`tests/database/test_rows.py:101-111`).
- SQLite boolean columns come back as integers, not Python booleans
  (`tests/database/test_rows.py:114-119`).

### 3.6 Dialect descriptor — Current contract

`SQLITE_DIALECT` (`dialect.py:29-37`, pinned by
`tests/database/test_dialect.py`):

| Field | Value |
| --- | --- |
| `name` | `sqlite` |
| `placeholder` | `?` |
| `like_operator` | `LIKE` |
| `like_case_insensitive` | `True` |
| `stores_booleans_as_int` | `True` |
| `now_expression` | `datetime('now')` |
| `supports_executescript` | `True` |

Phase 2.2-I added `POSTGRES_DIALECT` (`dialect.py`):

| Field | Value |
| --- | --- |
| `name` | `postgresql` |
| `placeholder` | `%s` |
| `like_operator` | `ILIKE` |
| `like_case_insensitive` | `True` |
| `stores_booleans_as_int` | `True` |
| `now_expression` | `now()` |
| `supports_executescript` | `False` |

---

## 4. Identity and key contract — Verified

- All primary keys are application-generated `TEXT` values.
- The format is `uuid.uuid4().hex`: 32 lowercase hex characters, no dashes.
  See the identifier inventory in
  [data_dictionary.md](data_dictionary.md#12-identifier-inventory--verified).
- IDs are immutable after insert. The only upsert (`dataset_profiles`) does not
  update `id`.
- No table uses `AUTOINCREMENT`, a sequence or an integer surrogate key.
- `quality_rules.rule_key` is the only additional single-column natural key and
  is `UNIQUE`.
- `dataset_profiles` adds a composite `UNIQUE(dataset_id, source)`.
- `reports.dataset_id` and `reports.job_id` are loose references without
  foreign keys.

Regression requirement:

- ID values must survive any future migration byte-for-byte. Converting
  32-character hex ids to dashed `uuid` values is a breaking change and is
  **not approved**.

---

## 5. Nullability and default contract — Verified

- DDL `NOT NULL` and `DEFAULT` clauses are authoritative
  (`backend/core/db/schema.py`).
- SQLite does not add an implicit `NOT NULL` to `TEXT PRIMARY KEY`; application
  code always supplies an id. A future schema may add `NOT NULL` on ids, but that
  is a schema change and must be recorded.
- There are no `CHECK` constraints, no `ENUM` types and no database-level
  timestamp defaults.
- Nullable columns are exactly those listed as `YES` in
  [data_dictionary.md](data_dictionary.md).
- A missing JSON value is represented by `NULL` or `''` in storage and decoded
  to `{}` by `json_load` when no non-`None` default is supplied.

Regression requirement:

- A backend must preserve `NULL` for nullable columns and the current defaults
  for omitted `NOT NULL` columns. It must not convert `NULL` to `''`, `0` or
  `{}` at the storage layer.

---

## 6. Referential integrity and deletion contract — Verified

Declared foreign keys:

- `jobs.dataset_id` → `datasets.id`
- `dataset_profiles.dataset_id` → `datasets.id`
- `rule_evaluations.dataset_id` → `datasets.id`
- `anomaly_runs.dataset_id` → `datasets.id`

No foreign keys:

- `reports.dataset_id` — **intentional**, asserted by
  `tests/database/test_sqlite_adapter.py:123-124`.
- `reports.job_id` — no FK.
- `quality_rules` — global catalog, no FK.

Delete behaviour:

- No `ON DELETE` clause is declared. The SQLite default is `NO ACTION`.
- Dataset deletion is explicit and ordered:
  `reports` → `jobs` → `dataset_profiles` → `rule_evaluations` →
  `anomaly_runs` → `datasets`
  (`dataset_service.py:262-267`).
- Files are deleted separately (`dataset_service.py:240-261`).
- There is no database cascade and no transaction wrapping the six deletes.
  A failure midway can leave a partially deleted dataset. This is current
  behaviour, not a guarantee.

Regression requirement:

- Deleting a dataset must remove the same child rows and files, in an order that
  does not violate the declared foreign keys.
- `reports` orphan behaviour must be preserved until the OPEN FK-parity decision
  is made.

---

## 7. Uniqueness and history invariants — Verified

| Invariant | Mechanism | Status |
| --- | --- | --- |
| One dataset per id | `datasets.id` PK | Database-enforced |
| One job per id | `jobs.id` PK | Database-enforced |
| One profile per `(dataset_id, source)` | Unique constraint + upsert | Database-enforced |
| One rule per `rule_key` | Unique constraint | Database-enforced |
| At most one active job per dataset | Application check in `create_job` (`job_service.py:97-102`) | **Application-enforced only**; not a database constraint |
| Evaluation history | No uniqueness; append-only; cache selects latest `created_at` | Application-enforced |
| Anomaly history | No uniqueness; append-only; exact-signature cache | Application-enforced |
| Built-in rules cannot be deleted | `_rule_from_row` + `delete_rule` check (`quality_rules_service.py:455-460`) | Application-enforced |
| Rule domains, statuses, formats | Python validation | Application-enforced |

A second application instance can violate the “one active job” invariant because
there is no database-level lock. This is one reason the single-instance
restriction remains in force.

---

## 8. Value-domain contract — Verified

The allowed values for `status`, `mode`, `execution_mode`, `source`, `format`,
`dimension`, `rule_type`, `target`, `severity`, `method` and `sensitivity` are
listed in
[data_dictionary.md](data_dictionary.md#27-string-domain-values--verified-application-enforced-not-constrained).

Rules:

- Values are stored as lowercase strings except free-form `report_type`.
- No database `CHECK` constraint or PostgreSQL enum exists.
- Application validation rejects unknown rule dimensions, rule types and anomaly
  methods/sensitivities before writing.
- Recovery writes `status='failed'` directly and bypasses service validation.
- A future backend must not impose stricter constraints without a documented
  decision, because legacy or manually edited rows may contain values outside
  the current domain.

---

## 9. JSON contract — Verified

- JSON lives in `TEXT` columns. PostgreSQL `JSONB` is **not** approved.
- The top-level type varies by column and must be preserved:
  - arrays: `datasets.columns_json`, `rule_evaluations.results_json`;
  - objects: all other `*_json` columns.
- `anomaly_runs.results_json` is an object despite the plural name; it holds the
  complete payload including an `anomalies` array.
- `reports.summary_json` holds the complete report document.
- Defaults are literal `'{}'` or `'[]'` strings.
- Values are written by `json.dumps` with default separators; tests assert the
  exact spacing (`tests/database/test_sqlite_adapter.py:231-232`).
- Invalid JSON is tolerated on read (`json_load` returns a default). It is not
  rejected on write by the storage layer; the writer must supply valid JSON.
- JSON must round-trip without changing key order where an exact string is
  asserted. PostgreSQL `jsonb` does not preserve key order or whitespace; this is
  one reason `jsonb` is still OPEN.

Regression requirement:

- For every JSON column, the same logical value must be returned after a
  round-trip. If the chosen PostgreSQL type changes whitespace or key order, the
  contract must say so explicitly and the exact-string tests must be scoped to
  SQLite.

---

## 10. Timestamp and ordering contract — Verified

- Current writers use ISO-8601 UTC text:
  `YYYY-MM-DDTHH:MM:SS[.ffffff]+00:00`.
- Startup recovery uses SQLite `datetime('now')`:
  `YYYY-MM-DD HH:MM:SS` (UTC, space separator, second precision, no offset).
- No database default exists for service timestamps.
- Ordering is lexicographic on the text value.
- Mixed formats can reorder rows, because a space sorts before `T`.
- API responses currently expose timestamps as the stored strings. Changing to
  `datetime` objects would change JSON shapes.

Regression requirement:

- API timestamp strings must remain strings in the same format for existing
  rows.
- If a future backend uses `timestamptz`, it must normalise values back to the
  current string form at the API boundary and define ordering explicitly.
- The recovery timestamp format must be decided. It is currently inconsistent
  with service timestamps.

---

## 11. Boolean and numeric contract — Verified

Booleans:

- `quality_rules.enabled` and `quality_rules.builtin` are `INTEGER` `0`/`1`.
- Reads are converted to Python booleans by the service.
- SQL filters and writes use integers (`enabled = 1`, literal `1`).

Numerics:

- SQLite `REAL` is 8-byte IEEE-754.
- `source_mtime` is compared with an absolute tolerance of `1e-6`
  (`profiling_service.py:474`; `quality_rules_service.py:989`).
- Scores and percentages are rounded to two decimals at write time.
- `duration_seconds` is rounded to three decimals.
- `jobs.progress` currently holds only `NULL` or `100`.

Regression requirement:

- Any PostgreSQL mapping must preserve `source_mtime` precision well enough for
  the `1e-6` comparison. PostgreSQL `real` (`float4`) does not. `double
  precision` is PROPOSED; `numeric` is an alternative.
- Boolean reads must still yield the same API behaviour (`True`/`False` after
  service conversion).

---

## 12. Lifecycle and concurrency contract — Verified

- `create_app` calls `init_db()` on every start
  (`backend/app/factory.py:47`).
- `init_db` calls `SQLiteAdapter.initialise`, which:
  1. ensures directories;
  2. opens a connection;
  3. runs `executescript(SCHEMA)`;
  4. applies the legacy `execution_mode` upgrade if needed;
  5. runs global startup recovery;
  6. commits.
- Each operation opens a fresh connection; connections are never shared between
  threads (`sqlite_adapter.py:37-102`).
- Every connection sets `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`.
- Writes are serialised by a process-local `threading.RLock`
  (`sqlite_adapter.py:29,95`). Reads are not locked.
- Jobs run as in-process daemon threads (`job_service.py:120-125`); job control
  state is also process-local (`_ACTIVE`, `_CANCEL`, `_LOCK`).
- Startup recovery is global and not instance-aware
  (`schema.py:155-167`).

Contract consequences:

- The current design is safe only for one application process.
- A second process starting would mark the first process's live jobs as failed.
- A PostgreSQL pool must cover eight Waitress threads plus background jobs, but
  pool sizing is OPEN.

---

## 13. Schema evolution contract — Verified

- SQLite schema creation uses `CREATE TABLE IF NOT EXISTS` and
  `CREATE INDEX IF NOT EXISTS` at startup (`schema.py:8-142`).
- There is one ad-hoc upgrade: `ALTER TABLE jobs ADD COLUMN execution_mode`
  plus a backfill, guarded by `PRAGMA table_info(jobs)` (`schema.py:144-153`).
- There is no schema-version table, no migration history and no down migration.
- `init_db()` is idempotent for the current schema/upgrade.
- PostgreSQL startup DDL is **not approved**. ADR-0008 requires versioned
  migrations and a startup verification that fails closed
  (`docs/adr/0008-postgresql-metadata-store.md:59-62`).

Regression requirement:

- Any migration tooling work must not change SQLite's startup behaviour or the
  legacy upgrade result.
- The SQLite adapter must keep creating the schema locally; a PostgreSQL adapter
  must not silently create tables at startup.

---

## 14. API boundary contract — Verified

- Services transform storage rows before returning them:
  - `columns_json` → `columns`
  - `schema_json` → `schema`
  - `quality_json` → `quality`
  - `summary_json` → `summary`
  - `config_json` → `config`
  - `params_json` → `params`
- Serialisers strip `path`, `stored_filename` and any key ending in `_path`
  (`backend/api/v1/serializers.py:6-27`).
- `public_dataset` adds `has_original`/`has_cleaned`;
  `public_job` adds `has_output`; `public_report` only strips paths.
- Response shapes are part of the contract even though they are not database
  columns.

Regression requirement:

- API payloads must be identical in shape and value after any backend change,
  except where an explicitly approved decision changes them.

---

## 15. Cross-table state invariants — Verified

These are application invariants, not database constraints. They must be
preserved or explicitly redefined.

1. **Dataset status follows job state.**
   - `uploaded` at creation.
   - `processing` when a job starts.
   - `completed` when a cleaned path is written.
   - `failed` when a job fails and no cleaned path exists.
   - `uploaded` again when a queued job is cancelled before execution.
   - Recovery forces `processing` → `failed`.
2. **Job status follows execution.**
   - `queued` → `running` → `completed`/`failed`/`cancelled`.
   - `completed_at` is set on every terminal state.
   - `progress` is `NULL` or `100` only.
3. **`jobs.mode` is requested; `jobs.execution_mode` is actual.**
   A Hadoop→local fallback changes `execution_mode`, not `mode`.
4. **`reports.summary_json.processing.job_id` matches `reports.job_id`.**
   Both come from the selected job (`report_service.py:70,200`).
5. **Profile cache validity** requires the stored `source_mtime` to be within
   `1e-6` of the current file mtime.
6. **Evaluation cache validity** requires the same mtime tolerance and an equal
   `rules_signature`.
7. **Anomaly cache validity** requires an exact `signature` match for
   `(source, method, sensitivity, mtime)`.
8. **One active job per dataset** is enforced only in
   `job_service.create_job`.
9. **Deleting a dataset** removes reports, jobs, profiles, evaluations and
   anomalies explicitly; no database cascade is used.

---

## 16. Verified SQLite-specific SQL inventory

This inventory is the compatibility surface a PostgreSQL adapter must address.
It is evidence, not a design.

| Pattern | Locations | Current behaviour |
| --- | --- | --- |
| `?` placeholders | All service statements and adapter-generated `INSERT`/`UPDATE` | SQLite positional binding |
| `ON CONFLICT(...) DO UPDATE SET ... excluded.*` | `profiling_service.py:435-448`; pinned at `tests/database/test_sqlite_adapter.py:252-276` | Upsert on `(dataset_id, source)` |
| `LIKE ?` | `dataset_service.py:221` | SQLite ASCII case-insensitive by default |
| `enabled = 1` | `quality_rules_service.py:248` | Integer boolean filter |
| Literal `1, 1` / `0` boolean writes | `quality_rules_service.py:210,421` | Integer booleans |
| `datetime('now')` | `schema.py:161,165` (rendered via dialect) | UTC `YYYY-MM-DD HH:MM:SS` |
| `PRAGMA table_info(jobs)` | `schema.py:145`; `sqlite_adapter.py:60-62` | Legacy upgrade guard |
| `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON` | `sqlite_adapter.py:43-44` | Per-connection settings |
| `executescript(SCHEMA)` | `sqlite_adapter.py:59` | Multi-statement DDL execution |
| `cur.lastrowid` | `sqlite_adapter.py:100` | Fallback return value |
| `ORDER BY created_at DESC LIMIT ?` | `job_service.py:71`; `anomaly_service.py:704` | Portable |
| `status IN ('queued','running')` | `job_service.py:78` | Portable |
| `WHERE 1=1` dynamic filters | `dataset_service.py:218`; `job_service.py:63` | Portable |
| `SELECT 1 AS ok` | `health_service.py:44` | Portable |
| Six separate `DELETE FROM` statements | `dataset_service.py:262-267` | Not atomic |
| `PRAGMA foreign_key_list(...)` | `tests/database/test_sqlite_adapter.py:117-124` | Test-only introspection |

No SQL exists in routes, `system_service`, `analytics_service` or
`cleaning_service`. All database access goes through `backend.core.database`:
import inspection of `backend/services` shows `from backend.core import
database` as the only persistence import, and
`tests/architecture/test_layering.py:75-77` asserts that routes do not import
persistence modules.

---

## 17. PostgreSQL mapping decisions — RESOLVED

The options below were the Phase 2.2-P decision space. They are resolved by
[ADR-0010](../adr/0010-postgresql-type-mapping.md); the chosen semantics are
summarised in section 17.14.

The imperative conversion steps in
`docs/operations/postgresql_migration.md` (for example "Convert `0`/`1` to
booleans, JSON text to JSONB, ISO text to `timestamptz`") are **not** part of
Phase 2.2-I. They would change API representations and require a later,
separately approved phase.

### 17.1 Identifiers

| Option | Trade-offs |
| --- | --- |
| `TEXT` | Exact parity; no conversion; keeps 32-hex ids; simple migration. |
| `UUID` | Strong typing and compact storage; requires converting 32-hex to dashed UUID and back for API parity; changes index/ordering behaviour; migration must be lossless. |

**Status:** OPEN. **Minimum requirement:** IDs must round-trip exactly and
remain compatible with existing URL/API values.

### 17.2 Booleans (`enabled`, `builtin`)

| Option | Trade-offs |
| --- | --- |
| `BOOLEAN` | Correct type; but every `enabled = 1`, literal `1`/`0` and `bool()` read must change; `boolean = integer` is invalid in PostgreSQL. |
| `SMALLINT` | Keeps current SQL unchanged; weaker typing; still requires a domain check if `0`/`1` must be enforced. |

**Status:** OPEN. **Minimum requirement:** API values remain `True`/`False`;
`enabled_only` returns the same rules.

### 17.3 Timestamps

| Option | Trade-offs |
| --- | --- |
| `TEXT` | Exact storage parity; keeps lexicographic ordering and API strings; loses database date functions, timezone validation and range checks. |
| `TIMESTAMPTZ` | Correct type and timezone handling; returns `datetime` objects; requires API normalisation to the current string form; mixed recovery format must be resolved; ordering semantics change. |

**Status:** OPEN. **Minimum requirement:** API timestamp strings and ordering
must be defined explicitly, including the recovery format.

### 17.4 JSON

| Option | Trade-offs |
| --- | --- |
| `TEXT` | Exact string parity and key order; no validation; no JSON operators/indexes. |
| `JSONB` | Validation, operators and indexing; reorders keys and normalises whitespace; requires driver adaptation or `::jsonb`; exact-string tests must be SQLite-scoped. |

**Status:** OPEN. **Minimum requirement:** every column round-trips the same
logical value; top-level array/object shape is preserved; invalid JSON policy is
defined.

### 17.5 Numerics

| Option | Trade-offs |
| --- | --- |
| `DOUBLE PRECISION` | Matches SQLite `REAL` width; preserves `source_mtime` `1e-6` checks and score precision. |
| `NUMERIC` | Exact decimal; good for scores/percentages; slower; not a natural fit for mtime. |
| `REAL` (`float4`) | **Not acceptable** for `source_mtime`; 4-byte precision can make cache comparisons permanently miss. |

**Status:** OPEN, but `REAL`/`float4` is explicitly rejected for mtime columns.
**Minimum requirement:** cache hits still occur for unchanged files.

### 17.6 `reports` foreign-key parity

| Option | Trade-offs |
| --- | --- |
| No FK (parity) | Matches SQLite; preserves current orphan tolerance; leaves referential risk. |
| FK to `datasets` and `jobs` | Stronger integrity; requires orphan cleanup/quarantine; changes delete behaviour and failure modes. |

**Status:** OPEN. **Minimum requirement:** orphan handling is explicit and
tested; no silent divergence.

### 17.7 Index parity and `reports.dataset_id`

| Option | Trade-offs |
| --- | --- |
| Copy the six indexes only | Exact parity; leaves report-by-dataset scans. |
| Add `reports.dataset_id` (and possibly `reports.job_id`) | Better list/delete performance; schema divergence that must be documented. |

**Status:** OPEN. **Minimum requirement:** list/lineage/report queries use the
expected indexes; any divergence is recorded.

### 17.8 Placeholder, `LIKE` and upsert translation

| Decision | Trade-offs |
| --- | --- |
| Adapter translates `?` → `%s` | No service edits; rewriting must be string-literal/comment-safe and must never interpolate values. |
| Services use dialect placeholders | Explicit; large mechanical change and higher regression surface. |
| `LIKE` → `ILIKE` | Preserves case-insensitive search; PostgreSQL-specific SQL. |
| `lower(column) LIKE lower(?)` | Portable; may affect index use. |

**Status:** OPEN. **Minimum requirement:** dataset search remains
case-insensitive (`Rajdhani` matches `rajdhani`), and no values are interpolated
into SQL strings.

### 17.9 Migration tooling and startup verification

| Option | Trade-offs |
| --- | --- |
| Alembic | Standard, versioned, autogenerate; adds dependency and configuration. |
| Small versioned SQL runner | Minimal, explicit; must implement ordering, locking and verification. |

**Status:** OPEN. ADR-0008 requires versioned migrations and startup
verification, not startup DDL. **Minimum requirement:** an empty database
migrates cleanly; a missing/behind schema fails closed.

### 17.10 Pool sizing, timeouts and transaction boundaries

Current context: one Waitress process with eight threads
(`serve.py:29`) plus background job threads. Per-statement commits today.

**Status:** OPEN. **Minimum requirement:** bounded pool, connect/statement/idle
timeouts, no idle-in-transaction leak, and a defined unit of work for the
multi-statement dataset delete.

### 17.11 Configuration and secret handling

Current state: only `DATABASE_PATH` exists (`backend/core/config.py:114`);
`.env.example` and `docker-compose.yml` are SQLite-only; `config_validation.py`
has no database checks.

**Status:** OPEN. **Minimum requirement:** no DSN in logs, errors, health
payloads or frontend assets; production TLS and least-privilege roles; fail
closed when a configured database is unusable.

### 17.12 Test backend selection

Phase 2.2-P state: `tests/conftest.py:12-16` sets `DATABASE_PATH` plus four
storage-directory variables (`UPLOAD_FOLDER`, `PROCESSED_FOLDER`,
`QUARANTINE_FOLDER`, `OUTPUT_FOLDER`). Phase 2.2-I adds `TEST_POSTGRES_URL` for
the PostgreSQL integration suite; each run uses a random schema that is dropped
afterwards, so SQLite suite tests stay SQLite-only and no shared database is
mutated. `tests/database/test_facade_compatibility.py:100-102,145-152` still
asserts the SQLite dialect.

**Status:** RESOLVED by ADR-0010. **Minimum requirement met:** shared
API/integration/e2e tests can run on both backends, SQLite adapter tests stay
SQLite-only, and tests cannot point at a shared database.

### 17.13 `get_connection`, `db_path` and `execute` in PostgreSQL

**Status:** RESOLVED (ADR-0010).
- `get_connection()` returns a pooled handle; `close()` returns the connection to
  the pool. It is not a new unit-of-work API.
- `db_path` is SQLite-only. PostgreSQL calls that pass it raise
  `DatabaseConfigurationError` instead of silently ignoring or falling back.
- `execute()` returns a single integer from `RETURNING` when one is present;
  otherwise it returns the affected-row count, and `0` for statements such as DDL
  that report no affected rows. PostgreSQL has no `lastrowid`.
- The public façade remains importable and SQLite behaviour stays pinned.

### 17.14 Resolution implemented in Phase 2.2-I

| Decision | Implemented choice |
| --- | --- |
| Identifiers | `TEXT` (32-hex values unchanged) |
| Booleans | `SMALLINT` `0`/`1` (`enabled`, `builtin`) |
| Timestamps | `TEXT` ISO-8601; recovery uses `to_char(now() AT TIME ZONE 'utc', ...)` with the same `YYYY-MM-DD HH24:MI:SS` shape as `datetime('now')` |
| JSON | `TEXT` (key order, whitespace and shape preserved) |
| Numerics | `DOUBLE PRECISION`; `REAL`/`float4` rejected for mtime |
| Foreign keys | The four SQLite FKs are declared; `reports` has none and startup rejects one |
| Indexes | The same six indexes; no additions |
| Placeholders / search | Adapter translates `?` → `%s` and `LIKE` → `ILIKE` outside literals/comments; values stay bound |
| Upsert | Native `ON CONFLICT ... excluded.*`; service SQL unchanged |
| Migrations | Versioned SQL runner, `schema_migrations`, advisory lock; startup verifies and fails closed when missing/behind/ahead |
| Pool / secrets | Bounded `psycopg_pool` pool; DSN/password never logged; separate migration role; transaction-pooler mode disables prepared statements |

`JSONB`, `timestamptz` and `BOOLEAN` conversion is deferred: it changes API
representations and requires its own approved phase.

---

## 18. Behaviour parity acceptance criteria (future)

These are requirements for a future PostgreSQL adapter. They are **not**
satisfied by this document and must not be claimed as implemented.

### 18.1 SQLite baseline (must remain true)

- [ ] Full pytest suite green on SQLite.
- [ ] No change to the seven tables, six explicit indexes, four FKs or the
      legacy upgrade.
- [ ] `tests/database/test_sqlite_adapter.py`, `test_facade_compatibility.py`,
      `test_rows.py` and `test_dialect.py` pass unchanged.
- [ ] No service or route imports `sqlite3` directly.
- [ ] `get_connection`, `db_path` and `execute` keep their documented SQLite
      behaviour.

### 18.2 API and data parity

- [ ] Same JSON payloads for datasets, jobs, reports, profiles, rules,
      evaluations, anomalies and lineage.
- [ ] Timestamps remain strings in the current external form and ordering is
      defined.
- [ ] Dataset search remains case-insensitive.
- [ ] `enabled_only` returns the same rule set.
- [ ] Every JSON column round-trips the same logical value.
- [ ] Profiles, evaluations and anomaly runs still hit their caches for an
      unchanged file/signature.
- [ ] IDs are preserved exactly.
- [ ] Dataset deletion removes the same rows and files.

### 18.3 Failure and security parity

- [ ] Malformed or unreachable database configuration fails closed; no silent
      SQLite fallback.
- [ ] Missing/behind migration fails startup.
- [ ] No DSN or credential appears in logs, error bodies, health payloads or
      frontend assets.
- [ ] TLS and least-privilege roles are enforced in production-like profiles.
- [ ] Statement and idle-in-transaction timeouts are enforced.

### 18.4 Concurrency

- [ ] Eight concurrent request-like writers plus background jobs do not
      deadlock.
- [ ] Pool acquisition does not time out under normal load.
- [ ] The single-instance restriction is documented and respected until job
      leases and shared file storage exist.

---

## 19. Verification checklist for this document

- [x] Schema read from `backend/core/db/schema.py`, not from memory.
- [x] Adapter, façade, rows, dialect and schema modules read.
- [x] Every service SQL statement inspected.
- [x] Database tests read and cross-referenced.
- [x] Six explicit indexes enumerated and matched to the DDL and test.
- [x] Four declared foreign keys enumerated.
- [x] `reports` FK absence confirmed in DDL and test.
- [x] Legacy `execution_mode` upgrade and recovery statements enumerated.
- [x] JSON, timestamp, identifier and boolean conventions documented from
      writers and tests.
- [x] Unused `datasets.processing_mode` identified.
- [x] All PostgreSQL mappings marked PROPOSED/OPEN, with trade-offs.
- [x] No claim of PostgreSQL compatibility or implementation readiness.
- [x] No source, test, configuration, dependency or schema file modified.

---

## 20. Open questions carried forward

Resolved by Phase 2.2-I (see ADR-0010): identifier, boolean, timestamp, JSON,
numeric, `reports` FK/index parity, placeholder/`LIKE`/upsert translation,
migration tooling, pool sizing, configuration/secrets, test-backend selection and
`get_connection`/`db_path`/`execute` semantics.

Remaining work belongs to later phases:

1. Phase 2.3 — the transactional importer and read-only verification are
   implemented (M1/M2); the disposable-database integration run and cutover
   rehearsal remain.
2. Phase 2.4 — dataset ownership and the ownership gate.
3. Any future, separately approved normalisation to `UUID`, `BOOLEAN`,
   `TIMESTAMPTZ` or `JSONB`.
4. Additional report indexes, if measurement shows they are needed.

The type mapping and runtime adapter are no longer blocking Phase 2.2-I. The
integration suite has been verified locally against a disposable PostgreSQL
16.15 server and is wired into the PostgreSQL CI job (`postgres:16`, exact patch
version not pinned), so the remaining requirement is a green CI run (or an
operator database run) in the target environment.
