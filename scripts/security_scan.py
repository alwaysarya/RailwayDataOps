#!/usr/bin/env python3
"""Run the repository's security gates.

Three real checks run by default:

* **SAST** — Bandit over ``backend/`` and ``scripts/``.
* **SCA** — pip-audit against ``requirements.txt``.
* **Secrets** — detect-secrets over git-tracked files.

Container image scanning (Trivy) runs in CI because it needs a built image.

Exit codes: ``0`` clean, ``1`` findings, ``2`` a tool was missing or failed.
Missing tools are a failure unless ``--allow-missing`` is passed, so a green
local run cannot silently mean "nothing was checked".
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess  # scanner wrapper; fixed argv, no shell  # nosec B404
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
SECRET_EXCLUDE = (  # path exclusions, not a credential  # nosec B105
    r'(node_modules|\.venv|venv|storage/|database/|artifacts/|logs/|\.git/'
    r'|package-lock\.json|frontend/dist/)'
)


class ScanError(RuntimeError):
    """A scanner could not run."""


def _run(cmd: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(  # fixed argv, no shell  # nosec B603
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def run_bandit() -> List[str]:
    """Return human-readable Bandit findings (empty means clean)."""
    with tempfile.NamedTemporaryFile(suffix='.json', delete=False) as handle:
        output = Path(handle.name)
    try:
        result = _run([
            sys.executable, '-m', 'bandit',
            '-c', str(ROOT / '.bandit'),
            '-r', 'backend', 'scripts',
            '-f', 'json', '-o', str(output),
        ])
        try:
            report = json.loads(output.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as exc:
            raise ScanError(
                f'Bandit did not produce a JSON report: {exc}\n{result.stderr[-800:]}'
            ) from exc
    finally:
        output.unlink(missing_ok=True)

    findings = []
    for item in report.get('results', []):
        findings.append(
            f"{item['test_id']} {item['issue_severity']} "
            f"{item['filename']}:{item['line_number']} — {item['issue_text']}"
        )
    return findings


def run_pip_audit() -> List[str]:
    """Return SCA findings for the runtime requirements."""
    with tempfile.NamedTemporaryFile(suffix='.json', delete=False) as handle:
        output = Path(handle.name)
    try:
        result = _run([
            sys.executable, '-m', 'pip_audit',
            '-r', 'requirements.txt',
            '--progress-spinner', 'off',
            '--timeout', '60',
            '--format', 'json',
            '--output', str(output),
        ])
        try:
            report = json.loads(output.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as exc:
            raise ScanError(
                f'pip-audit did not produce a JSON report: {exc}\n{result.stderr[-800:]}'
            ) from exc
    finally:
        output.unlink(missing_ok=True)

    findings = []
    for dependency in report.get('dependencies', []):
        for vuln in dependency.get('vulns', []):
            findings.append(
                f"{dependency.get('name')} {dependency.get('version')} — "
                f"{vuln.get('id')}: {vuln.get('description', '')[:120]}"
            )
    return findings


def run_secret_scan() -> List[str]:
    """Return detect-secrets findings for git-tracked files."""
    result = _run([
        sys.executable, '-m', 'detect_secrets', 'scan',
        '--exclude-files', SECRET_EXCLUDE,
    ])
    if result.returncode != 0:
        raise ScanError(f'detect-secrets failed:\n{result.stderr[-800:]}')
    try:
        report: Dict[str, Any] = json.loads(result.stdout or '{}')
    except json.JSONDecodeError as exc:
        raise ScanError(f'detect-secrets returned invalid JSON: {exc}') from exc

    findings = []
    for filename, detections in report.get('results', {}).items():
        for detection in detections:
            findings.append(
                f"{filename}:{detection.get('line_number')} — {detection.get('type')}"
            )
    return findings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Run RailGuard security gates.')
    parser.add_argument(
        '--allow-missing',
        action='store_true',
        help='skip a scanner whose tool is not installed (default: fail)',
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='emit a machine-readable summary instead of text',
    )
    args = parser.parse_args(argv)

    checks = [
        ('SAST (bandit)', 'bandit', run_bandit),
        ('SCA (pip-audit)', 'pip_audit', run_pip_audit),
        ('Secrets (detect-secrets)', 'detect_secrets', run_secret_scan),
    ]

    results = {}
    findings_found = False
    tool_error = False
    for label, module, runner in checks:
        if not _module_available(module):
            message = (
                f'missing tool {module}; install requirements-security.txt '
                'or pass --allow-missing'
            )
            if args.allow_missing:
                results[label] = {'status': 'skipped', 'message': message, 'findings': []}
                if not args.json:
                    print(f'[SKIP] {label}: {message}')
            else:
                results[label] = {'status': 'missing', 'message': message, 'findings': []}
                tool_error = True
                if not args.json:
                    print(f'[MISSING] {label}: {message}')
            continue
        try:
            findings = runner()
        except ScanError as exc:
            results[label] = {'status': 'error', 'message': str(exc), 'findings': []}
            tool_error = True
            if not args.json:
                print(f'[ERROR] {label}: {exc}')
            continue

        if findings:
            findings_found = True
            results[label] = {'status': 'failed', 'findings': findings}
            if not args.json:
                print(f'[FAIL] {label}: {len(findings)} finding(s)')
                for finding in findings:
                    print(f'    - {finding}')
        else:
            results[label] = {'status': 'passed', 'findings': []}
            if not args.json:
                print(f'[OK] {label}: no findings')

    passed = not (findings_found or tool_error)
    if args.json:
        print(json.dumps({'passed': passed, 'checks': results}, indent=2))
    elif findings_found:
        print('\nSecurity scan failed: findings require review.')
    elif tool_error:
        print('\nSecurity scan failed: a scanner did not run.')
    else:
        print('\nSecurity scan passed.')

    if findings_found:
        return 1
    if tool_error:
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
