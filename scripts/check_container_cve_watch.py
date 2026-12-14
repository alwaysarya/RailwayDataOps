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
DEFAULT_DOCKERFILE = ROOT / "Dockerfile"

ELIGIBILITY_BLOCKED = "BLOCKED_NO_UPSTREAM_FIX"
ELIGIBILITY_READY = "ELIGIBLE_FOR_CANDIDATE_REBUILD"
ELIGIBILITY_UNKNOWN = "UNKNOWN_FAIL_CLOSED"
ELIGIBILITY_STATES = {ELIGIBILITY_BLOCKED, ELIGIBILITY_READY, ELIGIBILITY_UNKNOWN}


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


@dataclass(frozen=True)
class BaseImageResult:
    repository: str
    tag: str
    pinned_digest: str
    observed_digest: str | None
    architecture: str | None
    os_name: str | None
    python_major_minor: str | None
    compatible: bool
    changed: bool
    state: str
    note: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "repository": self.repository,
            "tag": self.tag,
            "pinned_digest": self.pinned_digest,
            "observed_digest": self.observed_digest,
            "architecture": self.architecture,
            "os": self.os_name,
            "python_major_minor": self.python_major_minor,
            "compatible": self.compatible,
            "changed": self.changed,
            "state": self.state,
            "note": self.note,
        }


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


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
    findings = data.get("findings")
    if not isinstance(findings, list) or not findings:
        raise WatchError("manifest findings must be a non-empty list")
    _validate_base_image_watch(data)
    return data


def _validate_base_image_watch(manifest: dict[str, Any]) -> dict[str, Any] | None:
    watch = manifest.get("base_image_watch")
    if watch is None:
        return None
    if not isinstance(watch, dict):
        raise WatchError("base_image_watch must be an object")
    required = ("repository", "tag", "pinned_digest", "os", "architecture", "python_major_minor")
    for key in required:
        if not _is_nonempty_str(watch.get(key)):
            raise WatchError(f"base_image_watch missing/invalid {key}")
    pinned = watch["pinned_digest"].strip()
    if not pinned.startswith("sha256:") or len(pinned) < 71:
        raise WatchError("base_image_watch.pinned_digest must be a sha256 digest")
    arch = watch["architecture"].strip().lower()
    if arch not in {"amd64", "arm64"}:
        # fail closed for unknown/unsupported arch in this project context
        raise WatchError(f"base_image_watch.architecture unsupported/unknown: {watch.get('architecture')!r}")
    os_name = watch["os"].strip().lower()
    if os_name != "linux":
        raise WatchError(f"base_image_watch.os unsupported/unknown: {watch.get('os')!r}")
    py = watch["python_major_minor"].strip()
    if not py.startswith("3."):
        raise WatchError("base_image_watch.python_major_minor must be a supported Python 3.x value")
    registry = watch.get("registry")
    if registry is not None:
        if not isinstance(registry, dict):
            raise WatchError("base_image_watch.registry must be an object")
        for key in ("auth_url", "manifest_url", "accept"):
            if not _is_nonempty_str(registry.get(key)):
                raise WatchError(f"base_image_watch.registry missing/invalid {key}")
        for key in ("auth_url", "manifest_url"):
            if not str(registry[key]).startswith("https://"):
                raise WatchError(f"base_image_watch.registry.{key} must use https")
    return watch


