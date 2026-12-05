"""Hadoop Streaming Reducer for RailGuard.

Receives ``key\tvalue`` pairs (already grouped and sorted by Hadoop), removes
duplicates within each composite-record group, applies per-field cleaning and
emits plain CSV rows. No Hadoop protocol artifacts or headers are written; the
application prepends the validated header when assembling the final file.
"""
import csv
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from protocols import clean_field, decode_record, load_config
except ImportError:  # pragma: no cover - fallback when run standalone
    def decode_record(encoded):
        return encoded.split('\x1f')

    def clean_field(name, value, cfg):
        return value

    def load_config():
        return {'header': [], 'numeric_columns': set(), 'date_columns': set(),
                'status_column': '', 'delimiter': ','}


def reduce_group(header, values, cfg, seen):
    """Clean a group of identical-record values, deduplicating via ``seen``."""
    out_rows = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        fields = decode_record(value)
        cleaned = []
        for i, val in enumerate(fields):
            name = header[i] if i < len(header) else f'col_{i}'
            cleaned.append(clean_field(name, val, cfg))
        out_rows.append(cleaned)
    return out_rows


def main():
    cfg = load_config()
    header = cfg.get('header') or []
    delimiter = cfg.get('delimiter', ',')
    writer = csv.writer(sys.stdout, delimiter=delimiter, lineterminator='\n')
    seen = set()

    current_key = None
    current_values = []

    def flush(key, values):
        if key is None:
            return
        for row in reduce_group(header, values, cfg, seen):
            writer.writerow(row)

    for line in sys.stdin:
        line = line.rstrip('\n').rstrip('\r')
        if not line:
            continue
        if '\t' in line:
            key, value = line.split('\t', 1)
        else:
            key, value = line, line
        if key != current_key:
            flush(current_key, current_values)
            current_key = key
            current_values = [value]
        else:
            current_values.append(value)
    flush(current_key, current_values)


if __name__ == '__main__':
    main()
