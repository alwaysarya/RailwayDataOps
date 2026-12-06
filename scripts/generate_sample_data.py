#!/usr/bin/env python3
"""Generate a deterministic sample railway dataset for demos and tests.

The data is synthetic but structurally realistic, and deliberately contains a
small number of defects (missing values, invalid numerics, duplicates) so that
the quality and cleaning engines have something to report.
"""
import argparse
import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIONS = ['Central', 'Northgate', 'Riverside', 'Eastfield', 'Harbour',
            'Westbridge', 'Kings Cross', 'Meadow Park', 'Hillcrest', 'Docklands']
STATUSES = ['On Time', 'Delayed', 'Cancelled', 'Early', 'Departed', 'Arrived']
FIELDS = ['train_id', 'station', 'arrival_time', 'departure_time',
          'platform', 'delay_minutes', 'passengers', 'status']


def _minutes_to_time(minutes):
    minutes %= 24 * 60
    return f'{minutes // 60:02d}:{minutes % 60:02d}'


def build_rows(count, seed, defect_rate):
    rng = random.Random(seed)  # deterministic sample data, not cryptography  # nosec B311
    rows = []
    for index in range(count):
        arrival = rng.randint(0, 23 * 60 + 59)
        delay = rng.choice([0, 0, 0, 2, 5, 10, 15, 25])
        row = {
            'train_id': f'TR-{1000 + index}',
            'station': rng.choice(STATIONS),
            'arrival_time': _minutes_to_time(arrival),
            'departure_time': _minutes_to_time(arrival + rng.randint(1, 8)),
            'platform': rng.randint(1, 12),
            'delay_minutes': delay,
            'passengers': rng.randint(20, 900),
            'status': rng.choice(STATUSES),
        }
        if rng.random() < defect_rate:
            field = rng.choice(FIELDS)
            row[field] = ''
        if rng.random() < defect_rate:
            row[rng.choice(['platform', 'delay_minutes', 'passengers'])] = 'n/a'
        if rng.random() < defect_rate:
            row['status'] = '???'
        rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description='Generate a sample railway dataset.')
    parser.add_argument('--rows', type=int, default=200, help='Number of base rows (default 200).')
    parser.add_argument('--seed', type=int, default=42, help='Random seed (default 42).')
    parser.add_argument('--defect-rate', type=float, default=0.05,
                        help='Probability of injecting a defect per check (default 0.05).')
    parser.add_argument('--duplicate-rate', type=float, default=0.02,
                        help='Fraction of rows appended as duplicates (default 0.02).')
    parser.add_argument('--output', default='uploads/generated_sample_dataset.csv',
                        help='Output CSV path relative to the project root.')
    args = parser.parse_args(argv)

    if args.rows < 1:
        parser.error('--rows must be >= 1')
    if not 0 <= args.defect_rate <= 1:
        parser.error('--defect-rate must be between 0 and 1')

    rows = build_rows(args.rows, args.seed, args.defect_rate)
    duplicate_count = int(len(rows) * max(0.0, args.duplicate_rate))
    if duplicate_count:
        rng = random.Random(args.seed + 1)  # deterministic sample data, not cryptography  # nosec B311
        rows.extend(dict(rng.choice(rows)) for _ in range(duplicate_count))

    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)

    with open(output, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    print(f'Wrote {len(rows)} rows ({duplicate_count} duplicates) to {output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
