"""API contract tests.

`docs/api/openapi.yaml` is the contract (ADR-0006). These tests make it
impossible to add, rename or delete an API route without updating it.
"""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / 'docs' / 'api' / 'openapi.yaml'
HTTP_METHODS = {'get', 'post', 'put', 'patch', 'delete'}


@pytest.fixture(scope='module')
def spec():
    with SPEC_PATH.open(encoding='utf-8') as handle:
        return yaml.safe_load(handle)


@pytest.fixture(scope='module')
def app():
    from backend.app.factory import create_app
    return create_app('testing')


def _flask_path_to_openapi(rule: str) -> str:
    return re.sub(r'<(?:[^:<>]+:)?([^<>]+)>', r'{\1}', rule)


def _registered_operations(app):
    """Return ``{(path, frozenset(methods))}`` with methods merged per path.

    Werkzeug registers one ``Rule`` per method group, so the same path can
    appear several times; the contract describes the path once.
    """
    merged = {}
    for rule in app.url_map.iter_rules():
        methods = {m.lower() for m in rule.methods - {'HEAD', 'OPTIONS'}}
        if not methods:
            continue
        path = _flask_path_to_openapi(rule.rule)
        merged[path] = merged.get(path, set()) | methods
    return {(path, frozenset(methods)) for path, methods in merged.items()}


def _documented_operations(spec):
    operations = set()
    for path, item in (spec.get('paths') or {}).items():
        methods = frozenset(m for m in item if m in HTTP_METHODS)
        if methods:
            operations.add((path, methods))
    return operations


def _api_rules(app):
    return [(path, methods) for path, methods in _registered_operations(app)
            if path.startswith('/api/v1')]


def test_spec_is_valid_openapi_root(spec):
    assert spec['openapi'].startswith('3.')
    assert spec['info']['title']
    assert spec['info']['version']
    assert spec.get('paths')


def test_every_api_route_is_documented(spec, app):
    documented = {(path, method) for path, methods in _documented_operations(spec) for method in methods}
    missing = []
    for path, methods in _api_rules(app):
        for method in methods:
            if (path, method) not in documented:
                missing.append(f'{method.upper()} {path}')
    assert not missing, 'routes missing from docs/api/openapi.yaml:\n' + '\n'.join(sorted(missing))


def test_every_documented_path_exists(spec, app):
    registered = _registered_operations(app)
    registered_paths = {path for path, _ in registered}
    extra = sorted(set(spec['paths']) - registered_paths)
    assert not extra, 'documented paths with no registered route:\n' + '\n'.join(extra)


def test_documented_methods_match_registered_methods(spec, app):
    registered = _registered_operations(app)
    mismatches = []
    for path, methods in _documented_operations(spec):
        actual = next((m for p, m in registered if p == path), None)
        if actual is None:
            continue
        if methods != actual:
            mismatches.append(f'{path}: documented={sorted(methods)} registered={sorted(actual)}')
    assert not mismatches, '\n'.join(mismatches)


def test_health_endpoints_are_documented(spec):
    for path in ('/health', '/ready', '/live'):
        assert path in spec['paths'], f'{path} must be documented'


def test_operation_ids_are_unique(spec):
    seen = {}
    duplicates = []
    for path, item in spec['paths'].items():
        for method, operation in item.items():
            if method not in HTTP_METHODS:
                continue
            operation_id = operation.get('operationId')
            assert operation_id, f'{method.upper()} {path} has no operationId'
            if operation_id in seen:
                duplicates.append(f'{operation_id}: {seen[operation_id]} and {method.upper()} {path}')
            seen[operation_id] = f'{method.upper()} {path}'
    assert not duplicates, '\n'.join(duplicates)


def test_all_refs_resolve(spec):
    unresolved = []

    def resolve(pointer: str):
        assert pointer.startswith('#/'), f'external refs are not supported: {pointer}'
        node = spec
        for part in pointer[2:].split('/'):
            part = part.replace('~1', '/').replace('~0', '~')
            node = node[part]
        return node

    def walk(node, location):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == '$ref':
                    try:
                        resolve(value)
                    except (KeyError, AssertionError) as exc:
                        unresolved.append(f'{location}: {value} ({exc})')
                else:
                    walk(value, f'{location}/{key}')
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f'{location}/{index}')

    walk(spec, '#')
    assert not unresolved, 'unresolved $refs:\n' + '\n'.join(unresolved)


def test_every_operation_declares_responses(spec):
    missing = []
    for path, item in spec['paths'].items():
        for method, operation in item.items():
            if method not in HTTP_METHODS:
                continue
            if not operation.get('responses'):
                missing.append(f'{method.upper()} {path}')
    assert not missing, 'operations without responses:\n' + '\n'.join(missing)


def test_binary_endpoints_do_not_claim_a_json_envelope(spec):
    binary_paths = [
        '/api/v1/datasets/{dataset_id}/download/original',
        '/api/v1/datasets/{dataset_id}/download/cleaned',
        '/api/v1/jobs/{job_id}/output',
        '/api/v1/reports/{report_id}/download',
    ]
    for path in binary_paths:
        content = spec['paths'][path]['get']['responses']['200']['content']
        assert 'text/csv' in content or 'application/octet-stream' in content
