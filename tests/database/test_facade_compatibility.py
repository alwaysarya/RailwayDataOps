"""Compatibility tests for the ``backend.core.database`` façade.

Phase 2.1 must not change the public persistence API. These tests pin the names,
signatures, defaults, schema identity and the monkeypatch contract that existing
tests and services rely on.
"""
import inspect
import os
import subprocess
import sys
from pathlib import Path

import pytest

from backend.core import database
from backend.core.db import get_adapter
from backend.core.db.schema import SCHEMA as MOVED_SCHEMA

ROOT = Path(__file__).resolve().parents[2]
DATABASE_SOURCE = (ROOT / 'backend' / 'core' / 'database.py').read_text(encoding='utf-8')

PUBLIC_NAMES = [
    'get_connection',
    'init_db',
    'query_all',
    'query_one',
    'execute',
    'insert_json_row',
    'update_json_row',
    'json_load',
    'SCHEMA',
]

_REQUIRED = inspect.Parameter.empty

EXPECTED_PARAMETERS = {
    'get_connection': [('db_path', None)],
    'init_db': [('db_path', None)],
    'query_all': [('sql', _REQUIRED), ('params', ()), ('db_path', None)],
    'query_one': [('sql', _REQUIRED), ('params', ()), ('db_path', None)],
    'execute': [('sql', _REQUIRED), ('params', ()), ('db_path', None)],
    'insert_json_row': [('table', _REQUIRED), ('data', _REQUIRED), ('db_path', None)],
    'update_json_row': [
        ('table', _REQUIRED), ('row_id', _REQUIRED), ('data', _REQUIRED),
        ('id_col', 'id'), ('db_path', None),
    ],
    'json_load': [('value', _REQUIRED), ('default', None)],
}


def test_public_names_remain_available():
    for name in PUBLIC_NAMES:
        assert hasattr(database, name), f'database.{name} disappeared'
    for name in PUBLIC_NAMES[:-1]:
        assert callable(getattr(database, name))
    assert isinstance(database.SCHEMA, str)


@pytest.mark.parametrize('name', sorted(EXPECTED_PARAMETERS))
def test_public_signatures_and_defaults_are_unchanged(name):
    signature = inspect.signature(getattr(database, name))
    actual = [(parameter.name, parameter.default) for parameter in signature.parameters.values()]
    assert actual == EXPECTED_PARAMETERS[name]


def test_schema_is_the_moved_schema():
    assert database.SCHEMA is MOVED_SCHEMA
    assert database.SCHEMA == MOVED_SCHEMA
    for table in ('datasets', 'jobs', 'reports', 'dataset_profiles',
                  'quality_rules', 'rule_evaluations', 'anomaly_runs'):
        assert f'CREATE TABLE IF NOT EXISTS {table}' in database.SCHEMA


def test_facade_does_not_import_sqlite3():
    assert 'sqlite3' not in DATABASE_SOURCE


def test_sqlite3_is_confined_to_the_sqlite_adapter():
    offenders = []
    for path in (ROOT / 'backend').rglob('*.py'):
        if '__pycache__' in path.parts or path.name == 'sqlite_adapter.py':
            continue
        if 'sqlite3' in path.read_text(encoding='utf-8'):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == [], (
        'sqlite3 may only be imported by the SQLite adapter:\n' + '\n'.join(offenders)
    )


def test_query_one_can_still_be_monkeypatched(monkeypatch):
    from backend.services import health_service

    monkeypatch.setattr(database, 'query_one', lambda *args, **kwargs: {'ok': 0})
    assert health_service._check_database() == ('database did not answer the probe query', False)

    monkeypatch.setattr(database, 'query_one', lambda *args, **kwargs: {'ok': 1})
    assert health_service._check_database() == ('ok', True)


def test_get_adapter_returns_a_stateless_sqlite_singleton():
    assert get_adapter() is get_adapter()
    assert get_adapter().dialect.name == 'sqlite'


def test_explicit_db_path_is_forwarded_to_every_helper(tmp_path):
    explicit = tmp_path / 'explicit.db'
    database.init_db(explicit)
    database.insert_json_row('datasets', {
        'id': 'ds-explicit',
        'name': 'Explicit',
        'original_filename': 'explicit.csv',
        'stored_filename': 'stored.csv',
        'raw_path': 'raw/explicit.csv',
        'created_at': '2024-01-01T00:00:00+00:00',
        'updated_at': '2024-01-01T00:00:00+00:00',
    }, explicit)

    assert database.query_one(
        'SELECT id FROM datasets WHERE id = ?', ('ds-explicit',), explicit,
    ) == {'id': 'ds-explicit'}
    assert database.query_all('SELECT id FROM datasets', (), explicit) == [{'id': 'ds-explicit'}]

    assert database.execute(
        'UPDATE datasets SET name = ? WHERE id = ?', ('Renamed', 'ds-explicit'), explicit,
    ) == 1
    database.update_json_row(
        'datasets', 'ds-explicit', {'columns_json': ['a']}, db_path=explicit,
    )
    row = database.query_one('SELECT name, columns_json FROM datasets WHERE id = ?',
                             ('ds-explicit',), explicit)
    assert row == {'name': 'Renamed', 'columns_json': '["a"]'}

    conn = database.get_connection(explicit)
    try:
        assert conn.execute('SELECT COUNT(*) FROM datasets').fetchone()[0] == 1
    finally:
        conn.close()

    # The default test database was never touched by the explicit-path calls.
    assert database.query_one(
        'SELECT id FROM datasets WHERE id = ?', ('ds-explicit',),
    ) is None


def test_adapter_and_facade_import_without_cycles():
    code = (
        'import backend.core.database as database\n'
        'import backend.core.db as db\n'
        'from backend.core.db.schema import SCHEMA as moved\n'
        'assert database.SCHEMA is moved\n'
        'assert db.get_adapter().dialect.name == "sqlite"\n'
    )
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    result = subprocess.run(
        [sys.executable, '-c', code],
        cwd=str(ROOT), env=env, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
