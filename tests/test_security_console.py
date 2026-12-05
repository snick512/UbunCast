import io
import json
from types import SimpleNamespace
import unittest

from ubuncast.console import Handler
from ubuncast.security import Sessions, hash_password, redact, verify_password


class SecurityTests(unittest.TestCase):
    def test_salted_passwords_and_bad_hashes(self):
        first, second = hash_password("a-good-password"), hash_password("a-good-password")
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("a-good-password", first))
        self.assertFalse(verify_password("wrong", first))
        self.assertFalse(verify_password("password", "broken"))
        with self.assertRaises(ValueError):
            hash_password("short")

    def test_login_throttling_and_session_revocation(self):
        sessions = Sessions(hash_password("studio-password"))
        for _ in range(5):
            with self.assertRaises(ValueError):
                sessions.login("wrong", "192.168.1.10")
        with self.assertRaises(PermissionError):
            sessions.login("studio-password", "192.168.1.10")
        token, csrf = sessions.login("studio-password", "192.168.1.11")
        self.assertEqual(sessions.get(token), csrf)
        sessions.logout(token)
        self.assertIsNone(sessions.get(token))

    def test_no_destination_credentials_in_diagnostics(self):
        config = {"rtmp": {"key": "secret/key"}, "icecast": {"password": "p@ss?word"}}
        text = redact("rtmp://host/live/secret/key failed, icecast://source:p%40ss%3Fword@host/live p@ss?word", config)
        for value in ("secret/key", "p@ss?word", "p%40ss%3Fword", "source:"):
            self.assertNotIn(value, text)


class FakeSocket:
    """Exercise the actual HTTP parser and handler without network privileges."""
    def __init__(self, request):
        self.request, self.response = io.BytesIO(request), io.BytesIO()

    def makefile(self, *args, **kwargs):
        return self.request

    def sendall(self, data):
        self.response.write(data)


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.actions = []
        controller = SimpleNamespace(status=lambda: {"sources": [], "outputs": {}},
                                     request=lambda *args, **kwargs: self.actions.append(args) or {"ok": True})
        self.server = SimpleNamespace(server_address=("127.0.0.1", 8787),
                                      sessions=Sessions(hash_password("studio-password")), controller=controller)

    def send(self, path, method="GET", body=None, headers=None):
        headers = {"Host": "127.0.0.1:8787", **(headers or {})}
        raw = json.dumps(body).encode() if body is not None else b""
        if body is not None:
            headers.setdefault("Content-Type", "application/json")
            headers["Content-Length"] = str(len(raw))
        request = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{key}: {value}\r\n" for key, value in headers.items()) + "\r\n"
        sock = FakeSocket(request.encode() + raw)
        Handler(sock, ("127.0.0.1", 10000), self.server)
        head, _, data = sock.response.getvalue().partition(b"\r\n\r\n")
        lines = head.decode().splitlines()
        code = int(lines[0].split()[1])
        result_headers = dict(line.split(": ", 1) for line in lines[1:])
        return code, result_headers, json.loads(data) if "application/json" in result_headers.get("Content-Type", "") else data

    def login(self):
        code, headers, data = self.send("/api/login", "POST", {"password": "studio-password"})
        self.assertEqual(code, 200)
        return {"Cookie": headers["Set-Cookie"].split(";")[0], "X-CSRF-Token": data["csrf"]}

    def test_authentication_and_csrf_are_required_for_commands(self):
        self.assertEqual(self.send("/api/status")[0], 401)
        self.assertEqual(self.send("/api/login", "POST", {"password": "wrong"})[0], 401)
        headers = self.login()
        self.assertEqual(self.send("/api/status", headers=headers)[0], 200)
        action = {"action": "record.start", "args": {}}
        no_csrf = {"Cookie": headers["Cookie"]}
        self.assertEqual(self.send("/api/action", "POST", action, no_csrf)[0], 403)
        self.assertEqual(self.send("/api/action", "POST", action, {**headers, "Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.send("/api/action", "POST", action, headers)[0], 200)
        self.assertEqual(self.actions[-1], ("record.start", {}))
        self.assertEqual(self.send("/api/logout", "POST", {}, headers)[0], 200)
        self.assertEqual(self.send("/api/status", headers=headers)[0], 401)

    def test_static_assets_and_host_protection(self):
        code, headers, html = self.send("/")
        self.assertEqual(code, 200)
        self.assertIn(b"UbunCast", html)
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(self.send("/../config.json")[0], 404)
        self.assertEqual(self.send("/api/status", headers={"Host": "attacker.example:8787"})[0], 403)
        self.assertEqual(self.send("/console.js")[0], 200)

    def test_remote_login_rate_limit(self):
        for _ in range(5):
            self.assertEqual(self.send("/api/login", "POST", {"password": "wrong"})[0], 401)
        self.assertEqual(self.send("/api/login", "POST", {"password": "wrong"})[0], 429)


if __name__ == "__main__":
    unittest.main()
