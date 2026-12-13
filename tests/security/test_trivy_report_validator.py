"""Tests for the CI Trivy JSON threshold gate."""
import json

from scripts.validate_trivy_report import threshold_counts, main


def test_threshold_counts_classify_without_suppressing_other_severity(tmp_path):
    report = {
        "Results": [{"Target": "image", "Vulnerabilities": [
            {"Severity": "CRITICAL", "VulnerabilityID": "CVE-1", "PkgName": "a"},
            {"Severity": "HIGH", "VulnerabilityID": "CVE-2", "PkgName": "b"},
            {"Severity": "MEDIUM", "VulnerabilityID": "CVE-3", "PkgName": "c"},
            {"Severity": "LOW", "VulnerabilityID": "CVE-4", "PkgName": "d"},
        ]}]
    }
    path = tmp_path / "trivy.json"
    path.write_text(json.dumps(report), encoding="utf-8")

    counts, findings = threshold_counts(report)
    assert counts["CRITICAL"] == 1
    assert counts["HIGH"] == 1
    assert counts["MEDIUM"] == 1
    assert counts["LOW"] == 1
    assert len(findings) == 4


def test_default_zero_threshold_rejects_critical(tmp_path, capsys):
    path = tmp_path / "trivy.json"
    path.write_text(json.dumps({"Results": [{"Target": "image", "Vulnerabilities": [
        {"Severity": "CRITICAL", "VulnerabilityID": "CVE-CRIT", "PkgName": "pkg"},
    ]}]}), encoding="utf-8")
    assert main([str(path), "--critical", "0", "--high", "0"]) == 1
    captured = capsys.readouterr()
    assert "CRITICAL=1" in captured.out
    assert "FAIL: CRITICAL findings exceed threshold" in captured.err


def test_zero_threshold_accepts_zero_findings(tmp_path):
    path = tmp_path / "trivy.json"
    path.write_text(json.dumps({"Results": [{"Target": "image", "Vulnerabilities": []}]}),
                     encoding="utf-8")
    assert main([str(path), "--critical", "0", "--high", "0"]) == 0
