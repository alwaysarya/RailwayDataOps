"""Server-side validation of uploaded dataset content.

An extension check is not enough: a file named ``dataset.csv`` can still contain
binary data, an HTML document, or an archive. These checks run on the raw bytes
before anything is written to disk, and reject content that is clearly not a
text CSV.

The checks are intentionally conservative and cheap (they inspect a bounded
sample), so they never become a denial-of-service surface themselves.
"""
from __future__ import annotations

from pathlib import Path

MAX_FILENAME_LENGTH = 255
SAMPLE_BYTES = 64 * 1024
MAX_CONTROL_RATIO = 0.01

# Signatures that indicate a non-CSV document. Compared after stripping a UTF-8
# BOM and leading whitespace, case-insensitively.
_BINARY_SIGNATURES = (
    b'<!doctype html',
    b'<html',
    b'<head',
    b'<body',
    b'<script',
    b'<svg',
    b'<?xml',
    b'%pdf-',
    b'pk\x03\x04',      # zip / docx / xlsx
    b'\x1f\x8b',        # gzip
    b'\x7felf',
    b'\xff\xd8\xff',    # jpeg
    b'\x89png',
)

_ALLOWED_CONTROL = {0x09, 0x0A, 0x0D}
_BOM = b'\xef\xbb\xbf'


class UploadContentError(ValueError):
    """Raised when an upload's content does not look like a CSV."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def sanitize_filename(name: str) -> str:
    """Return a safe display/storage file name or raise.

    Path components are dropped (no traversal), control characters removed and
    the length bounded.
    """
    original = Path(str(name or '')).name
    cleaned = ''.join(ch for ch in original if ord(ch) >= 0x20 and ch != '\x7f')
    cleaned = cleaned.strip()
    if not cleaned or cleaned in ('.', '..'):
        raise UploadContentError('The uploaded file has no usable file name.')
    if len(cleaned) > MAX_FILENAME_LENGTH:
        raise UploadContentError(
            f'The file name is longer than {MAX_FILENAME_LENGTH} characters.'
        )
    return cleaned


def validate_upload_content(data: bytes) -> None:
    """Reject content that is not plausible text CSV.

    Raises :class:`UploadContentError` with a user-facing message.
    """
    if not data:
        raise UploadContentError('The uploaded file is empty.')

    if b'\x00' in data:
        raise UploadContentError(
            'The file contains binary data (NUL bytes), not CSV text.'
        )

    sample = data[:SAMPLE_BYTES]
    head = sample[len(_BOM):] if sample.startswith(_BOM) else sample
    head_lower = head.lstrip()[:512].lower()
    for signature in _BINARY_SIGNATURES:
        if head_lower.startswith(signature):
            raise UploadContentError(
                'The file does not look like CSV data (it contains a document '
                'or archive signature).'
            )

    # Count binary control characters; a little whitespace is normal in text.
    controls = sum(
        1 for byte in sample
        if byte < 0x20 and byte not in _ALLOWED_CONTROL
    )
    if sample and controls / len(sample) > MAX_CONTROL_RATIO:
        raise UploadContentError(
            'The file contains too many binary control characters to be CSV text.'
        )
