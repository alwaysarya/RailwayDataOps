"""Spreadsheet-safe CSV helpers.

CSV files are routinely opened in Excel/LibreOffice/Sheets. A cell whose text
starts with ``=``, ``+``, ``-``, ``@``, a tab or a carriage return can be
interpreted as a formula, which makes user-controlled values (dataset names,
file names, lineage labels) a formula-injection vector.

The helpers here neutralise only *exported* copies. Server-side analysis keeps
reading the original, unsanitised data, so numbers and quality scores are never
changed by the protection.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Iterable, Iterator, List, Optional, Sequence

# Characters that spreadsheet applications treat as the start of a formula.
# A leading tab/CR can also be used to smuggle a formula past naive checks.
FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')
DEFAULT_PREFIX = "'"

# Encodings the rest of the upload pipeline understands, in preference order.
ENCODINGS = ('utf-8-sig', 'utf-8', 'latin-1')


def sanitize_spreadsheet_value(value, prefix: str = DEFAULT_PREFIX):
    """Prefix a dangerous string cell so it is shown as text, not executed.

    Non-string values and safe strings are returned unchanged, which keeps
    numeric columns numeric.
    """
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return prefix + value
    return value


def sanitize_spreadsheet_row(values: Iterable) -> List:
    """Sanitise every cell in a row."""
    return [sanitize_spreadsheet_value(value) for value in values]


def _detect_encoding(path: Path) -> str:
    for encoding in ENCODINGS:
        try:
            with open(path, 'r', encoding=encoding, newline='') as handle:
                handle.read(65536)
            return encoding
        except UnicodeDecodeError:
            continue
    # Latin-1 decodes any byte sequence, so this is only a defensive fallback.
    return 'latin-1'


def iter_sanitized_csv_rows(path: Path,
                            encoding: Optional[str] = None) -> Iterator[List[str]]:
    """Yield rows from ``path`` with spreadsheet-unsafe cells neutralised.

    The source file is never modified. Rows are streamed so a large export is
    not loaded into memory at once.
    """
    path = Path(path)
    chosen = encoding or _detect_encoding(path)
    with open(path, 'r', encoding=chosen, newline='', errors='replace') as handle:
        for row in csv.reader(handle):
            yield sanitize_spreadsheet_row(row)


def sanitized_csv_text(rows: Sequence[Sequence], delimiter: str = ',') -> str:
    """Render already-known rows as spreadsheet-safe CSV text."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\r\n', delimiter=delimiter)
    for row in rows:
        writer.writerow(sanitize_spreadsheet_row(row))
    return buffer.getvalue()


def safe_download_name(name: str, fallback: str = 'download.csv') -> str:
    """Return a conservative ASCII attachment name.

    Removes path components and control characters so the value cannot break the
    ``Content-Disposition`` header, and keeps the value short.
    """
    base = Path(str(name or '')).name
    cleaned = ''.join(
        ch for ch in base
        if ch.isalnum() or ch in ('-', '_', '.', ' ')
    ).strip(' .')
    return cleaned[:120] or fallback
