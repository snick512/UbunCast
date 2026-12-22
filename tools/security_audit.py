#!/usr/bin/env python3
"""Offline repository policy, regression tests, and optional network-backed audits.

No user profile, recordings, credentials, or Git history contents are read.
External tools are development dependencies and must be explicitly requested.
"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOTS = ("ubuncast/", "ubuncast-relay/relay/", "tools/")
PRIVATE_PARTS = {".venv", ".env", "data", "recordings", "replay-cache", "__pycache__"}
LICENSES = ("LICENSE.txt", "ubuncast-relay/LICENSE.txt", "ubuncast/assets/models/NOTICE.md",
            "ubuncast/assets/audio/NOTICE.md")
REQUIRED_ASSETS = {"ubuncast/assets/models/bd.rnnn", "ubuncast/assets/audio/catalog.json",
                   *("ubuncast/assets/audio/" + name + ".flac" for name in
                     ("neon-boot", "packet-shift", "orbit-offline", "quantum-quiz"))}
UNSAFE_CALLS = {"eval", "exec", "os.system", "os.popen", "subprocess.getoutput", "subprocess.getstatusoutput",
                "pickle.load", "pickle.loads", "marshal.load", "marshal.loads", "yaml.unsafe_load",
                "tempfile.mktemp", "ssl._create_unverified_context"}


def finding(path, rule, message, line=1):
    # Findings contain locations and rule descriptions, never matching secrets.
    return {"path": str(path), "line": line, "rule": rule, "message": message}


def private_path(name):
    path = PurePosixPath(name)
    return (any(part in PRIVATE_PARTS or part.startswith(".env.") for part in path.parts)
            or path.name in {"config.json", "settings.json", "studio.lock", "relay.lock"}
            or path.name.startswith(("credentials", "cookies"))
            or bool(re.search(r"\.(?:sqlite[^/]*|db|key|pem|pyc|log)$", name, re.I)))


def has_symlink(root, name):
    path = root
    for part in PurePosixPath(name).parts:
        path = path / part
        if path.is_symlink():
            return True
    return False


def inspect_source(name, text):
    findings = []
    try:
        tree = ast.parse(text, filename=name)
    except (SyntaxError, ValueError, RecursionError):
        return [finding(name, "python-syntax", "Source could not be parsed.")]
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases.update({item.asname or item.name.split(".")[0]: item.name for item in node.names})
        elif isinstance(node, ast.ImportFrom) and node.module:
            aliases.update({item.asname or item.name: node.module + "." + item.name for item in node.names})

    def target(node):
        if isinstance(node, ast.Name):
            return aliases.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            return target(node.value) + "." + node.attr
        return ""

    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple)):
            for option, value in zip(node.elts, node.elts[1:]):
                if (isinstance(option, ast.Constant) and option.value == "-tls_verify"
                        and not (isinstance(value, ast.Constant) and value.value in {1, "1"})):
                    findings.append(finding(name, "native-tls-verification", "Native TLS peer verification must be explicitly enabled.", node.lineno))
        if not isinstance(node, ast.Call):
            continue
        call = target(node.func)
        if call in UNSAFE_CALLS:
            findings.append(finding(name, "unsafe-python-call", "Dynamic execution, unsafe deserialization, or insecure helper.", node.lineno))
        for keyword in node.keywords:
            if call.startswith("subprocess.") and keyword.arg == "shell" and not (isinstance(keyword.value, ast.Constant) and keyword.value.value is False):
                findings.append(finding(name, "shell-execution", "Subprocess shell execution is not permitted.", node.lineno))
            if keyword.arg == "verify" and isinstance(keyword.value, ast.Constant) and keyword.value.value is False:
                findings.append(finding(name, "tls-verification", "TLS certificate verification must remain enabled.", node.lineno))
    return findings


def inspect_checkout(root):
    result = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                            cwd=root, capture_output=True, check=True, timeout=15)
    names = sorted(set(filter(None, result.stdout.decode("utf-8").split("\0"))))
    findings, sources = [], 0
    secret = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")
    for name in names:
        path = root / name
        if private_path(name):
            findings.append(finding(name, "private-file", "Private state, credentials, or generated runtime files must not be committed."))
            continue
        if has_symlink(root, name):
            findings.append(finding(name, "repository-symlink", "Repository symlinks require explicit security review."))
            continue
        if not path.exists():
            findings.append(finding(name, "missing-tracked-file", "Tracked file is missing from the checkout."))
            continue
        if path.suffix.lower() in {".py", ".sh", ".json", ".toml", ".yaml", ".yml", ".txt", ".md", ".js", ".html"}:
            if path.stat().st_size > 8 * 1024 * 1024:
                findings.append(finding(name, "manual-large-file-review", "Text file exceeds the 8 MiB automatic-review budget."))
                continue
            text = path.read_text(encoding="utf-8")
            for match in secret.finditer(text):
                findings.append(finding(name, "credential-pattern", "Possible private key or service credential; matching value withheld.", text.count("\n", 0, match.start()) + 1))
            if path.suffix == ".py" and name.startswith(SOURCE_ROOTS):
                sources += 1
                findings.extend(inspect_source(name, text))
        if PurePosixPath(name).suffix in {".yml", ".yaml"} and "/workflows/" in name:
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if match := re.search(r"\buses:\s*([^\s#]+)", line):
                    action = match[1]
                    if not action.startswith("./") and not re.fullmatch(r"[^@]+@[a-f0-9]{40}", action):
                        findings.append(finding(name, "ci-action-pin", "External CI actions must use a full commit SHA.", number))
    for name in LICENSES:
        if has_symlink(root, name) or not (root / name).is_file() or not (root / name).read_text().strip():
            findings.append(finding(name, "license-notice", "Required license or provenance notice is missing."))
    if has_symlink(root, "security/bundled-assets.json"):
        raise ValueError("The asset manifest must not be a symlink.")
    manifest = json.loads((root / "security" / "bundled-assets.json").read_text())
    if (not isinstance(manifest, dict) or manifest.get("schema") != 1
            or not isinstance(manifest.get("sha256"), dict) or not REQUIRED_ASSETS <= manifest["sha256"].keys()):
        raise ValueError("Missing required asset baselines.")
    for name, expected in manifest["sha256"].items():
        if (not name.startswith("ubuncast/assets/") or ".." in PurePosixPath(name).parts
                or not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected)):
            raise ValueError("Invalid asset manifest entry.")
        path = root / name
        if has_symlink(root, name) or not path.is_file():
            findings.append(finding(name, "asset-integrity", "Bundled asset differs from its reviewed SHA-256 baseline."))
            continue
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != expected:
                findings.append(finding(name, "asset-integrity", "Bundled asset differs from its reviewed SHA-256 baseline."))
    vendor = root / "ubuncast-relay" / "relay" / "viewer" / "vendor"
    if any((vendor / name).exists() for name in ("video.min.js", "video-js.min.css")) and not (vendor / "LICENSE.txt").is_file():
        findings.append(finding("ubuncast-relay/relay/viewer/vendor", "vendor-license", "Installed Video.js assets require their upstream license."))
    return {"status": "fail" if findings else "pass", "files": len(names), "python_sources": sources, "findings": findings}


def command_check(name, command, *, cwd=ROOT, timeout=600):
    try:
        completed = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        if completed.returncode:
            # Only test fixtures are exercised; do not include external-tool errors
            # which might contain proxy configuration or environment-specific URLs.
            return {"name": name, "status": "fail", "exit_code": completed.returncode,
                    "detail": "Check failed; run the documented command directly for diagnostics."}
        return {"name": name, "status": "pass", "detail": (completed.stderr + completed.stdout)[-1200:]}
    except (OSError, subprocess.TimeoutExpired):
        return {"name": name, "status": "fail", "detail": "Check could not run or exceeded its time limit."}


def external_checks():
    results = []
    required = ("PySide6", "numpy")
    if not all(importlib.util.find_spec(name) for name in required) or not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        results.append({"name": "release-prerequisites", "status": "fail",
                        "detail": "Install the desktop runtime plus FFmpeg/ffprobe before running the release gate."})
    else:
        try:
            native = subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-h", "protocol=tls"],
                                    capture_output=True, text=True, timeout=15)
            options = native.stdout + native.stderr
            ready = native.returncode == 0 and "-tls_verify" in options and "-verifyhost" in options
            results.append({"name": "release-prerequisites", "status": "pass" if ready else "fail",
                            "detail": "Checks native TLS option availability only; a real certificate handshake still needs validation."})
        except (OSError, subprocess.TimeoutExpired):
            results.append({"name": "release-prerequisites", "status": "fail", "detail": "FFmpeg TLS capabilities could not be checked."})
    for name, module, arguments in (
        ("bandit", "bandit", ["-r", "ubuncast", "ubuncast-relay/relay", "--severity-level", "medium", "--confidence-level", "high"]),
        ("python-dependency-advisories", "pip_audit", ["--local", "--skip-editable", "--strict", "--progress-spinner", "off", "--timeout", "15"]),
    ):
        if importlib.util.find_spec(module) is None:
            results.append({"name": name, "status": "fail", "detail": "Required audit tool is not installed. See requirements-security.txt."})
        else:
            results.append(command_check(name, [sys.executable, "-m", module, *arguments], timeout=300))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tests", action="store_true", help="Also run both complete regression suites")
    parser.add_argument("--external", action="store_true", help="Require Bandit and a fresh network-backed Python dependency audit")
    parser.add_argument("--json", action="store_true", help="Print machine-readable evidence")
    parser.add_argument("--output", type=Path, help="Write JSON evidence to this file")
    args = parser.parse_args(argv)
    try:
        checkout = inspect_checkout(ROOT)
    except (OSError, ValueError, subprocess.SubprocessError):
        checkout = {"status": "fail", "findings": [], "detail": "Checkout inventory or asset manifest could not be read; audit failed closed."}
    checks = [{"name": "offline-repository-policy", **checkout}]
    if args.tests:
        for name, directory in (("desktop-regressions", ROOT), ("relay-regressions", ROOT / "ubuncast-relay")):
            checks.append(command_check(name, [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-q"], cwd=directory))
    if args.external:
        checks.extend(external_checks())
    packages = {}
    for name in ("PySide6", "shiboken6", "PySide6_Essentials", "PySide6_Addons", "numpy", "PyMySQL",
                 "faster-whisper", "ctranslate2", "av", "onnxruntime"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = "not installed"
    report = {"timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "selected_checks_passed": all(item["status"] == "pass" for item in checks),
              "regression_suites": "requested" if args.tests else "not run",
              "external_scans": "requested" if args.external else "not run; use --external before release",
              "python": sys.version.split()[0], "installed_package_inventory": packages,
              "checks": checks,
              "limits": "Policy scan is not a complete SAST, Git-history secret scan, native/JavaScript CVE scan, penetration test, or compliance certification."}
    encoded = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    if args.json:
        print(encoded, end="")
    else:
        for check in checks:
            print(check["name"] + ": " + check["status"].upper())
            for item in check.get("findings", []):
                print(f"  {item['path']}:{item['line']} [{item['rule']}] {item['message']}")
            if check.get("detail"):
                print(check["detail"].strip())
        print("External scans: " + report["external_scans"])
    return 0 if report["selected_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
