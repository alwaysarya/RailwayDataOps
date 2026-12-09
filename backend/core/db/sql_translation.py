"""Dialect-aware, literal-safe SQL translation.

Services write SQLite-flavoured SQL with ``?`` placeholders and ``LIKE``. The
PostgreSQL adapter translates that SQL without ever interpolating values:

* ``?`` becomes ``%s`` outside strings, comments and dollar-quoted blocks;
* a literal ``%`` is escaped as ``%%`` so psycopg's placeholder parser sees it
  correctly, including inside strings, quoted identifiers, comments and
  dollar-quoted blocks;
* ``LIKE`` becomes ``ILIKE`` outside strings/comments when the dialect declares
  case-insensitive matching.

Values remain bound parameters throughout. The scanner is deliberately small
and only understands the constructs used by this application, but it does cover
single/double quotes, line comments, nested block comments and dollar quotes so
keywords inside literals are never rewritten.
"""
from __future__ import annotations

import re
from typing import Callable, List

from backend.core.db.dialect import Dialect

_DOLLAR_TAG_RE = re.compile(r'\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$')


def _escape_percent(text: str, escape_percent: bool) -> str:
    """Double literal percent signs so psycopg's parser leaves them alone.

    psycopg parses ``%`` placeholders in the whole statement whenever parameters
    are bound, not only in normal SQL text. Copies of quoted strings, quoted
    identifiers, comments and dollar-quoted blocks therefore need the same
    escaping. ``%%`` is decoded back to a single ``%`` by the driver.
    """
    return text.replace('%', '%%') if escape_percent else text


def _copy_quoted(sql: str, start: int, quote: str) -> int:
    """Return the index just past a quoted block beginning at ``start``."""
    index = start + 1
    length = len(sql)
    while index < length:
        if sql[index] == quote:
            if index + 1 < length and sql[index + 1] == quote:
                index += 2
                continue
            return index + 1
        index += 1
    return length


def _translate_normal(
    sql: str,
    index: int,
    out: List[str],
    placeholder: str,
    like_operator: str,
    escape_percent: bool,
) -> int:
    char = sql[index]

    if char == '?':
        out.append(placeholder)
        return index + 1
    if char == '%' and escape_percent:
        out.append('%%')
        return index + 1
    if char.isalpha() or char == '_':
        end = index + 1
        while end < len(sql) and (sql[end].isalnum() or sql[end] == '_'):
            end += 1
        word = sql[index:end]
        if word.upper() == 'LIKE' and like_operator:
            out.append(like_operator)
        else:
            out.append(word)
        return end
    out.append(char)
    return index + 1


def translate_sql(
    sql: str,
    *,
    placeholder: str = '%s',
    like_operator: str | None = 'ILIKE',
    escape_percent: bool = True,
) -> str:
    """Translate SQLite SQL to the target dialect without touching literals."""
    out: List[str] = []
    index = 0
    length = len(sql)
    while index < length:
        char = sql[index]
        next_char = sql[index + 1] if index + 1 < length else ''

        if char == "'":
            end = _copy_quoted(sql, index, "'")
            out.append(_escape_percent(sql[index:end], escape_percent))
            index = end
        elif char == '"':
            end = _copy_quoted(sql, index, '"')
            out.append(_escape_percent(sql[index:end], escape_percent))
            index = end
        elif char == '-' and next_char == '-':
            end = sql.find('\n', index)
            end = length if end == -1 else end
            out.append(_escape_percent(sql[index:end], escape_percent))
            index = end
        elif char == '/' and next_char == '*':
            depth = 1
            end = index + 2
            while end < length and depth:
                if sql.startswith('/*', end):
                    depth += 1
                    end += 2
                elif sql.startswith('*/', end):
                    depth -= 1
                    end += 2
                else:
                    end += 1
            out.append(_escape_percent(sql[index:end], escape_percent))
            index = end
        elif char == '$':
            match = _DOLLAR_TAG_RE.match(sql, index)
            if match:
                tag = match.group(0)
                closing = sql.find(tag, index + len(tag))
                end = length if closing == -1 else closing + len(tag)
                out.append(_escape_percent(sql[index:end], escape_percent))
                index = end
            else:
                out.append(char)
                index += 1
        else:
            index = _translate_normal(
                sql,
                index,
                out,
                placeholder,
                like_operator or '',
                escape_percent,
            )
    return ''.join(out)


def prepare_sql(sql: str, dialect: Dialect, params: object = ()) -> str:
    """Return SQL ready for the adapter's driver.

    SQLite SQL is returned unchanged. PostgreSQL SQL is translated once per
    call; ``params`` is accepted so callers can document that binding is
    unchanged, but values are never read here.
    """
    if dialect.placeholder == '?':
        return sql
    like_operator = dialect.like_operator if dialect.like_case_insensitive else None
    return translate_sql(
        sql,
        placeholder=dialect.placeholder,
        like_operator=like_operator,
        escape_percent=True,
    )


__all__ = ['prepare_sql', 'translate_sql']
