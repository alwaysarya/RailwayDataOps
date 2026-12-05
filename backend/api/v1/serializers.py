"""Serialisers that strip server filesystem paths from API payloads."""
from pathlib import Path


def public_dataset(dataset):
    if not dataset:
        return dataset
    out = dict(dataset)
    raw_path = out.pop('raw_path', None)
    cleaned_path = out.get('cleaned_path', None)
    out.pop('stored_filename', None)
    out['has_original'] = bool(raw_path)
    out['has_cleaned'] = bool(cleaned_path and Path(cleaned_path).exists())
    if cleaned_path:
        out['cleaned_path'] = cleaned_path
    return out


def public_job(job):
    if not job:
        return job
    out = dict(job)
    output_path = out.pop('output_path', None)
    out.pop('quarantine_path', None)
    out['has_output'] = bool(output_path) and out.get('status') == 'completed'
    return out


def public_report(report):
    if not report:
        return report
    out = dict(report)
    out.pop('path', None)
    return out
