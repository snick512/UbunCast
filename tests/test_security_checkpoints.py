"""Adversarial requests and private-file boundaries for the desktop console."""

import json
import tempfile
from types import SimpleNamespace
import unittest

from ubuncast.config import Config
from ubuncast.console import Handler
from ubuncast.security import Sessions, hash_password
from tests.test_security_console import FakeSocket


class ConsoleBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.actions = []
        self.server = SimpleNamespace(
            server_address=("127.0.0.1", 8787),
            sessions=Sessions(hash_password("checkpoint-password")),
            controller=SimpleNamespace(request=lambda *a, **k: self.actions.append(a) or {"ok": True}),
        )

    def raw(self, body=b"{}", headers=(), path="/api/login"):
        fields = [("Host", "127.0.0.1:8787"), ("Content-Type", "application/json"), *headers]
        if not any(key.lower() == "content-length" for key, _ in fields):
            fields.append(("Content-Length", str(len(body))))
        request = f"POST {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in fields) + "\r\n"
        transport = FakeSocket(request.encode("latin1") + body)
        Handler(transport, ("127.0.0.1", 1234), self.server)
        head, _, data = transport.response.getvalue().partition(b"\r\n\r\n")
        return int(head.split()[1]), data

    def test_ambiguous_headers_and_transfer_encoding_are_rejected(self):
        cases = (
            [("Content-Length", "2"), ("Content-Length", "2")],
            [("Transfer-Encoding", "chunked")],
            [("Content-Length", "+2")],
            [("Host", "attacker.example:8787")],
        )
        for headers in cases:
            with self.subTest(headers=headers):
                code, _ = self.raw(headers=headers)
                self.assertIn(code, (400, 403))
        self.assertEqual(self.actions, [])

    def test_truncated_nonfinite_duplicate_and_deep_json_fail_closed(self):
        cases = (
            (b"{}", [("Content-Length", "9")]),
            (b'{"password":NaN}', []),
            (b'{"password":1e9999}', []),
            ('{"password":"test"}'.encode("utf-16"), []),
            (b'{"password":"one","password":"two"}', []),
            (b'{"nested":' + b"[" * 1200 + b"0" + b"]" * 1200 + b"}", []),
            (b'{"nested":' + b"[" * 40 + b"0" + b"]" * 40 + b"}", []),
        )
        for body, headers in cases:
            with self.subTest(body=body[:30], length=len(body)):
                self.assertEqual(self.raw(body, headers)[0], 400)
        self.assertEqual(self.actions, [])

    def test_origin_duplicates_and_json_size_boundaries(self):
        self.assertEqual(self.raw(headers=[("Origin", "http://127.0.0.1:8787"), ("Origin", "https://evil.example")])[0], 403)
        self.assertEqual(self.raw(b"x" * 8193)[0], 413)
        self.assertEqual(self.raw(headers=[("Content-Type", "text/plain")])[0], 415)

    def test_non_ascii_csrf_is_denied_without_crashing(self):
        token, _ = self.server.sessions.login("checkpoint-password", "127.0.0.1")
        body = json.dumps({"action": "record.start"}).encode()
        headers = [("Cookie", "ubuncast_session=" + token), ("X-CSRF-Token", "\u00e9")]
        self.assertEqual(self.raw(body, headers, "/api/action")[0], 403)
        self.assertEqual(self.actions, [])

    def test_existing_private_profile_permissions_are_repaired(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = Config(temporary)
            config.directory.chmod(0o755)
            config.path.chmod(0o644)
            reopened = Config(temporary)
            self.assertEqual(reopened.directory.stat().st_mode & 0o777, 0o700)
            self.assertEqual(reopened.path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
