#!/usr/bin/env python3
"""Validate a Trivy JSON image report against release thresholds.

The report is never printed. Only counts, package IDs and CVE IDs are summarized.
A threshold is configurable by environment or CLI; default release policy blocks
CRITICAL and HIGH findings. MEDIUM/LOW/UNKNOWN remain visible but advisory.
"""
import argparse
import json
import os
import sys
from collections import Counter


def threshold_counts(report):
    counts = Counter()
    findings = []
    for result in report.get("Results", []) or []:
        target = result.get("Target") or ""
        for vulnerability in result.get("Vulnerabilities", []) or []:
            severity = str(vulnerability.get("Severity") or "UNKNOWN").upper()
            counts[severity] += 1
            findings.append((severity, vulnerability.get("VulnerabilityID", ""),
                             vulnerability.get("PkgName", ""), target))
    return counts, findings


def main(argv=None):
    parser = argparse.ArgumentParser(description="Enforce a Trivy JSON release threshold")
    parser.add_argument("report", help="Trivy JSON report")
    parser.add_argument("--critical", type=int,
                        default=int(os.environ.get("TRIVY_MAX_CRITICAL", "0")))
    parser.add_argument("--high", type=int,
                        default=int(os.environ.get("TRIVY_MAX_HIGH", "0")))
    args = parser.parse_args(argv)

    with open(args.report, "r", encoding="utf-8") as handle:
        report = json.load(handle)
    counts, findings = threshold_counts(report)

    print("Trivy release thresholds:")
    print("  CRITICAL<=%d HIGH<=%d" % (args.critical, args.high))
    print("  CRITICAL=%d HIGH=%d MEDIUM=%d LOW=%d UNKNOWN=%d" % (
        counts["CRITICAL"], counts["HIGH"], counts["MEDIUM"],
        counts["LOW"], counts["UNKNOWN"],
    ))

    failed = False
    if counts["CRITICAL"] > args.critical:
        print("FAIL: CRITICAL findings exceed threshold", file=sys.stderr)
        failed = True
    if counts["HIGH"] > args.high:
        print("FAIL: HIGH findings exceed threshold", file=sys.stderr)
        failed = True

    if failed:
        for severity, cve, package, target in findings:
            if severity in ("CRITICAL", "HIGH"):
                print("  %s %s %s %s" % (severity, cve, package, target),
                      file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
