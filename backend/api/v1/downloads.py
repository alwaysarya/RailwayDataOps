"""Download helpers for human-facing CSV exports.

Stored data products (cleaned/quarantine files) are read back by the analysis
services, so they must keep their exact values. When the same file is offered
for download, it is streamed through :mod:`backend.core.csv_safety` so cells
cannot execute as spreadsheet formulas in Excel/Sheets.
"""
from __future__ import annotations

import csv
import io
import logging
from pathlib import Path

from flask import Response, stream_with_context

from backend.core.csv_safety import iter_sanitized_csv_rows, safe_download_name

CHUNK_BYTES = 64 * 1024
LOGGER = logging.getLogger(__name__)


def sanitized_csv_response(path, download_name: str) -> Response:
    """Stream ``path`` as an attachment with formula cells neutralised."""
    source = Path(path)

    def generate():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        try:
            for row in iter_sanitized_csv_rows(source):
                writer.writerow(row)
                if buffer.tell() >= CHUNK_BYTES:
                    yield buffer.getvalue()
                    buffer.seek(0)
                    buffer.truncate(0)
            if buffer.tell():
                yield buffer.getvalue()
        except OSError:
            LOGGER.exception('Failed while streaming safe CSV download %s', source)

    response = Response(stream_with_context(generate()), mimetype='text/csv')
    response.headers['Content-Disposition'] = (
        f'attachment; filename="{safe_download_name(download_name)}"'
    )
    # The body is generated per request; never let a proxy reuse it.
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
