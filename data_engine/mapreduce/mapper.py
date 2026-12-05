"""Hadoop Streaming Mapper for RailGuard.

Reads CSV lines from stdin, normalises each field, and emits a composite key
(the normalised full record) together with the same encoded record. Because the
key is the full record, identical records always reach the same reducer, which
makes duplicate elimination correct across distributed partitions.

The header row (passed through ``RAILGUARD_HEADER``) is skipped. Malformed
lines are reported on stderr (Hadoop logs) and never pollute the CSV output.
"""
import csv
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from protocols import US, encode_record, load_config, normalise
except ImportError:  # pragma: no cover - fallback when run standalone
    US = '\x1f'

    def normalise(v):
        return ' '.join(str(v).split())

    def encode_record(fields):
        return US.join(f.replace('\t', ' ').replace('\n', ' ') for f in fields)

    def load_config():
        return {'header': [], 'delimiter': ','}


def _looks_like_header(fields, header):
    if not header:
        return False
    if len(fields) != len(header):
        return False
    return [normalise(f).lower() for f in fields] == [normalise(h).lower() for h in header]


def map_line(line, header=None, delimiter=','):
    """Return a ``key\tvalue`` string for a single CSV line, or None to skip."""
    line = line.rstrip('\n').rstrip('\r')
    if not line.strip():
        return None
    try:
        fields = next(csv.reader([line], delimiter=delimiter))
    except (csv.Error, StopIteration):
        sys.stderr.write('railguard-mapper: malformed line skipped\n')
        return None
    if _looks_like_header(fields, header):
        return None
    encoded = encode_record([normalise(f) for f in fields])
    return f'{encoded}\t{encoded}'


def main():
    cfg = load_config()
    header = cfg.get('header') or []
    delimiter = cfg.get('delimiter', ',')
    for line in sys.stdin:
        out = map_line(line, header, delimiter)
        if out is not None:
            sys.stdout.write(out + '\n')


if __name__ == '__main__':
    main()
