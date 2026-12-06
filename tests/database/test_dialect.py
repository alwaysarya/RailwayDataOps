"""Dialect contract tests for the Phase 2.1 SQLite adapter.

These tests describe the SQLite behaviour that already existed before the
adapter seam. They are the specification a future dialect must satisfy.
"""
from dataclasses import FrozenInstanceError

import pytest

from backend.core.db.dialect import SQLITE_DIALECT
from backend.core.db.schema import (
    RECOVER_INTERRUPTED_JOBS_SQL,
    RECOVER_PROCESSING_DATASETS_SQL,
)
from backend.core.db.sqlite_adapter import SQLiteAdapter


def test_sqlite_dialect_uses_qmark_placeholders():
    assert SQLITE_DIALECT.name == 'sqlite'
    assert SQLITE_DIALECT.placeholder == '?'
    assert ', '.join([SQLITE_DIALECT.placeholder] * 3) == '?, ?, ?'


def test_sqlite_dialect_keeps_like_semantics(tmp_path):
    adapter = SQLiteAdapter()
    db_path = tmp_path / 'like.db'
    adapter.initialise(db_path)
    adapter.execute('CREATE TABLE like_probe (value TEXT)', (), db_path)
    adapter.execute('INSERT INTO like_probe (value) VALUES (?)', ('Alpha',), db_path)
    adapter.execute('INSERT INTO like_probe (value) VALUES (?)', ('Beta',), db_path)

    assert SQLITE_DIALECT.like_operator == 'LIKE'
    assert SQLITE_DIALECT.like_case_insensitive is True

    rows = adapter.query_all(
        f'SELECT value FROM like_probe WHERE value {SQLITE_DIALECT.like_operator} ?',
        ('%alpha%',),
        db_path,
    )
    assert [row['value'] for row in rows] == ['Alpha']


def test_sqlite_dialect_stores_booleans_as_integers(tmp_path):
    adapter = SQLiteAdapter()
    db_path = tmp_path / 'bool.db'
    adapter.initialise(db_path)
    adapter.execute('CREATE TABLE bool_probe (flag INTEGER NOT NULL)', (), db_path)
    adapter.execute('INSERT INTO bool_probe (flag) VALUES (?)', (True,), db_path)

    row = adapter.query_one('SELECT flag FROM bool_probe', (), db_path)
    assert SQLITE_DIALECT.stores_booleans_as_int is True
    assert row['flag'] == 1
    assert not isinstance(row['flag'], bool)


def test_sqlite_dialect_keeps_current_time_expression():
    assert SQLITE_DIALECT.now_expression == "datetime('now')"
    for template in (RECOVER_INTERRUPTED_JOBS_SQL, RECOVER_PROCESSING_DATASETS_SQL):
        rendered = template.format(now=SQLITE_DIALECT.now_expression)
        assert "datetime('now')" in rendered
        assert '{now}' not in rendered


def test_sqlite_dialect_supports_executescript():
    assert SQLITE_DIALECT.supports_executescript is True


def test_dialect_descriptor_is_immutable():
    with pytest.raises(FrozenInstanceError):
        SQLITE_DIALECT.name = 'postgresql'
