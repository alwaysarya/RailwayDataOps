"""Guardrails for the supply-chain gates (M2 / Category 11.3)."""
import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _security_scan_module():
    spec = importlib.util.spec_from_file_location(
        'security_scan', ROOT / 'scripts' / 'security_scan.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_security_workflow_runs_local_gate_and_trivy():
    path = ROOT / '.github' / 'workflows' / 'security-scan.yml'
    text = path.read_text(encoding='utf-8')
    data = yaml.safe_load(text)
    assert 'python scripts/security_scan.py' in text
    assert 'aquasecurity/trivy-action' in text
    assert 'pull_request' in data[True] or 'pull_request' in data.get('on', {})


def test_security_tools_are_declared():
    text = (ROOT / 'requirements-security.txt').read_text(encoding='utf-8').lower()
    for tool in ('bandit', 'pip-audit', 'detect-secrets'):
        assert tool in text


def test_bandit_config_excludes_non_production_trees():
    data = yaml.safe_load((ROOT / '.bandit').read_text(encoding='utf-8'))
    excluded = set(data.get('exclude_dirs', []))
    assert {'tests', 'frontend', 'node_modules'} <= excluded


def test_no_empty_workflow_files():
    for path in (ROOT / '.github' / 'workflows').glob('*.yml'):
        assert path.stat().st_size > 0, f'{path.name} is an empty workflow file'


def test_dependabot_covers_application_ecosystems():
    data = yaml.safe_load((ROOT / '.github' / 'dependabot.yml').read_text(encoding='utf-8'))
    ecosystems = {(item['package-ecosystem'], item['directory']) for item in data['updates']}
    assert ('pip', '/') in ecosystems
    assert ('npm', '/frontend') in ecosystems
    assert ('github-actions', '/') in ecosystems


def test_missing_scanner_fails_unless_explicitly_allowed(monkeypatch, capsys):
    scan = _security_scan_module()
    monkeypatch.setattr(scan, '_module_available', lambda name: False)

    assert scan.main([]) == 2
    assert scan.main(['--allow-missing']) == 0
    output = capsys.readouterr().out
    assert '[MISSING]' in output
    assert '[SKIP]' in output
