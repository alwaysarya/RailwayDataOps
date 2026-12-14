"""Deterministic tests for the container CVE watch monitor.

The monitor must never claim a vulnerability is fixed. It reports upstream
tracker state only; remediation requires a rebuilt image + fresh Trivy scan.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.check_container_cve_watch import (
    WatchError,
    build_report,
    compare_versions,
    evaluate_finding,
    evaluate_manifest,
    load_manifest,
    load_tracker_data,
    main,
)


def _manifest():
    return {
        "schema_version": 1,
        "image": {"name": "railguard-phase7-backend", "digest": "sha256:deadbeef"},
        "release_gate": {"max_critical": 0, "max_high": 0},
        "tracker": {"kind": "debian-security-tracker-json", "url": "https://example.invalid/tracker.json"},
        "findings": [
            {
                "cve": "CVE-2026-0001",
                "source_package": "pkg",
                "binary_packages": ["libpkg"],
                "installed_version": "1.0-1",
                "release": "trixie",
            }
        ],
    }


def _tracker(status="open", fixed_version=None, repo_version="1.0-1", *, include_cve=True, include_pkg=True, include_release=True):
    data = {}
    if not include_pkg:
        return data
    pkg = {}
    if include_cve:
        rel = {}
        if include_release:
            rel = {
                "status": status,
                "repositories": {"trixie": repo_version},
                "urgency": "not yet assigned",
            }
            if fixed_version is not None:
                rel["fixed_version"] = fixed_version
        pkg["CVE-2026-0001"] = {"description": "d", "releases": {"trixie": rel} if include_release else {}}
    data["pkg"] = pkg
    return data


def test_open_no_fix_is_reported_as_affected_not_fixed():
    result = evaluate_finding(_manifest()["findings"][0], _tracker(status="open"))
    assert result.state == "affected_no_fix"
    assert result.fixed_version is None
    assert "not interpreted as fixed" not in result.note.lower()  # explicit affected-no-fix


def test_resolved_with_newer_fixed_version_is_rebuild_candidate_not_fixed_claim():
    result = evaluate_finding(_manifest()["findings"][0], _tracker(status="resolved", fixed_version="1.0-2"))
    assert result.state == "fix_available_for_rebuild"
    assert result.fixed_version == "1.0-2"
    assert "rebuild" in result.note.lower()
    assert "trivy" in result.note.lower()


def test_resolved_but_not_newer_than_installed_is_not_a_fix():
    result = evaluate_finding(_manifest()["findings"][0], _tracker(status="resolved", fixed_version="1.0-1"))
    assert result.state == "resolved_in_installed"
    assert result.fixed_version == "1.0-1"


def test_fixed_version_present_while_open_is_defensive_rebuild_candidate():
    # Defensive: never miss a fixed version because status lags.
    result = evaluate_finding(_manifest()["findings"][0], _tracker(status="open", fixed_version="1.0-2"))
    assert result.state == "fix_available_for_rebuild"


def test_missing_cve_is_unknown_not_fixed():
    result = evaluate_finding(_manifest()["findings"][0], _tracker(include_cve=False))
    assert result.state == "unknown"
    assert "not interpreted as fixed" in result.note


def test_missing_package_is_unknown_not_fixed():
    result = evaluate_finding(_manifest()["findings"][0], _tracker(include_pkg=False))
    assert result.state == "unknown"
    assert "not interpreted as fixed" in result.note


def test_missing_release_is_unknown_not_fixed():
    result = evaluate_finding(_manifest()["findings"][0], _tracker(include_release=False))
    assert result.state == "unknown"
    assert "not interpreted as fixed" in result.note


def test_malformed_tracker_root_fails_closed(tmp_path):
    p = tmp_path / "tracker.json"
    p.write_text("[1,2,3]", encoding="utf-8")
    with pytest.raises(WatchError, match="root must be an object"):
        load_tracker_data(url="https://example.invalid", tracker_json=p)


def test_malformed_tracker_json_fails_closed(tmp_path):
    p = tmp_path / "tracker.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(WatchError, match="malformed"):
        load_tracker_data(url="https://example.invalid", tracker_json=p)


def test_malformed_manifest_fails_closed(tmp_path):
    p = tmp_path / "manifest.json"
    p.write_text("{}", encoding="utf-8")
    with pytest.raises(WatchError, match="missing required key"):
        load_manifest(p)


def test_compare_versions_handles_debian_revisions():
    assert compare_versions("2.41.5-0+deb13u1", "2.41.5-0+deb13u2") == -1
    assert compare_versions("2.41.5-0+deb13u1", "2.41.5-0+deb13u1") == 0
    assert compare_versions("1:2.41.5-0+deb13u2", "1:2.41.5-0+deb13u1") == 1
    assert compare_versions("6.5+20250216-2", "6.5+20251213-1") == -1


def test_unrecognized_status_is_unknown_not_fixed():
    result = evaluate_finding(_manifest()["findings"][0], _tracker(status="something-new"))
    assert result.state == "unknown"
    assert "not interpreted as fixed" in result.note


def test_resolved_without_fixed_version_is_unknown():
    tracker = _tracker(status="resolved", fixed_version=None)
    # remove fixed_version key explicitly absent; helper already did
    result = evaluate_finding(_manifest()["findings"][0], tracker)
    assert result.state == "unknown"
    assert "without fixed_version" in result.note


def test_duplicate_findings_fail_closed():
    manifest = _manifest()
    manifest["findings"].append(dict(manifest["findings"][0]))
    with pytest.raises(WatchError, match="duplicate finding"):
        evaluate_manifest(manifest, _tracker())


def test_report_summary_counts_states():
    results = [
        evaluate_finding(_manifest()["findings"][0], _tracker(status="open")),
    ]
    report = build_report(_manifest(), results, tracker_source="test")
    assert report["summary"]["total"] == 1
    assert report["summary"]["affected_no_fix"] == 1
    assert report["summary"]["fix_available_for_rebuild"] == 0
    assert "does not change release-gate status" in report["notes"][0]


def test_main_offline_fixed_candidate_returns_exit_1(tmp_path):
    manifest = _manifest()
    tracker = _tracker(status="resolved", fixed_version="1.0-2")
    m = tmp_path / "m.json"
    t = tmp_path / "t.json"
    o = tmp_path / "out.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    t.write_text(json.dumps(tracker), encoding="utf-8")
    rc = main(["--manifest", str(m), "--tracker-json", str(t), "--output", str(o), "--format", "json"])
    assert rc == 1
    report = json.loads(o.read_text(encoding="utf-8"))
    assert report["summary"]["fix_available_for_rebuild"] == 1


def test_main_offline_no_fix_returns_exit_0(tmp_path, capsys):
    manifest = _manifest()
    tracker = _tracker(status="open")
    m = tmp_path / "m.json"
    t = tmp_path / "t.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    t.write_text(json.dumps(tracker), encoding="utf-8")
    rc = main(["--manifest", str(m), "--tracker-json", str(t)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "affected_no_fix=1" in out
    assert "fix_available_for_rebuild=0" in out


def test_main_missing_manifest_returns_exit_2(tmp_path, capsys):
    rc = main(["--manifest", str(tmp_path / "missing.json"), "--tracker-json", str(tmp_path / "t.json")])
    assert rc == 2
    err = capsys.readouterr().err
    assert "manifest not found" in err


def test_main_network_failure_returns_exit_2(monkeypatch, tmp_path, capsys):
    manifest = _manifest()
    m = tmp_path / "m.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")

    def boom(*args, **kwargs):
        raise OSError("no network")

    monkeypatch.setattr("scripts.check_container_cve_watch.urllib.request.urlopen", boom)
    rc = main(["--manifest", str(m)])
    assert rc == 2
    err = capsys.readouterr().err
    assert "failed to fetch tracker data" in err
    assert "no network" in err


def test_real_manifest_shape_is_valid():
    manifest_path = Path(__file__).resolve().parents[2] / "configs" / "container_vulnerability_watch.json"
    manifest = load_manifest(manifest_path)
    assert manifest["release_gate"] == {"max_critical": 0, "max_high": 0}
    assert len(manifest["findings"]) == 11
    cves = {f["cve"] for f in manifest["findings"]}
    assert cves == {
        "CVE-2026-76642", "CVE-2026-78408", "CVE-2026-78409", "CVE-2026-78410",
        "CVE-2026-54369", "CVE-2025-69720", "CVE-2026-119373", "CVE-2026-119374",
        "CVE-2026-119379", "CVE-2026-16742", "CVE-2026-9538",
    }
    # Ensure all findings have required fields.
    for finding in manifest["findings"]:
        assert finding["release"] == "trixie"
        assert finding["source_package"]
        assert finding["installed_version"]
        assert finding["binary_packages"]
