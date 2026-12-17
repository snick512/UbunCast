"""HTTP framing, public media and diagnostic privacy regression checkpoints."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

from relay.http import Handler
from tests import test_http_viewer as existing


class RelayBoundaryTests(unittest.TestCase):
    setUp = existing.HTTPTests.setUp
    tearDown = existing.HTTPTests.tearDown
    call = existing.HTTPTests.call
    login = existing.HTTPTests.login

    def raw(self, body=b"{}", headers=()):
        fields = [("Host", "127.0.0.1:8788"), ("Origin", "http://127.0.0.1:8788"),
                  ("Content-Type", "application/json"), *headers]
        if not any(key.lower() == "content-length" for key, _ in fields):
            fields.append(("Content-Length", str(len(body))))
        wire = "POST /api/login HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in fields) + "\r\n"
        transport = existing.HTTPTransport(wire.encode("latin1") + body)
        Handler(transport, ("127.0.0.1", 1234), self.server)
        return int(bytes(transport.sent).split()[1])

    def test_ambiguous_headers_and_transfer_encoding_are_rejected(self):
        for headers in (
            [("Content-Length", "2"), ("Content-Length", "2")],
            [("Transfer-Encoding", "chunked")],
            [("Content-Length", "+2")],
            [("Host", "attacker.example")],
        ):
            with self.subTest(headers=headers):
                self.assertIn(self.raw(headers=headers), (400, 403))

    def test_truncated_nonfinite_duplicate_and_deep_json_fail_closed(self):
        for body, headers in (
            (b"{}", [("Content-Length", "9")]),
            (b'{"password":Infinity}', []),
            (b'{"password":1e9999}', []),
            ('{"password":"test"}'.encode("utf-16"), []),
            (b'{"password":"one","password":"two"}', []),
            (b'{"nested":' + b"[" * 1200 + b"0" + b"]" * 1200 + b"}", []),
            (b'{"nested":' + b"[" * 40 + b"0" + b"]" * 40 + b"}", []),
        ):
            with self.subTest(body=body[:30], length=len(body)):
                self.assertEqual(self.raw(body, headers), 400)

    def test_origin_duplicates_and_json_size_boundaries(self):
        self.assertEqual(self.raw(headers=[("Origin", "https://evil.example")]), 403)
        self.assertEqual(self.raw(b"x" * 65537), 413)
        self.assertEqual(self.raw(headers=[("Content-Type", "text/plain")]), 415)

    def test_admin_csp_and_https_session_cookie(self):
        code, headers, _ = self.call("GET", "/")
        self.assertEqual(code, 200)
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertNotIn("vjs.zencdn.net", headers["Content-Security-Policy"])
        settings = self.config.snapshot()
        settings["server"]["public_url"] = "https://relay.example.com"
        self.config.save(settings)
        code, headers, _ = self.call("POST", "/api/login", {"password": existing.PASSWORD},
                                      host="relay.example.com", origin="https://relay.example.com")
        self.assertEqual(code, 200)
        self.assertIn("; Secure", headers["Set-Cookie"])

    def test_non_ascii_csrf_returns_forbidden(self):
        self.login()
        self.assertEqual(self.call("POST", "/api/settings", {"settings": {}},
                                   headers={"X-CSRF-Token": "\u00e9"})[0], 403)

    def test_head_and_range_do_not_load_whole_media_files(self):
        directory = self.relay.media / ("a" * 32)
        directory.mkdir()
        (directory / "init.mp4").write_bytes(b"0123456789")
        path = f"/media/{directory.name}/init.mp4"
        with patch.object(Path, "read_bytes", side_effect=AssertionError("unbounded file read")):
            code, headers, body = self.call("HEAD", path)
            self.assertEqual((code, headers["Content-Length"], body), (200, "10", b""))
            code, headers, body = self.call("GET", path, headers={"Range": "bytes=2-5"})
            self.assertEqual((code, body), (206, b"2345"))
        for invalid in ("bytes=-0", "bytes=8-2", "bytes=1-3,5-7", "bytes=" + "9" * 5000 + "-"):
            with self.subTest(range=invalid):
                self.assertEqual(self.call("GET", path, headers={"Range": invalid})[0], 416)

    def test_symlinked_media_parent_cannot_escape_public_root(self):
        with tempfile.TemporaryDirectory() as external:
            (Path(external) / "init.mp4").write_bytes(b"private fixture")
            directory = self.relay.media / ("b" * 32)
            directory.symlink_to(external, target_is_directory=True)
            code, _, body = self.call("GET", f"/media/{directory.name}/init.mp4")
            self.assertEqual(code, 404)
            self.assertNotIn(b"private fixture", body)

    def test_encoded_credentials_are_removed_from_diagnostics(self):
        values = self.config.snapshot()
        values["s3"]["secret_key"] = "private/test+credential"
        self.config.save(values)
        encoded = quote(values["s3"]["secret_key"], safe="")
        result = self.config.redact("failed " + encoded + " " + values["s3"]["secret_key"])
        self.assertNotIn(encoded, result)
        self.assertNotIn(values["s3"]["secret_key"], result)


if __name__ == "__main__":
    unittest.main()
