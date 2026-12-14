#!/usr/bin/env python3
"""Monitor upstream Debian security-tracker status for unresolved container CVEs.

This tool is read-only. It never edits Dockerfiles, never upgrades packages,
never suppresses Trivy findings, and never claims a CVE is fixed. A finding is
reported as "fix_available_for_rebuild" only when authoritative tracker metadata
shows a fixed version for the tracked Debian release that is newer than the
installed version recorded in the manifest. Even then, operators must rebuild
from a refreshed base image, regenerate SBOMs, and run a fresh Trivy scan of the
exact successor image before changing release-gate status.

Exit codes:
  0 - report generated; no fixed-version candidate detected
  1 - one or more findings have a fixed version candidate (rebuild+rescan needed)
  2 - usage/input/network/parse error (fail closed; no status interpreted as fixed)
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "configs" / "container_vulnerability_watch.json"


class WatchError(RuntimeError):
    """Raised for missing/invalid/unreachable monitoring data."""


@dataclass(frozen=True)
class FindingResult:
    cve: str
    source_package: str
    release: str
    installed_version: str
    tracker_status: str
    fixed_version: str | None
    repository_version: str | None
    urgency: str | None
    state: str
    note: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "cve": self.cve,
            "source_package": self.source_package,
            "release": self.release,
            "installed_version": self.installed_version,
            "tracker_status": self.tracker_status,
            "fixed_version": self.fixed_version,
            "repository_version": self.repository_version,
            "urgency": self.urgency,
            "state": self.state,
            "note": self.note,
        }


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise WatchError(f"manifest not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise WatchError(f"manifest is not valid JSON: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise WatchError("manifest root must be an object")
    for key in ("tracker", "findings", "image", "release_gate"):
        if key not in data:
            raise WatchError(f"manifest missing required key: {key}")
    if not isinstance(data.get("findings"), list) or not data["findings"]:
        raise WatchError("manifest findings must be a non-empty list")
    return data


def load_tracker_data(*, url: str, tracker_json: Path | None = None, timeout: int = 60) -> dict[str, Any]:
    if tracker_json is not None:
        try:
            raw = tracker_json.read_bytes()
        except OSError as exc:
            raise WatchError(f"cannot read tracker JSON: {tracker_json}: {exc}") from exc
        source = str(tracker_json)
    else:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "railguard-cve-watch/1.0", "Accept-Encoding": "gzip"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - fixed https URL from manifest/CLI
                raw = resp.read()
                encoding = (resp.headers.get("Content-Encoding") or "").lower()
        except Exception as exc:  # noqa: BLE001 - surface as fail-closed watch error
            raise WatchError(f"failed to fetch tracker data: {exc}") from exc
        if encoding == "gzip":
            import gzip

            raw = gzip.decompress(raw)
        source = url
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise WatchError(f"tracker JSON is malformed: {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise WatchError("tracker JSON root must be an object")
    return data


def _version_key(version: str) -> tuple[Any, ...]:
    """Conservative fallback key when dpkg comparison is unavailable."""
    parts: list[Any] = []
    token_chars: list[str] = []
    token_is_digit: bool | None = None
    for ch in version:
        is_digit = ch.isdigit()
        if token_is_digit is None:
            token_is_digit = is_digit
        if is_digit != token_is_digit:
            token = "".join(token_chars)
            parts.append(("n", int(token)) if token_is_digit else ("s", token))
            token_chars = []
            token_is_digit = is_digit
        token_chars.append(ch)
    if token_chars:
        token = "".join(token_chars)
        parts.append(("n", int(token)) if token_is_digit else ("s", token))
    return tuple(parts)


def compare_versions(left: str, right: str) -> int:
    """Compare Debian versions: -1 if left<right, 0 equal, 1 if left>right."""
    if left == right:
        return 0
    try:
        import apt_pkg  # type: ignore

        apt_pkg.init_system()
        cmp = apt_pkg.version_compare(left, right)
        return 0 if cmp == 0 else (1 if cmp > 0 else -1)
    except Exception:  # nosec B110 - fallback to dpkg/subprocess comparison
        apt_pkg = None  # noqa: F841 - explicit fallback marker
    try:
        import shutil
        import subprocess  # nosec B404

        dpkg = shutil.which("dpkg")
        if dpkg:
            for op, result in (("gt", 1), ("lt", -1), ("eq", 0)):
                proc = subprocess.run(  # nosec B603 - fixed argv, no shell
                    [dpkg, "--compare-versions", left, op, right],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode == 0:
                    return result
    except Exception:  # nosec B110 - fallback to pure-Python key comparison
        dpkg = None  # noqa: F841 - explicit fallback marker
    lk, rk = _version_key(left), _version_key(right)
    if lk == rk:
        raise WatchError(f"cannot compare Debian versions safely: {left!r} vs {right!r}")
    return -1 if lk < rk else 1


def evaluate_finding(finding: dict[str, Any], tracker: dict[str, Any]) -> FindingResult:
    for key in ("cve", "source_package", "installed_version", "release"):
        value = finding.get(key)
        if not isinstance(value, str) or not value.strip():
            raise WatchError(f"finding missing/invalid {key}: {finding!r}")
    cve = finding["cve"].strip()
    pkg = finding["source_package"].strip()
    release = finding["release"].strip()
    installed = finding["installed_version"].strip()

    pkg_entry = tracker.get(pkg)
    if pkg_entry is None:
        return FindingResult(cve, pkg, release, installed, "missing", None, None, None,  # nosec B106
                             "unknown", "source package missing from tracker data; not interpreted as fixed")
    if not isinstance(pkg_entry, dict):
        raise WatchError(f"tracker package entry malformed for {pkg}")
    cve_entry = pkg_entry.get(cve)
    if cve_entry is None:
        return FindingResult(cve, pkg, release, installed, "missing", None, None, None,  # nosec B106
                             "unknown", "CVE missing from tracker package entry; not interpreted as fixed")
    if not isinstance(cve_entry, dict):
        raise WatchError(f"tracker CVE entry malformed for {pkg}/{cve}")

    releases = cve_entry.get("releases")
    if not isinstance(releases, dict):
        return FindingResult(cve, pkg, release, installed, "missing", None, None, None,  # nosec B106
                             "unknown", "tracker releases map missing/malformed; not interpreted as fixed")
    rel = releases.get(release)
    if not isinstance(rel, dict):
        return FindingResult(cve, pkg, release, installed, "missing", None, None, None,  # nosec B106
                             "unknown", f"release {release!r} missing from tracker entry; not interpreted as fixed")

    status = str(rel.get("status") or "unknown")  # nosec B105 - status label, not a password
    fixed_version = rel.get("fixed_version")
    if fixed_version is not None:
        fixed_version = str(fixed_version)
    repositories = rel.get("repositories") if isinstance(rel.get("repositories"), dict) else {}
    repo_version = repositories.get(release)
    if repo_version is not None:
        repo_version = str(repo_version)
    urgency = rel.get("urgency")
    if urgency is not None:
        urgency = str(urgency)

    if status == "resolved":
        if fixed_version:
            cmp_fixed = compare_versions(installed, fixed_version)
            if cmp_fixed < 0:
                return FindingResult(cve, pkg, release, installed, status, fixed_version, repo_version, urgency,
                                     "fix_available_for_rebuild",
                                     "tracker marks resolved with fixed_version newer than installed; rebuild+fresh Trivy required")
            return FindingResult(cve, pkg, release, installed, status, fixed_version, repo_version, urgency,
                                 "resolved_in_installed",
                                 "fixed_version is not newer than installed; verify with fresh image scan")
        return FindingResult(cve, pkg, release, installed, status, None, repo_version, urgency,
                             "unknown", "resolved status without fixed_version; not interpreted as fixed")

    if status in {"open", "undetermined"}:
        # Defensive: some trackers may carry fixed_version even before status flips.
        if fixed_version:
            cmp_fixed = compare_versions(installed, fixed_version)
            if cmp_fixed < 0:
                return FindingResult(cve, pkg, release, installed, status, fixed_version, repo_version, urgency,
                                     "fix_available_for_rebuild",
                                     "fixed_version present and newer than installed; rebuild+fresh Trivy required")
        return FindingResult(cve, pkg, release, installed, status, fixed_version, repo_version, urgency,
                             "affected_no_fix", "tracker reports no fixed version for installed release")

    return FindingResult(cve, pkg, release, installed, status, fixed_version, repo_version, urgency,
                         "unknown", f"unrecognized tracker status {status!r}; not interpreted as fixed")


def evaluate_manifest(manifest: dict[str, Any], tracker: dict[str, Any]) -> list[FindingResult]:
    findings = manifest.get("findings")
    if not isinstance(findings, list) or not findings:
        raise WatchError("manifest findings must be a non-empty list")
    results: list[FindingResult] = []
    seen: set[tuple[str, str]] = set()
    for finding in findings:
        if not isinstance(finding, dict):
            raise WatchError("each finding must be an object")
        key = (str(finding.get("cve")), str(finding.get("source_package")))
        if key in seen:
            raise WatchError(f"duplicate finding in manifest: {key[0]} / {key[1]}")
        seen.add(key)
        results.append(evaluate_finding(finding, tracker))
    return results


def build_report(manifest: dict[str, Any], results: list[FindingResult], *, tracker_source: str) -> dict[str, Any]:
    summary = {
        "total": len(results),
        "fix_available_for_rebuild": sum(r.state == "fix_available_for_rebuild" for r in results),
        "affected_no_fix": sum(r.state == "affected_no_fix" for r in results),
        "unknown": sum(r.state == "unknown" for r in results),
        "resolved_in_installed": sum(r.state == "resolved_in_installed" for r in results),
    }
    return {
        "schema_version": 1,
        "image": manifest.get("image"),
        "release_gate": manifest.get("release_gate"),
        "tracker_source": tracker_source,
        "summary": summary,
        "results": [r.as_dict() for r in results],
        "notes": [
            "This report is advisory monitoring only. It does not change release-gate status.",
            "No CVE is considered remediated until a rebuilt successor image is scanned by Trivy and passes 0 CRITICAL / 0 HIGH.",
        ],
    }


def _print_human(report: dict[str, Any]) -> None:
    summary = report["summary"]
    image = report.get("image") or {}
    print("RailGuard container CVE watch")
    print(f"Image: {image.get('name')}@{image.get('digest')}")
    print(f"Tracker source: {report['tracker_source']}")
    print(
        "Summary: "
        f"total={summary['total']} "
        f"fix_available_for_rebuild={summary['fix_available_for_rebuild']} "
        f"affected_no_fix={summary['affected_no_fix']} "
        f"unknown={summary['unknown']} "
        f"resolved_in_installed={summary['resolved_in_installed']}"
    )
    for item in report["results"]:
        fixed = item["fixed_version"] or "-"
        repo = item["repository_version"] or "-"
        print(
            f"- {item['cve']} {item['source_package']} installed={item['installed_version']} "
            f"tracker={item['tracker_status']} fixed={fixed} repo={repo} state={item['state']}"
        )
        print(f"  note: {item['note']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monitor upstream Debian CVE status for the frozen RailGuard image.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="Path to watch manifest JSON")
    parser.add_argument("--tracker-json", help="Local Debian tracker JSON file (deterministic/offline mode)")
    parser.add_argument("--url", help="Override tracker URL (defaults to manifest tracker.url)")
    parser.add_argument("--output", help="Write JSON report to this path")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--timeout", type=int, default=60, help="HTTP timeout seconds for live tracker fetch")
    args = parser.parse_args(argv)

    try:
        manifest = load_manifest(Path(args.manifest))
        tracker_url = args.url or manifest.get("tracker", {}).get("url")
        if not isinstance(tracker_url, str) or not tracker_url.strip():
            raise WatchError("tracker URL missing")
        tracker_json = Path(args.tracker_json) if args.tracker_json else None
        tracker = load_tracker_data(url=tracker_url, tracker_json=tracker_json, timeout=args.timeout)
        results = evaluate_manifest(manifest, tracker)
        source = str(tracker_json) if tracker_json else tracker_url
        report = build_report(manifest, results, tracker_source=source)
    except WatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    payload = json.dumps(report, indent=2)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    if args.format == "json":
        print(payload)
    else:
        _print_human(report)

    return 1 if report["summary"]["fix_available_for_rebuild"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
