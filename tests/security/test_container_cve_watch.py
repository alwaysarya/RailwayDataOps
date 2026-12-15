"""Deterministic tests for the container CVE watch monitor.

The monitor must never claim a vulnerability is fixed. It reports upstream
tracker state only; remediation requires a rebuilt image + fresh Trivy scan.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.check_container_cve_watch import (
    ELIGIBILITY_BLOCKED,
    ELIGIBILITY_READY,
    ELIGIBILITY_UNKNOWN,
    WatchError,
    build_report,
    compare_versions,
    evaluate_base_image_watch,
    evaluate_finding,
    evaluate_manifest,
    evaluate_rebuild_eligibility,
    load_manifest,
    load_tracker_data,
    main,
)


def _manifest():
    return {
        "schema_version": 2,
        "image": {"name": "railguard-phase7-backend", "digest": "sha256:deadbeef"},
        "release_gate": {"max_critical": 0, "max_high": 0},
        "tracker": {"kind": "debian-security-tracker-json", "url": "https://example.invalid/tracker.json"},
        "base_image_watch": {
            "repository": "library/python",
            "tag": "3.12-slim-trixie",
            "pinned_digest": "sha256:" + "1" * 64,
            "os": "linux",
            "architecture": "amd64",
            "python_major_minor": "3.12",
            "dockerfile_path": "Dockerfile",
            "registry": {
                "auth_url": "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/python:pull",
                "manifest_url": "https://registry-1.docker.io/v2/library/python/manifests/3.12-slim-trixie",
                "accept": "application/vnd.oci.image.index.v1+json",
            },
        },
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


def _base_metadata(digest=None, arch="amd64", os_name="linux"):
    return {
        "schemaVersion": 2,
        "manifests": [
            {
                "digest": digest or ("sha256:" + "1" * 64),
                "platform": {"architecture": arch, "os": os_name},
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
    rc = main(["--manifest", str(m), "--skip-base-image-check"])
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
    watch = manifest["base_image_watch"]
    assert watch["tag"] == "3.12-slim-trixie"
    assert watch["architecture"] == "amd64"
    assert watch["os"] == "linux"
    assert watch["python_major_minor"] == "3.12"
    assert watch["pinned_digest"].startswith("sha256:")


def test_base_image_digest_unchanged_is_not_eligible(tmp_path):
    manifest = _manifest()
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    base = evaluate_base_image_watch(manifest, metadata=_base_metadata(digest="sha256:" + "1" * 64), dockerfile_path=dockerfile)
    assert base["state"] == "unchanged"
    assert base["changed"] is False
    results = evaluate_manifest(manifest, _tracker(status="open"))
    eligibility = evaluate_rebuild_eligibility(results, base)
    assert eligibility["state"] == ELIGIBILITY_BLOCKED
    assert eligibility["rebuild_eligible"] is False


def test_new_base_image_digest_without_cve_fixes_is_not_eligible(tmp_path):
    manifest = _manifest()
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    base = evaluate_base_image_watch(manifest, metadata=_base_metadata(digest="sha256:" + "2" * 64), dockerfile_path=dockerfile)
    assert base["state"] == "digest_changed"
    assert base["changed"] is True
    assert "NOT proof" in base["note"]
    # CVEs still open => blocked
    results = evaluate_manifest(manifest, _tracker(status="open"))
    eligibility = evaluate_rebuild_eligibility(results, base)
    assert eligibility["state"] == ELIGIBILITY_BLOCKED
    assert eligibility["rebuild_eligible"] is False
    assert "CVE-2026-0001" in eligibility["blocking_cves"]


def test_all_cves_fixed_and_compatible_changed_digest_is_eligible(tmp_path):
    manifest = _manifest()
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    base = evaluate_base_image_watch(manifest, metadata=_base_metadata(digest="sha256:" + "2" * 64), dockerfile_path=dockerfile)
    results = evaluate_manifest(manifest, _tracker(status="resolved", fixed_version="1.0-2"))
    eligibility = evaluate_rebuild_eligibility(results, base)
    assert eligibility["state"] == ELIGIBILITY_READY
    assert eligibility["rebuild_eligible"] is True
    assert eligibility["blocking_cves"] == []


def test_all_cves_fixed_but_digest_unchanged_is_not_eligible(tmp_path):
    manifest = _manifest()
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    base = evaluate_base_image_watch(manifest, metadata=_base_metadata(digest="sha256:" + "1" * 64), dockerfile_path=dockerfile)
    results = evaluate_manifest(manifest, _tracker(status="resolved", fixed_version="1.0-2"))
    eligibility = evaluate_rebuild_eligibility(results, base)
    assert eligibility["state"] == ELIGIBILITY_BLOCKED
    assert eligibility["rebuild_eligible"] is False


def test_unknown_architecture_fails_closed(tmp_path):
    manifest = _manifest()
    manifest["base_image_watch"]["architecture"] = "riscv64"
    from scripts.check_container_cve_watch import _validate_base_image_watch
    with pytest.raises(WatchError, match="architecture"):
        _validate_base_image_watch(manifest)
    m = tmp_path / "m.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(WatchError, match="architecture"):
        load_manifest(m)


def test_unsupported_python_version_fails_closed():
    manifest = _manifest()
    manifest["base_image_watch"]["python_major_minor"] = "2.7"
    from scripts.check_container_cve_watch import _validate_base_image_watch
    with pytest.raises(WatchError, match="python_major_minor"):
        _validate_base_image_watch(manifest)


def test_invalid_base_image_metadata_is_unknown(tmp_path):
    manifest = _manifest()
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    base = evaluate_base_image_watch(manifest, metadata={"unexpected": []}, dockerfile_path=dockerfile)
    assert base["state"] == "unknown"
    assert base["compatible"] is False


def test_mismatched_dockerfile_digest_is_unknown(tmp_path):
    manifest = _manifest()
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "9" * 64 + "\n", encoding="utf-8")
    base = evaluate_base_image_watch(manifest, metadata=_base_metadata(digest="sha256:" + "2" * 64), dockerfile_path=dockerfile)
    assert base["state"] == "unknown"
    assert "does not match Dockerfile" in base["note"]


def test_missing_base_image_metadata_marks_unknown_eligibility():
    results = [evaluate_finding(_manifest()["findings"][0], _tracker(status="resolved", fixed_version="1.0-2"))]
    eligibility = evaluate_rebuild_eligibility(results, None)
    assert eligibility["state"] == ELIGIBILITY_UNKNOWN
    assert eligibility["rebuild_eligible"] is False


def test_missing_cve_data_makes_eligibility_fail_closed(tmp_path):
    manifest = _manifest()
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    base = evaluate_base_image_watch(manifest, metadata=_base_metadata(digest="sha256:" + "2" * 64), dockerfile_path=dockerfile)
    results = [evaluate_finding(_manifest()["findings"][0], _tracker(include_cve=False))]
    eligibility = evaluate_rebuild_eligibility(results, base)
    assert eligibility["state"] == ELIGIBILITY_UNKNOWN
    assert "CVE-2026-0001" in eligibility["blocking_cves"]


def test_main_eligibility_blocked_no_upstream_fix(tmp_path):
    manifest = _manifest()
    tracker = _tracker(status="open")
    base_meta = _base_metadata(digest="sha256:" + "2" * 64)
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    m = tmp_path / "m.json"; t = tmp_path / "t.json"; b = tmp_path / "b.json"; o = tmp_path / "out.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    t.write_text(json.dumps(tracker), encoding="utf-8")
    b.write_text(json.dumps(base_meta), encoding="utf-8")
    rc = main(["--manifest", str(m), "--tracker-json", str(t), "--base-image-metadata", str(b), "--dockerfile", str(dockerfile), "--output", str(o), "--format", "json"])
    assert rc == 0
    report = json.loads(o.read_text(encoding="utf-8"))
    assert report["eligibility"]["state"] == ELIGIBILITY_BLOCKED
    assert report["eligibility"]["rebuild_eligible"] is False
    assert report["base_image"]["changed"] is True
    assert report["base_image"]["state"] == "digest_changed"


def test_main_eligibility_ready_only_when_fixed_and_compatible_digest_changed(tmp_path):
    manifest = _manifest()
    tracker = _tracker(status="resolved", fixed_version="1.0-2")
    base_meta = _base_metadata(digest="sha256:" + "2" * 64)
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    m = tmp_path / "m.json"; t = tmp_path / "t.json"; b = tmp_path / "b.json"; o = tmp_path / "out.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    t.write_text(json.dumps(tracker), encoding="utf-8")
    b.write_text(json.dumps(base_meta), encoding="utf-8")
    rc = main(["--manifest", str(m), "--tracker-json", str(t), "--base-image-metadata", str(b), "--dockerfile", str(dockerfile), "--output", str(o), "--format", "json"])
    assert rc == 1
    report = json.loads(o.read_text(encoding="utf-8"))
    assert report["eligibility"]["state"] == ELIGIBILITY_READY
    assert report["eligibility"]["rebuild_eligible"] is True


def test_main_unknown_fail_closed_when_base_metadata_missing_offline(tmp_path, capsys):
    manifest = _manifest()
    tracker = _tracker(status="resolved", fixed_version="1.0-2")
    m = tmp_path / "m.json"; t = tmp_path / "t.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    t.write_text(json.dumps(tracker), encoding="utf-8")
    rc = main(["--manifest", str(m), "--tracker-json", str(t), "--format", "json"])
    # CVE has fix candidate => exit 1 preserved; eligibility is unknown fail closed
    assert rc == 1
    out = capsys.readouterr().out
    report = json.loads(out)
    assert report["eligibility"]["state"] == ELIGIBILITY_UNKNOWN
    assert report["eligibility"]["rebuild_eligible"] is False
    assert report["base_image"]["state"] == "unknown"


def test_main_invalid_base_metadata_fails_closed_as_unknown_eligibility(tmp_path):
    manifest = _manifest()
    tracker = _tracker(status="open")
    m = tmp_path / "m.json"; t = tmp_path / "t.json"; b = tmp_path / "b.json"; o = tmp_path / "out.json"
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text("ARG PYTHON_VERSION=python:3.12-slim-trixie@sha256:" + "1" * 64 + "\n", encoding="utf-8")
    m.write_text(json.dumps(manifest), encoding="utf-8")
    t.write_text(json.dumps(tracker), encoding="utf-8")
    b.write_text("not json", encoding="utf-8")
    rc = main(["--manifest", str(m), "--tracker-json", str(t), "--base-image-metadata", str(b), "--dockerfile", str(dockerfile), "--output", str(o), "--format", "json"])
    assert rc == 0
    report = json.loads(o.read_text(encoding="utf-8"))
    # CVEs are still affected (known no fix) => blocked. Base-image metadata is also invalid/unknown.
    # The overall rebuild decision is still fail-closed (not eligible); base image is marked unknown.
    assert report["eligibility"]["state"] == ELIGIBILITY_BLOCKED
    assert report["eligibility"]["rebuild_eligible"] is False
    assert report["base_image"]["state"] == "unknown"
    assert "base-image metadata unavailable" in report["base_image"]["note"]


def test_main_skip_base_image_check_preserves_phase13_style_report(tmp_path):
    manifest = _manifest()
    tracker = _tracker(status="open")
    m = tmp_path / "m.json"; t = tmp_path / "t.json"; o = tmp_path / "out.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    t.write_text(json.dumps(tracker), encoding="utf-8")
    rc = main(["--manifest", str(m), "--tracker-json", str(t), "--skip-base-image-check", "--output", str(o), "--format", "json"])
    assert rc == 0
    report = json.loads(o.read_text(encoding="utf-8"))
    assert report["summary"]["affected_no_fix"] == 1
    assert report["base_image"] is None
    # CVE-only mode: eligibility is based on CVE evidence (blocked/no fix), not a false "unknown".
    assert report["eligibility"]["state"] == ELIGIBILITY_BLOCKED
    assert report["eligibility"]["rebuild_eligible"] is False


def test_main_tracker_network_failure_still_exit_2(monkeypatch, tmp_path, capsys):
    manifest = _manifest()
    m = tmp_path / "m.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")

    def boom(*args, **kwargs):
        raise OSError("no network")

    monkeypatch.setattr("scripts.check_container_cve_watch.urllib.request.urlopen", boom)
    rc = main(["--manifest", str(m), "--skip-base-image-check"])
    assert rc == 2
    err = capsys.readouterr().err
    assert "failed to fetch tracker data" in err

def test_workflow_is_read_only_scheduled_and_manual():
    workflow_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "container-cve-watch.yml"
    import yaml

    data = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    # PyYAML may parse top-level 'on' as boolean True under YAML 1.1 rules.
    triggers = data.get("on") or data.get(True) or {}
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers
    cron = triggers["schedule"][0]["cron"]
    assert isinstance(cron, str) and cron.strip()

    assert data.get("permissions") == {"contents": "read"}

    text = workflow_path.read_text(encoding="utf-8").lower()
    forbidden = [
        "docker build",
        "docker push",
        "pip install",
        "apt-get",
        "trivy",
        "git commit",
        "git push",
        "deploy",
        "kubectl",
        "terraform",
    ]
    for token in forbidden:
        assert token not in text, token
