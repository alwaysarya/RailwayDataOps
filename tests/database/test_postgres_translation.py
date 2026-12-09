"""Unit tests for PostgreSQL SQL translation (no server required)."""
import pytest

from backend.core.db.dialect import POSTGRES_DIALECT, SQLITE_DIALECT
from backend.core.db.sql_translation import prepare_sql, translate_sql


def _psycopg_query(sql: str) -> str:
    """Return the query psycopg's client-side parser would actually send.

    psycopg parses ``%`` placeholders before a statement reaches the server, so
    this catches both malformed escaping and placeholders accidentally hidden
    inside dollar-quoted content. It needs no running PostgreSQL server.
    """
    queries = pytest.importorskip('psycopg._queries')
    parse = getattr(queries, '_query2pg', None)
    if parse is None:  # pragma: no cover - depends on psycopg internals
        pytest.skip('psycopg query parser is unavailable')
    return parse(sql.encode('utf-8'), 'utf-8')[0].decode('utf-8')


def test_placeholders_are_translated():
    assert translate_sql('SELECT * FROM t WHERE id = ?') == 'SELECT * FROM t WHERE id = %s'
    assert translate_sql('INSERT INTO t (a, b) VALUES (?, ?)') == (
        'INSERT INTO t (a, b) VALUES (%s, %s)'
    )


def test_like_becomes_ilike_outside_literals():
    assert translate_sql('SELECT * FROM t WHERE name LIKE ?') == (
        'SELECT * FROM t WHERE name ILIKE %s'
    )
    # NOT LIKE and lowercase are rewritten too.
    assert translate_sql('SELECT * FROM t WHERE name not like ?') == (
        'SELECT * FROM t WHERE name not ILIKE %s'
    )


def test_strings_comments_and_quoted_identifiers_are_not_rewritten():
    sql = (
        "SELECT 'LIKE ? 100%' AS value, \"LIKE?\" FROM t "
        "WHERE name LIKE ? -- LIKE ? 100%\n"
        "/* LIKE ? 50% */ AND value = ?"
    )
    translated = translate_sql(sql)
    # SQL text is preserved, but literal percent signs are doubled for psycopg.
    assert "'LIKE ? 100%%'" in translated
    assert '"LIKE?"' in translated
    assert '-- LIKE ? 100%%' in translated
    assert '/* LIKE ? 50%% */' in translated
    assert translated.count('ILIKE') == 1
    assert translated.count('%s') == 2

    parsed = _psycopg_query(translated)
    assert "'LIKE ? 100%'" in parsed
    assert '-- LIKE ? 100%' in parsed
    assert '/* LIKE ? 50% */' in parsed
    assert parsed.count('$1') == 1
    assert parsed.count('$2') == 1


def test_dollar_quoted_blocks_are_not_rewritten():
    sql = "SELECT $tag$LIKE ? 100%$tag$, ? AS bound"
    translated = translate_sql(sql)
    assert translated == "SELECT $tag$LIKE ? 100%%$tag$, %s AS bound"
    assert _psycopg_query(translated) == "SELECT $tag$LIKE ? 100%$tag$, $1 AS bound"


def test_literal_percent_is_escaped_for_bound_statements():
    translated = translate_sql("SELECT '100%' AS pct, ? AS bound")
    assert translated == "SELECT '100%%' AS pct, %s AS bound"
    assert _psycopg_query(translated) == "SELECT '100%' AS pct, $1 AS bound"

    # A literal percent in normal SQL is doubled for psycopg's parser.
    translated = translate_sql('SELECT 10 % 3 AS remainder, ? AS bound')
    assert translated == 'SELECT 10 %% 3 AS remainder, %s AS bound'
    assert _psycopg_query(translated) == 'SELECT 10 % 3 AS remainder, $1 AS bound'


def test_percent_in_single_quoted_string():
    translated = translate_sql("SELECT '100%'")
    assert translated == "SELECT '100%%'"
    assert _psycopg_query(translated) == "SELECT '100%'"


def test_percent_in_double_quoted_identifier():
    translated = translate_sql('SELECT "col%name" FROM t')
    assert translated == 'SELECT "col%%name" FROM t'
    assert _psycopg_query(translated) == 'SELECT "col%name" FROM t'


def test_percent_in_line_comment():
    translated = translate_sql('SELECT 1 -- 50% done\n, ?')
    assert translated == 'SELECT 1 -- 50%% done\n, %s'
    assert _psycopg_query(translated) == 'SELECT 1 -- 50% done\n, $1'


def test_percent_in_block_comment():
    translated = translate_sql('SELECT /* 50% */ ?')
    assert translated == 'SELECT /* 50%% */ %s'
    assert _psycopg_query(translated) == 'SELECT /* 50% */ $1'


def test_percent_in_dollar_quoted_string():
    translated = translate_sql('SELECT $$a%b$$, ?')
    assert translated == 'SELECT $$a%%b$$, %s'
    parsed = _psycopg_query(translated)
    assert parsed == 'SELECT $$a%b$$, $1'
    # psycopg must not mistake the literal %b for a binary placeholder.
    assert '$$a$1$$' not in parsed


def test_percent_in_modulo_expression():
    translated = translate_sql('SELECT 10 % 3, ?')
    assert translated == 'SELECT 10 %% 3, %s'
    assert _psycopg_query(translated) == 'SELECT 10 % 3, $1'


def test_combined_percent_cases_with_bound_parameters():
    sql = (
        "SELECT '100%' AS \"pct%\", 10 % 3 AS rem, $$a%b$$ AS body, ? AS first\n"
        "-- line 50% comment\n"
        "/* block 25% comment */ WHERE name LIKE ? AND note = 'x%y'"
    )
    translated = translate_sql(sql)
    assert translated == (
        "SELECT '100%%' AS \"pct%%\", 10 %% 3 AS rem, $$a%%b$$ AS body, %s AS first\n"
        "-- line 50%% comment\n"
        "/* block 25%% comment */ WHERE name ILIKE %s AND note = 'x%%y'"
    )

    parsed = _psycopg_query(translated)
    assert parsed == (
        "SELECT '100%' AS \"pct%\", 10 % 3 AS rem, $$a%b$$ AS body, $1 AS first\n"
        "-- line 50% comment\n"
        "/* block 25% comment */ WHERE name ILIKE $2 AND note = 'x%y'"
    )


def test_escape_percent_false_leaves_percent_untouched():
    assert translate_sql("SELECT '100%', 10 % 3, ?", escape_percent=False) == (
        "SELECT '100%', 10 % 3, %s"
    )


def test_sqlite_sql_is_returned_unchanged():
    sql = 'SELECT * FROM t WHERE name LIKE ? AND pct = 10 % 3'
    assert prepare_sql(sql, SQLITE_DIALECT) == sql


def test_postgres_prepare_uses_translation():
    assert prepare_sql('SELECT * FROM t WHERE name LIKE ?', POSTGRES_DIALECT) == (
        'SELECT * FROM t WHERE name ILIKE %s'
    )
