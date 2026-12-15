"""Focused tests for Phase 33/35 Render/demo startup compatibility."""
import os

import pytest

from scripts.start_production import build_parser, resolve_port


def test_build_parser_accepts_demo_profile():
    parser = build_parser()
    args = parser.parse_args(['--profile', 'demo'])
    assert args.profile == 'demo'


def test_build_parser_accepts_production_and_staging():
    parser = build_parser()
    assert parser.parse_args(['--profile', 'production']).profile == 'production'
    assert parser.parse_args(['--profile', 'staging']).profile == 'staging'


def test_build_parser_rejects_unknown_profile():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(['--profile', 'nope'])


def test_resolve_port_prefers_cli_over_env(monkeypatch):
    monkeypatch.setenv('PORT', '9999')
    assert resolve_port(7777, 5000) == 7777


def test_resolve_port_uses_render_port_env_when_cli_port_omitted(monkeypatch):
    monkeypatch.setenv('PORT', '10000')
    assert resolve_port(None, 5000) == 10000


def test_resolve_port_uses_render_port_when_start_command_omits_port(monkeypatch):
    # Simulates: python scripts/start_production.py --profile demo --host 0.0.0.0
    # (no --port arg, so cli_port is None and PORT must be honored)
    parser = build_parser()
    args = parser.parse_args(['--profile', 'demo', '--host', '0.0.0.0'])
    assert args.port is None
    monkeypatch.setenv('PORT', '10000')
    assert resolve_port(args.port, 5000) == 10000


def test_resolve_port_invalid_env_falls_back(monkeypatch):
    monkeypatch.setenv('PORT', 'not-a-port')
    assert resolve_port(None, 5000) == 5000


def test_resolve_port_out_of_range_falls_back(monkeypatch):
    monkeypatch.setenv('PORT', '70000')
    assert resolve_port(None, 5000) == 5000


def test_resolve_port_empty_env_uses_server_default(monkeypatch):
    monkeypatch.setenv('PORT', '')
    assert resolve_port(None, 5055) == 5055
