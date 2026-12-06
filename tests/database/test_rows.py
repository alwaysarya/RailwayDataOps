"""Row, identifier and JSON helper tests for the Phase 2.1 adapter seam.

These pin behaviour inherited verbatim from the pre-seam
``backend.core.database`` module: identifier allow-listing, JSON encoding of
dict/list values only, plain-dict row normalisation and ``json_load`` defaults.
"""
import json
from datetime import datetime

import pytest

from backend.core.db.rows import encode_value, identifier, json_load, normalise_row
from backend.core.db.sqlite_adapter import SQLiteAdapter


@pytest.fixture()
def adapter():
    return SQLiteAdapter()


@pytest.fixture()
def probe_db(tmp_path, adapter):
    """A database with a small probe table used by row-level assertions."""
    db_path = tmp_path / 'rows.db'
    adapter.initialise(db_path)
    adapter.execute(
        'CREATE TABLE probe (id TEXT PRIMARY KEY, value TEXT, number REAL)',
        (),
        db_path,
    )
    return db_path


# --------------------------------------------------------------------------
# Identifier validation
# --------------------------------------------------------------------------
@pytest.mark.parametrize('name', ['datasets', '_private', 'Column1', 'a'])
def test_identifier_accepts_internal_names(name):
    assert identifier(name) == name


@pytest.mark.parametrize(
    'name',
    ['1starts_with_digit', 'has space', 'has-dash', 'drop;', 'table.name', '', 'café', None, 42],
)
def test_identifier_rejects_unsafe_names(name):
    with pytest.raises(ValueError):
        identifier(name)


# --------------------------------------------------------------------------
# Value encoding
# --------------------------------------------------------------------------
def test_encode_value_json_encodes_dicts_and_lists():
    payload = {'a': 1, 'b': [1, 2]}
    encoded = encode_value(payload)
    assert isinstance(encoded, str)
    assert json.loads(encoded) == payload

    encoded_list = encode_value([1, 'two', None])
    assert isinstance(encoded_list, str)
    assert json.loads(encoded_list) == [1, 'two', None]


def test_encode_value_preserves_none_and_scalars():
    assert encode_value(None) is None
    assert encode_value(0) == 0
    assert encode_value(1) == 1
    assert encode_value(1.5) == 1.5
    assert encode_value('') == ''
    assert encode_value('text') == 'text'
    assert encode_value(b'bytes') == b'bytes'
    assert encode_value(True) is True


def test_encode_value_does_not_coerce_unsupported_types():
    """Tuples and datetimes must stay untouched, exactly as before the seam."""
    tuple_value = (1, 2)
    datetime_value = datetime(2024, 1, 1, 10, 0, 0)
    assert encode_value(tuple_value) is tuple_value
    assert encode_value(datetime_value) is datetime_value


# --------------------------------------------------------------------------
# Row normalisation
# --------------------------------------------------------------------------
def test_normalise_row_returns_plain_dict_with_column_order(probe_db, adapter):
    adapter.execute(
        'INSERT INTO probe (id, value, number) VALUES (?, ?, ?)',
        ('row-1', 'hello', 1.5),
        probe_db,
    )
    rows = adapter.query_all('SELECT id, value, number FROM probe', (), probe_db)
    assert len(rows) == 1
    row = rows[0]
    assert type(row) is dict
    assert list(row) == ['id', 'value', 'number']
    assert normalise_row(row) == row


def test_query_results_use_plain_python_scalars(probe_db, adapter):
    adapter.execute(
        'INSERT INTO probe (id, value, number) VALUES (?, ?, ?)',
        ('row-1', None, 2),
        probe_db,
    )
    row = adapter.query_one('SELECT id, value, number FROM probe', (), probe_db)
    assert isinstance(row['id'], str)
    assert row['value'] is None
    assert row['number'] == 2.0
    assert not isinstance(row['number'], bool)


def test_boolean_columns_stay_integers(probe_db, adapter):
    adapter.execute('CREATE TABLE flags (id TEXT PRIMARY KEY, enabled INTEGER)', (), probe_db)
    adapter.execute('INSERT INTO flags (id, enabled) VALUES (?, ?)', ('f', True), probe_db)
    row = adapter.query_one('SELECT enabled FROM flags', (), probe_db)
    assert row['enabled'] == 1
    assert not isinstance(row['enabled'], bool)


def test_query_one_returns_none_when_nothing_matches(probe_db, adapter):
    assert adapter.query_one('SELECT * FROM probe WHERE id = ?', ('missing',), probe_db) is None
    assert adapter.query_all('SELECT * FROM probe WHERE id = ?', ('missing',), probe_db) == []


# --------------------------------------------------------------------------
# json_load
# --------------------------------------------------------------------------
def test_json_load_empty_inputs_fall_back_to_empty_dict():
    assert json_load(None) == {}
    assert json_load('') == {}


def test_json_load_empty_inputs_respect_non_none_defaults():
    assert json_load(None, []) == []
    assert json_load('', []) == []
    assert json_load(None, 'fallback') == 'fallback'


def test_json_load_decodes_valid_json_text():
    assert json_load('null') is None
    assert json_load('{}') == {}
    assert json_load('[]') == []
    assert json_load('{"a": 1}') == {'a': 1}
    assert json_load('[1, 2]') == [1, 2]


def test_json_load_invalid_text_falls_back():
    assert json_load('not json') == {}
    assert json_load('not json', []) == []
    assert json_load(0) == {}


def test_json_load_returns_already_decoded_structures_unchanged():
    mapping = {'a': 1}
    sequence = [1, 2]
    assert json_load(mapping) is mapping
    assert json_load(sequence) is sequence


# --------------------------------------------------------------------------
# Empty update payload
# --------------------------------------------------------------------------
def test_empty_update_payload_is_a_no_op(probe_db, adapter):
    adapter.execute(
        'INSERT INTO probe (id, value, number) VALUES (?, ?, ?)',
        ('row-1', 'original', 1.0),
        probe_db,
    )
    adapter.update_row('probe', 'row-1', {}, db_path=probe_db)
    row = adapter.query_one('SELECT value FROM probe WHERE id = ?', ('row-1',), probe_db)
    assert row['value'] == 'original'
