"""Architecture conformance tests.

These tests fail when the layering described in
``docs/architecture/backend_architecture.md`` erodes. They are intentionally
source-level checks: a dependency that is not allowed should be caught in review
*and* in CI.
"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / 'backend'


def _python_files(directory: Path):
    return sorted(p for p in directory.rglob('*.py') if '__pycache__' not in p.parts)


def _imports(path: Path):
    """Yield the dotted module names imported by ``path``."""
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ''
            if node.level:  # relative import: record the module only
                yield '.' * node.level + module
            else:
                yield module


def _offenders(directory: Path, predicate):
    found = []
    for path in _python_files(directory):
        for module in _imports(path):
            if predicate(module):
                found.append(f'{path.relative_to(ROOT)} -> {module}')
    return found


def _is_persistence_import(module: str) -> bool:
    """Match the public façade and the adapter seam only.

    A bare ``backend.core.db`` prefix must not be used: it would also match
    ``backend.core.database``. The dot-suffixed form does not.
    """
    return (
        module == 'backend.core.database'
        or module.startswith('backend.core.database.')
        or module == 'backend.core.db'
        or module.startswith('backend.core.db.')
    )


def test_services_do_not_import_flask_or_http_layer():
    offenders = _offenders(
        BACKEND / 'services',
        lambda m: m == 'flask' or m.startswith('flask.') or m == 'backend.api' or m.startswith('backend.api.'),
    )
    assert not offenders, 'services must not depend on the HTTP layer:\n' + '\n'.join(offenders)


def test_core_does_not_import_flask_or_http_layer():
    offenders = _offenders(
        BACKEND / 'core',
        lambda m: m == 'flask' or m.startswith('flask.') or m == 'backend.api' or m.startswith('backend.api.'),
    )
    assert not offenders, 'core must not depend on the HTTP layer:\n' + '\n'.join(offenders)


def test_routes_do_not_touch_sqlite_directly():
    offenders = _offenders(BACKEND / 'api', _is_persistence_import)
    assert not offenders, 'routes must reach persistence through a service:\n' + '\n'.join(offenders)


def test_domain_has_no_framework_or_database_dependency():
    offenders = _offenders(
        BACKEND / 'domain',
        lambda m: (
            m == 'flask'
            or m.startswith('flask.')
            or m == 'backend.api'
            or m.startswith('backend.api.')
            or _is_persistence_import(m)
        ),
    )
    assert not offenders, 'domain must stay framework-free:\n' + '\n'.join(offenders)


def test_services_never_spawn_processes_directly():
    offenders = _offenders(
        BACKEND / 'services',
        lambda m: m in ('subprocess', 'shlex') or m.startswith('subprocess.'),
    )
    assert not offenders, 'services must use the Hadoop integration instead of spawning processes:\n' + '\n'.join(offenders)


def test_wsl_execution_is_confined_to_the_hadoop_adapter():
    violations = []
    for path in _python_files(BACKEND):
        if path.parts[-3:-1] == ('integrations', 'hadoop'):
            continue
        text = path.read_text(encoding='utf-8')
        if 'wsl.exe' in text:
            violations.append(str(path.relative_to(ROOT)))
    assert not violations, 'wsl.exe may only be referenced by backend/integrations/hadoop:\n' + '\n'.join(violations)


def test_route_blueprints_are_registered_in_the_factory():
    factory = (BACKEND / 'app' / 'factory.py').read_text(encoding='utf-8')
    for path in sorted((BACKEND / 'api' / 'v1' / 'routes').glob('*.py')):
        if path.name.startswith('_'):
            continue
        module = f'backend.api.v1.routes.{path.stem}'
        assert module in factory, f'{module} is not imported by the application factory'


def test_no_service_module_is_empty():
    empty = [str(p.relative_to(ROOT)) for p in _python_files(BACKEND / 'services')
             if not p.read_text(encoding='utf-8').strip()]
    assert not empty, 'empty service modules are misleading:\n' + '\n'.join(empty)


@pytest.mark.parametrize('package', ['services', 'core', 'api', 'integrations', 'domain'])
def test_backend_packages_are_importable(package):
    import importlib
    importlib.import_module(f'backend.{package}')
