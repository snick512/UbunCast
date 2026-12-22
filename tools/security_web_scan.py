#!/usr/bin/env python3
"""ZAP passive checks of disposable, authenticated local UbunCast surfaces."""

import argparse
import http.client
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib import request
from urllib.parse import urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.security_web_fixture import surfaces


def local_origin(origin):
    parsed = urlsplit(origin)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port
            or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("The scanner accepts only its disposable loopback origins.")
    return parsed


def fetch(origin, path, *, proxy=None, body=None, cookie=None, expected=200):
    parsed = local_origin(origin)
    if not path.startswith("/") or path.startswith("//") or "\r" in path or "\n" in path:
        raise ValueError("Use a local absolute route.")
    headers = {"Host": parsed.netloc}
    raw = None
    if body is not None:
        raw = json.dumps(body).encode()
        headers.update({"Content-Type": "application/json", "Origin": origin})
    if cookie:
        headers["Cookie"] = cookie
    connection = http.client.HTTPConnection("127.0.0.1", proxy or parsed.port, timeout=15)
    try:
        connection.request("POST" if body is not None else "GET", origin + path if proxy else path,
                           body=raw, headers=headers)
        response = connection.getresponse()
        payload = response.read(4 * 1024 * 1024 + 1)
        if response.status != expected or len(payload) > 4 * 1024 * 1024:
            raise RuntimeError("A temporary HTTP surface returned an unexpected status or size.")
        return response.getheader("Set-Cookie", "").split(";", 1)[0], payload
    finally:
        connection.close()


def exercise(sites, proxy=None):
    coverage = []
    for site in sites:
        count = 0
        for path in site.public:
            fetch(site.origin, path, proxy=proxy)
            count += 1
        for path in site.protected:
            fetch(site.origin, path, proxy=proxy, expected=401)
            count += 1
        cookie, payload = fetch(site.origin, site.login, proxy=proxy, body={"password": site.password})
        if not cookie or not json.loads(payload).get("csrf"):
            raise RuntimeError("The temporary login did not establish an authenticated session.")
        count += 1
        for path in site.protected:
            fetch(site.origin, path, proxy=proxy, cookie=cookie)
            count += 1
        for path in site.forbidden:
            fetch(site.origin, path, proxy=proxy, cookie=cookie, expected=401)
            count += 1
        coverage.append({"surface": site.name, "origin": site.origin, "requests": count, "authenticated_routes": list(site.protected),
                         "role_isolation_routes": list(site.forbidden)})
    return coverage


def zap_api(port, key, endpoint, **params):
    url = f"http://127.0.0.1:{port}/JSON/{endpoint}/?" + urlencode(params)
    req = request.Request(url, headers={"X-ZAP-API-Key": key})
    # Never inherit a machine's outbound proxy for the local API.
    opener = request.build_opener(request.ProxyHandler({}))
    with opener.open(req, timeout=10) as response:
        value = json.load(response)
    if "code" in value:
        raise RuntimeError("The local ZAP API refused an operation.")
    return value


def wait_ready(process, port, key, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("ZAP exited before its API became ready.")
        try:
            return zap_api(port, key, "core/view/version")["version"]
        except OSError:
            time.sleep(.25)
    raise TimeoutError("ZAP did not become ready.")


def wait_passive(port, key, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if int(zap_api(port, key, "pscan/view/recordsToScan")["recordsToScan"]) == 0:
            return
        time.sleep(.25)
    raise TimeoutError("ZAP did not finish passive scanning.")


def alerts(port, key, origins):
    result = []
    risks = {"informational": 0, "low": 1, "medium": 2, "high": 3}
    for origin in sorted(set(origins)):
        if int(zap_api(port, key, "core/view/numberOfMessages", baseurl=origin)["numberOfMessages"]) == 0:
            raise RuntimeError("ZAP did not observe a temporary HTTP surface.")
        for start in range(0, 10000, 100):
            batch = zap_api(port, key, "core/view/alerts", baseurl=origin, start=start, count=100)["alerts"]
            for alert in batch:
                parsed = urlsplit(alert["url"])
                if f"{parsed.scheme}://{parsed.netloc}" != origin:
                    raise RuntimeError("A ZAP finding escaped the temporary origin scope.")
                risk = risks.get(alert.get("risk", "").lower())
                if risk is None:
                    raise ValueError("Unknown ZAP finding severity.")
                # Exclude request bodies, cookies, tokens, evidence and query strings.
                result.append({"origin": origin, "rule": alert["pluginId"], "name": alert["alert"], "risk": risk,
                               "confidence": alert.get("confidence", ""), "path": parsed.path})
            if len(batch) < 100:
                break
        else:
            raise RuntimeError("ZAP findings exceeded the report budget.")
    return result


def stop_process(process):
    if process is None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=5)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-smoke", action="store_true", help="Verify the local login fixtures without running ZAP")
    args = parser.parse_args(argv)
    output = ROOT / ".security-reports" / ("web-fixture.json" if args.fixture_smoke else "zap.json")
    output.parent.mkdir(exist_ok=True)
    report = {"status": "fail", "scanner": "not run" if args.fixture_smoke else "ZAP passive",
              "stage": "fixture_startup", "scope": "temporary loopback relay-admin, mobile and desktop-console HTTP routes"}
    process = None
    try:
        with tempfile.TemporaryDirectory(prefix="ubuncast-zap-") as scratch, surfaces() as sites:
            if args.fixture_smoke:
                report.update(coverage=exercise(sites), status="pass")
            else:
                report["stage"] = "zap_startup"
                launcher = ROOT / ".security-tools/zap/zap.sh"
                if not launcher.is_file():
                    raise RuntimeError("Install the verified ZAP release with make security-install-web.")
                with socket.socket() as reservation:
                    reservation.bind(("127.0.0.1", 0))
                    port = reservation.getsockname()[1]
                key = secrets.token_urlsafe(32)
                config = Path(scratch) / "api.properties"
                config.write_text("api.key=" + key + "\napi.addrs.addr.name=127.0.0.1\napi.addrs.addr.regex=false\n")
                config.chmod(0o600)
                home = Path(scratch) / "home"
                home.mkdir()
                with (Path(scratch) / "zap.log").open("wb") as log:
                    process = subprocess.Popen(["bash", str(launcher), "-daemon", "-silent", "-host", "127.0.0.1",
                        "-port", str(port), "-dir", str(home), "-configfile", str(config),
                        "-config", "autoupdate.checkOnStart=false"], stdout=log, stderr=log, start_new_session=True)
                    report["version"] = wait_ready(process, port, key)
                    scanners = zap_api(port, key, "pscan/view/scanners")["scanners"]
                    if not any(str(scanner.get("enabled")).lower() == "true" for scanner in scanners):
                        raise RuntimeError("No ZAP passive scan rules are enabled.")
                    report["stage"] = "authenticated_requests"
                    report["coverage"] = exercise(sites, proxy=port)
                    report["stage"] = "passive_scan"
                    wait_passive(port, key)
                    report["stage"] = "findings"
                    report["alerts"] = alerts(port, key, [site.origin for site in sites])
                    report["status"] = "fail" if any(alert["risk"] >= 2 for alert in report["alerts"]) else "pass"
                    stop_process(process)
                    process = None
            report["stage"] = "complete"
    except (OSError, ValueError, RuntimeError, KeyError, http.client.HTTPException, subprocess.SubprocessError):
        report["detail"] = "Web security checks failed. Verify tool installation, Java, local listeners, fixture routes and ZAP findings."
    finally:
        stop_process(process)
        output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{report['scanner']}: {report['status'].upper()} ({output.relative_to(ROOT)})")
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