def _read_json_bytes(raw: bytes, *, source: str, gzip_encoded: bool = False) -> dict[str, Any]:
    if gzip_encoded:
        import gzip

        raw = gzip.decompress(raw)
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise WatchError(f"JSON is malformed: {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise WatchError(f"JSON root must be an object: {source}")
    return data


def load_tracker_data(*, url: str, tracker_json: Path | None = None, timeout: int = 60) -> dict[str, Any]:
    if tracker_json is not None:
        try:
            raw = tracker_json.read_bytes()
        except OSError as exc:
            raise WatchError(f"cannot read tracker JSON: {tracker_json}: {exc}") from exc
        source = str(tracker_json)
        return _read_json_bytes(raw, source=source)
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
    return _read_json_bytes(raw, source=url, gzip_encoded=(encoding == "gzip"))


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


def _dockerfile_pinned_digest(dockerfile_path: Path) -> str | None:
    try:
        text = dockerfile_path.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("ARG PYTHON_VERSION=") and "@sha256:" in line:
            return line.split("@", 1)[1].strip()
    return None


def _load_base_image_metadata(*, watch: dict[str, Any], metadata_file: Path | None, timeout: int) -> dict[str, Any]:
    if metadata_file is not None:
        try:
            raw = metadata_file.read_bytes()
        except OSError as exc:
            raise WatchError(f"cannot read base-image metadata: {metadata_file}: {exc}") from exc
        return _read_json_bytes(raw, source=str(metadata_file))
    registry = watch.get("registry")
    if not isinstance(registry, dict):
        raise WatchError("base_image_watch.registry is required for live base-image checks")
    auth_url = str(registry["auth_url"])
    manifest_url = str(registry["manifest_url"])
    accept = str(registry["accept"])
    auth_req = urllib.request.Request(auth_url, headers={"User-Agent": "railguard-cve-watch/1.0"})
    try:
        with urllib.request.urlopen(auth_req, timeout=timeout) as resp:  # nosec B310 - fixed https URL from manifest
            auth_data = _read_json_bytes(resp.read(), source=auth_url)
    except WatchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise WatchError(f"failed to fetch registry auth token: {exc}") from exc
    token = auth_data.get("token") or auth_data.get("access_token")
    if not _is_nonempty_str(token):
        raise WatchError("registry auth response missing token")
    manifest_req = urllib.request.Request(
        manifest_url,
        headers={
            "User-Agent": "railguard-cve-watch/1.0",
            "Accept": accept,
            "Authorization": f"Bearer {token}",
        },
    )
    try:
        with urllib.request.urlopen(manifest_req, timeout=timeout) as resp:  # nosec B310 - fixed https URL from manifest
            raw = resp.read()
            encoding = (resp.headers.get("Content-Encoding") or "").lower()
    except Exception as exc:  # noqa: BLE001
        raise WatchError(f"failed to fetch base-image manifest metadata: {exc}") from exc
    return _read_json_bytes(raw, source=manifest_url, gzip_encoded=(encoding == "gzip"))


def _select_manifest_entry(metadata: dict[str, Any], *, os_name: str, architecture: str) -> dict[str, Any] | None:
    manifests = metadata.get("manifests")
    if not isinstance(manifests, list):
        return None
    for entry in manifests:
        if not isinstance(entry, dict):
            continue
        platform = entry.get("platform")
        if not isinstance(platform, dict):
            continue
        if str(platform.get("os", "")).lower() != os_name.lower():
            continue
        if str(platform.get("architecture", "")).lower() != architecture.lower():
            continue
        return entry
    return None


def evaluate_base_image_watch(manifest: dict[str, Any], *, metadata: dict[str, Any] | None = None,
                              dockerfile_path: Path | None = None) -> dict[str, Any] | None:
    watch = _validate_base_image_watch(manifest)
    if watch is None:
        return None
    repo = str(watch["repository"]).strip()
    tag = str(watch["tag"]).strip()
    pinned = str(watch["pinned_digest"]).strip()
    expected_os = str(watch["os"]).strip().lower()
    expected_arch = str(watch["architecture"]).strip().lower()
    expected_py = str(watch["python_major_minor"]).strip()
    dockerfile_path = dockerfile_path or (ROOT / str(watch.get("dockerfile_path", "Dockerfile")))
    dockerfile_digest = _dockerfile_pinned_digest(dockerfile_path)

    if dockerfile_digest and dockerfile_digest != pinned:
        return BaseImageResult(repo, tag, pinned, None, None, None, expected_py, False, False, "unknown",
                               "pinned digest in manifest does not match Dockerfile ARG PYTHON_VERSION digest").as_dict()
    if metadata is None:
        return BaseImageResult(repo, tag, pinned, None, None, None, expected_py, False, False, "unknown",
                               "base-image metadata not provided; digest drift cannot be assessed").as_dict()
    if not isinstance(metadata, dict):
        raise WatchError("base-image metadata must be an object")

    entry = _select_manifest_entry(metadata, os_name=expected_os, architecture=expected_arch)
    if entry is None:
        return BaseImageResult(repo, tag, pinned, None, expected_arch, expected_os, expected_py, False, False, "unknown",
                               "no matching manifest entry for required os/architecture; not interpreted as compatible").as_dict()
    digest = entry.get("digest")
    if not _is_nonempty_str(digest) or not str(digest).startswith("sha256:"):
        return BaseImageResult(repo, tag, pinned, None, expected_arch, expected_os, expected_py, False, False, "unknown",
                               "manifest entry missing valid digest; not interpreted as changed-safe").as_dict()
    observed = str(digest).strip()
    platform = entry.get("platform") if isinstance(entry.get("platform"), dict) else {}
    arch = str(platform.get("architecture") or expected_arch).lower()
    os_name = str(platform.get("os") or expected_os).lower()
    compatible = arch == expected_arch and os_name == expected_os and expected_py.startswith("3.12")
    if not compatible:
        return BaseImageResult(repo, tag, pinned, observed, arch, os_name, expected_py, False, observed != pinned, "unknown",
                               "base-image platform/Python compatibility is unknown or unsupported").as_dict()
    if observed == pinned:
        return BaseImageResult(repo, tag, pinned, observed, arch, os_name, expected_py, True, False, "unchanged",
                               "pinned base-image digest is unchanged for required platform").as_dict()
    return BaseImageResult(repo, tag, pinned, observed, arch, os_name, expected_py, True, True, "digest_changed",
                           "base-image digest changed for required platform; changed digest alone is NOT proof vulnerabilities are fixed").as_dict()


def evaluate_rebuild_eligibility(results: list[FindingResult], base_image: dict[str, Any] | None) -> dict[str, Any]:
    unknown_cves = [r.cve for r in results if r.state == "unknown"]
    affected = [r.cve for r in results if r.state == "affected_no_fix"]
    fix_candidates = [r.cve for r in results if r.state == "fix_available_for_rebuild"]

    if unknown_cves:
        return {
            "state": ELIGIBILITY_UNKNOWN,
            "rebuild_eligible": False,
            "reason": "one or more CVE statuses are unknown/missing/malformed; fail closed",
            "blocking_cves": affected + unknown_cves,
            "candidate_fix_cves": fix_candidates,
        }

    if affected:
        return {
            "state": ELIGIBILITY_BLOCKED,
            "rebuild_eligible": False,
            "reason": "one or more tracked CVEs remain affected with no authoritative fixed version",
            "blocking_cves": affected,
            "candidate_fix_cves": fix_candidates,
        }

    # all CVEs are either fix_available_for_rebuild or resolved_in_installed
    if base_image is None:
        return {
            "state": ELIGIBILITY_UNKNOWN,
            "rebuild_eligible": False,
            "reason": "base-image watch metadata is not configured/evaluated; cannot confirm compatible candidate base image",
            "blocking_cves": [],
            "candidate_fix_cves": fix_candidates,
        }
    if base_image.get("state") == "unknown":
        return {
            "state": ELIGIBILITY_UNKNOWN,
            "rebuild_eligible": False,
            "reason": f"base-image eligibility unknown: {base_image.get('note')}",
            "blocking_cves": [],
            "candidate_fix_cves": fix_candidates,
        }
    if base_image.get("state") != "digest_changed":
        return {
            "state": ELIGIBILITY_BLOCKED,
            "rebuild_eligible": False,
            "reason": "all tracked CVEs have candidate fixes, but base-image digest is unchanged; refresh/pin a compatible changed digest before rebuild",
            "blocking_cves": [],
            "candidate_fix_cves": fix_candidates,
        }
    if not base_image.get("compatible"):
        return {
            "state": ELIGIBILITY_UNKNOWN,
            "rebuild_eligible": False,
            "reason": "candidate base-image digest changed but compatibility is not confirmed",
            "blocking_cves": [],
            "candidate_fix_cves": fix_candidates,
        }

    return {
        "state": ELIGIBILITY_READY,
        "rebuild_eligible": True,
        "reason": "all tracked CVEs have authoritative fixed-version candidates and a compatible changed base-image digest is available; isolated rebuild verification is allowed",
        "blocking_cves": [],
        "candidate_fix_cves": fix_candidates,
    }


def build_report(manifest: dict[str, Any], results: list[FindingResult], *, tracker_source: str,
                 base_image: dict[str, Any] | None = None) -> dict[str, Any]:
    summary = {
        "total": len(results),
        "fix_available_for_rebuild": sum(r.state == "fix_available_for_rebuild" for r in results),
        "affected_no_fix": sum(r.state == "affected_no_fix" for r in results),
        "unknown": sum(r.state == "unknown" for r in results),
        "resolved_in_installed": sum(r.state == "resolved_in_installed" for r in results),
    }
    eligibility = evaluate_rebuild_eligibility(results, base_image)
    return {
        "schema_version": 2,
        "image": manifest.get("image"),
        "release_gate": manifest.get("release_gate"),
        "tracker_source": tracker_source,
        "summary": summary,
        "base_image": base_image,
        "eligibility": eligibility,
        "results": [r.as_dict() for r in results],
        "notes": [
            "This report is advisory monitoring only. It does not change release-gate status.",
            "A changed base-image digest alone is NOT proof that vulnerabilities are fixed.",
            "No CVE is considered remediated until a rebuilt successor image is scanned by Trivy and passes 0 CRITICAL / 0 HIGH.",
            "Do not build or deploy automatically. Eligible candidates require isolated rebuild + SBOM + fresh Trivy + smoke + full regression evidence.",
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
    base = report.get("base_image")
    if isinstance(base, dict):
        print(
            "Base image: "
            f"{base.get('repository')}:{base.get('tag')} "
            f"pinned={base.get('pinned_digest')} observed={base.get('observed_digest') or '-'} "
            f"state={base.get('state')} compatible={base.get('compatible')}"
        )
        print(f"  note: {base.get('note')}")
    eligibility = report.get("eligibility") or {}
    if eligibility:
        print(f"Eligibility: {eligibility.get('state')} rebuild_eligible={eligibility.get('rebuild_eligible')}")
        print(f"  reason: {eligibility.get('reason')}")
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
    parser.add_argument("--base-image-metadata", help="Local Docker/registry manifest-list JSON for deterministic base-image checks")
    parser.add_argument("--dockerfile", default=str(DEFAULT_DOCKERFILE), help="Dockerfile path used to confirm pinned base digest")
    parser.add_argument("--skip-base-image-check", action="store_true", help="Skip base-image digest/metadata evaluation (CVE-only mode)")
    parser.add_argument("--output", help="Write JSON report to this path")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--timeout", type=int, default=60, help="HTTP timeout seconds for live fetches")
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

        base_image = None
        if not args.skip_base_image_check and manifest.get("base_image_watch") is not None:
            watch = _validate_base_image_watch(manifest) or {}
            metadata = None
            base_image_error = None
            if args.base_image_metadata:
                try:
                    metadata = _load_base_image_metadata(watch=watch, metadata_file=Path(args.base_image_metadata), timeout=args.timeout)
                except WatchError as exc:
                    base_image_error = str(exc)
            elif tracker_json is None:
                # live mode: fetch live registry metadata
                try:
                    metadata = _load_base_image_metadata(watch=watch, metadata_file=None, timeout=args.timeout)
                except WatchError as exc:
                    base_image_error = str(exc)
            else:
                # offline tracker mode but no base-image metadata supplied: fail closed for eligibility only
                base_image_error = "base-image metadata not provided in offline mode"
            if base_image_error:
                base_image = BaseImageResult(
                    repository=str(watch.get("repository", "")),
                    tag=str(watch.get("tag", "")),
                    pinned_digest=str(watch.get("pinned_digest", "")),
                    observed_digest=None,
                    architecture=str(watch.get("architecture")),
                    os_name=str(watch.get("os")),
                    python_major_minor=str(watch.get("python_major_minor")),
                    compatible=False,
                    changed=False,
                    state="unknown",
                    note=f"base-image metadata unavailable: {base_image_error}",
                ).as_dict()
            else:
                base_image = evaluate_base_image_watch(manifest, metadata=metadata, dockerfile_path=Path(args.dockerfile))

        report = build_report(manifest, results, tracker_source=source, base_image=base_image)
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
