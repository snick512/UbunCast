"""Fail-closed scanner installation and local web-scope boundary checks."""

import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

from tools.install_security_tools import download, unpack
from tools import security_web_scan as web


class Response(io.BytesIO):
    url = "https://release-assets.githubusercontent.com/fixture"


def archive(path, name, *, link=False):
    with tarfile.open(path, "w") as bundle:
        entry = tarfile.TarInfo(name)
        if link:
            entry.type = tarfile.SYMTYPE
            entry.linkname = "/outside-the-fixture"
            bundle.addfile(entry)
        else:
            raw = b"synthetic executable fixture"
            entry.size = len(raw)
            entry.mode = 0o755
            bundle.addfile(entry, io.BytesIO(raw))


class InstallerTests(unittest.TestCase):
    def test_changed_download_is_rejected_before_installation(self):
        spec = {"url": "https://github.com/owner/project/releases/download/v1/archive", "sha256": "0" * 64}
        with tempfile.TemporaryDirectory() as directory, patch(
                "tools.install_security_tools.request.urlopen", return_value=Response(b"changed release")):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                download(spec, Path(directory) / "archive")

    def test_verified_download_is_accepted(self):
        raw = b"reviewed release fixture"
        spec = {"url": "https://github.com/owner/project/releases/download/v1/archive",
                "sha256": hashlib.sha256(raw).hexdigest()}
        with tempfile.TemporaryDirectory() as directory, patch(
                "tools.install_security_tools.request.urlopen", return_value=Response(raw)):
            target = Path(directory) / "archive"
            download(spec, target)
            self.assertEqual(target.read_bytes(), raw)

    def test_non_https_downloads_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                download({"url": "http://github.com/fixture", "sha256": "0" * 64}, Path(directory) / "archive")

    def test_selected_binary_cannot_be_a_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive(root / "archive", "scanner", link=True)
            with self.assertRaises(ValueError):
                unpack(root / "archive", {"member": "scanner"}, root)

    def test_zap_tree_rejects_traversal_absolute_paths_and_links(self):
        for name, link in (("ZAP_test/../../outside", False), ("/outside", False), ("ZAP_test/zap.sh", True)):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                archive(root / "archive", name, link=link)
                with self.assertRaises(ValueError):
                    unpack(root / "archive", {"directory": "ZAP_test"}, root / "unpacked")
                self.assertFalse((root / "outside").exists())

    def test_zap_tree_keeps_the_launcher_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive(root / "archive", "ZAP_test/zap.sh")
            result = unpack(root / "archive", {"directory": "ZAP_test"}, root / "unpacked")
            self.assertEqual((result / "zap.sh").stat().st_mode & 0o777, 0o755)


class WebScanBoundaryTests(unittest.TestCase):
    def test_only_ephemeral_loopback_origins_are_accepted(self):
        for origin in ("https://127.0.0.1:8788", "http://localhost:8788", "http://example.com:8788",
                       "http://user:password@127.0.0.1:8788", "http://127.0.0.1:8788/production",
                       "http://127.0.0.1:8788?target=example.com", "http://127.0.0.1"):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                web.local_origin(origin)
        self.assertEqual(web.local_origin("http://127.0.0.1:18788").port, 18788)

    def test_proxy_requests_use_the_local_zap_listener_and_absolute_target(self):
        response = Mock(status=200)
        response.read.return_value = b"{}"
        response.getheader.return_value = ""
        connection = Mock()
        connection.getresponse.return_value = response
        with patch("tools.security_web_scan.http.client.HTTPConnection", return_value=connection) as create:
            web.fetch("http://127.0.0.1:18788", "/api/state", proxy=18790)
        create.assert_called_once_with("127.0.0.1", 18790, timeout=15)
        self.assertEqual(connection.request.call_args.args[:2], ("GET", "http://127.0.0.1:18788/api/state"))
        connection.close.assert_called_once()

    def test_missing_login_cookie_does_not_count_as_authenticated_coverage(self):
        site = Mock(public=(), protected=(), login="/api/login", origin="http://127.0.0.1:18788", password="fixture")
        with patch("tools.security_web_scan.fetch", return_value=("", b"{}")):
            with self.assertRaises(RuntimeError):
                web.exercise([site])

    def test_unexpected_http_status_fails_without_copying_response_secrets(self):
        response = Mock(status=500)
        response.read.return_value = b"private-fixture-response"
        connection = Mock()
        connection.getresponse.return_value = response
        with patch("tools.security_web_scan.http.client.HTTPConnection", return_value=connection):
            with self.assertRaises(RuntimeError) as error:
                web.fetch("http://127.0.0.1:18788", "/api/state")
        self.assertNotIn("private-fixture-response", str(error.exception))
        connection.close.assert_called_once()

    def test_sanitized_alerts_omit_cookies_evidence_and_query_values(self):
        finding = {"url": "http://127.0.0.1:18788/api/state?private=value", "risk": "Medium", "pluginId": "1",
                   "alert": "Fixture finding", "evidence": "private evidence", "attack": "private cookie"}
        with patch("tools.security_web_scan.zap_api", side_effect=[{"numberOfMessages": "1"}, {"alerts": [finding]}]):
            findings = web.alerts(18790, "fixture", ["http://127.0.0.1:18788"])
        self.assertEqual(findings[0]["risk"], 2)
        self.assertEqual(findings[0]["path"], "/api/state")
        self.assertNotIn("private", str(findings))


if __name__ == "__main__":
    unittest.main()
