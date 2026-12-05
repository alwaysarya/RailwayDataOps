"""Unit tests for the WSL execution adapter and its configuration.

These tests never require WSL. They verify argument-array safety, timeout and
error handling, path translation, and that the shipped defaults use Linux paths.
"""
import subprocess
from types import SimpleNamespace

import pytest

from backend.core.config import BaseConfig
from backend.core.settings import clear_cache, load_config_file
from backend.integrations.hadoop import wsl_adapter


# ---------------------------------------------------------------------------
# Path translation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('windows, expected', [
    (r'C:\Users\user\Desktop\data.csv', '/mnt/c/Users/user/Desktop/data.csv'),
    ('D:/work/input.csv', '/mnt/d/work/input.csv'),
    ('/home/ubuntu/bigdata', '/home/ubuntu/bigdata'),
    ('', ''),
])
def test_windows_to_wsl_path(windows, expected):
    assert wsl_adapter.windows_to_wsl_path(windows) == expected


@pytest.mark.parametrize('linux, expected', [
    ('/mnt/c/Users/user/data.csv', r'C:\Users\user\data.csv'),
    ('/mnt/d', 'D:\\'),
    ('/home/ubuntu/bigdata', '/home/ubuntu/bigdata'),
    ('', ''),
])
def test_wsl_to_windows_path(linux, expected):
    assert wsl_adapter.wsl_to_windows_path(linux) == expected


def test_windows_path_translation_is_idempotent():
    once = wsl_adapter.windows_to_wsl_path(r'C:\tmp\file.csv')
    assert wsl_adapter.windows_to_wsl_path(once) == once


# ---------------------------------------------------------------------------
# Subprocess safety / diagnostics
# ---------------------------------------------------------------------------

def _fake_platform(monkeypatch):
    monkeypatch.setattr(wsl_adapter, 'is_windows', lambda: True)
    monkeypatch.setattr(wsl_adapter, 'wsl_executable', lambda: r'C:\Windows\system32\wsl.exe')


def test_run_wsl_uses_argument_array_and_timeout(monkeypatch):
    _fake_platform(monkeypatch)
    captured = {}

    def fake_run(cmd, **kwargs):
        captured['cmd'] = cmd
        captured['kwargs'] = kwargs
        return SimpleNamespace(returncode=0, stdout='ok\n', stderr='')

    monkeypatch.setattr(wsl_adapter.subprocess, 'run', fake_run)

    result = wsl_adapter.run_wsl(['hadoop', 'version'], timeout=7,
                                 overrides={'RAILGUARD_TEST': '1'})

    assert result['ok'] is True
    assert result['stdout'] == 'ok'
    assert isinstance(captured['cmd'], list)
    assert captured['cmd'][0].endswith('wsl.exe')
    assert captured['cmd'][-2:] == ['hadoop', 'version']
    assert 'RAILGUARD_TEST=1' in captured['cmd']
    assert captured['kwargs']['timeout'] == 7
    assert captured['kwargs'].get('shell') is not True


def test_run_wsl_timeout_returns_diagnostics(monkeypatch):
    _fake_platform(monkeypatch)

    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs.get('timeout'))

    monkeypatch.setattr(wsl_adapter.subprocess, 'run', fake_run)
    result = wsl_adapter.run_wsl(['hadoop', 'version'], timeout=3)

    assert result['ok'] is False
    assert 'timed out' in result['stderr'].lower()


def test_run_wsl_missing_executable_is_reported(monkeypatch):
    monkeypatch.setattr(wsl_adapter, 'is_windows', lambda: True)
    monkeypatch.setattr(wsl_adapter, 'wsl_executable', lambda: None)

    result = wsl_adapter.run_wsl(['true'])
    assert result['ok'] is False
    assert 'wsl' in result['stderr'].lower()


def test_run_wsl_refuses_non_windows_host(monkeypatch):
    monkeypatch.setattr(wsl_adapter, 'is_windows', lambda: False)
    result = wsl_adapter.run_wsl(['true'])
    assert result['ok'] is False
    assert 'windows' in result['stderr'].lower()


def test_environment_diagnostics_reports_missing_paths(monkeypatch):
    _fake_platform(monkeypatch)
    monkeypatch.setattr(wsl_adapter, 'wsl_available', lambda force=False: True)
    monkeypatch.setattr(wsl_adapter, 'linux_file_exists', lambda path: path.endswith('hadoop-3.5.0'))
    monkeypatch.setattr(BaseConfig, 'WSL_HADOOP_HOME', '/home/ubuntu/bigdata/hadoop-3.5.0')
    monkeypatch.setattr(BaseConfig, 'WSL_JAVA_HOME', '/usr/lib/jvm/java-17-openjdk-amd64')
    monkeypatch.setattr(BaseConfig, 'WSL_HADOOP_CONF_DIR',
                        '/home/ubuntu/bigdata/hadoop-3.5.0/etc/hadoop')

    diagnostics = wsl_adapter.environment_diagnostics()

    assert diagnostics['available'] is True
    assert diagnostics['hadoop_home_exists'] is True
    assert diagnostics['java_home_exists'] is False
    assert diagnostics['conf_dir_exists'] is False
    assert diagnostics['warnings'] == []


# ---------------------------------------------------------------------------
# Shipped configuration
# ---------------------------------------------------------------------------

def test_hadoop_yaml_uses_linux_wsl_paths():
    clear_cache()
    defaults = load_config_file('hadoop.yaml')
    clear_cache()

    assert defaults['execution_mode'] == 'wsl'
    assert defaults['wsl_hadoop_home'].startswith('/home/')
    assert defaults['wsl_java_home'].startswith('/usr/lib/jvm/')
    assert defaults['wsl_hadoop_conf_dir'].startswith(defaults['wsl_hadoop_home'])
    for key in ('wsl_hadoop_home', 'wsl_java_home', 'wsl_hadoop_conf_dir'):
        assert '\\' not in defaults[key]
        assert not (len(defaults[key]) > 1 and defaults[key][1] == ':')


def test_configured_wsl_paths_do_not_contain_windows_drives():
    assert BaseConfig.wsl_path_warnings() == []


def test_effective_mode_is_valid():
    assert BaseConfig.effective_execution_mode() in ('wsl', 'native')
