#!/usr/bin/env python3
"""Run a real Hadoop Streaming cleaning job for a stored dataset.

Fails honestly when Hadoop/HDFS/YARN are unavailable; it never falls back to
local processing.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Run a Hadoop cleaning job.')
    parser.add_argument('--dataset-id', help='Dataset id to process.')
    parser.add_argument('--config', default='{}', help='Cleaning config as a JSON object.')
    parser.add_argument('--list', action='store_true', help='List datasets and exit.')
    args = parser.parse_args(argv)

    from backend.core.database import init_db
    init_db()

    from backend.services import dataset_service, job_service

    if args.list:
        datasets = dataset_service.list_datasets()
        if not datasets:
            print('No datasets found. Upload one first.')
            return 0
        for dataset in datasets:
            print(f"{dataset['id']}  {dataset.get('original_filename')}  "
                  f"rows={dataset.get('row_count')} status={dataset.get('status')}")
        return 0

    if not args.dataset_id:
        parser.error('--dataset-id is required (or use --list)')

    try:
        config = json.loads(args.config)
    except json.JSONDecodeError as exc:
        parser.error(f'--config is not valid JSON: {exc}')

    try:
        job = job_service.create_job(args.dataset_id, mode='hadoop', config=config, background=False)
    except job_service.JobError as exc:
        print(f'Job could not be created: {exc}')
        return 1

    print(f"Job {job['id']} status: {job['status']}")
    if job.get('error'):
        print(f"Error: {job['error']}")
    summary = job.get('summary') or {}
    for key in ('original_records', 'cleaned_records', 'duplicates_removed', 'mode', 'hadoop_job_id'):
        if key in summary:
            print(f'  {key}: {summary[key]}')
    return 0 if job['status'] == 'completed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
