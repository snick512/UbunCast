import io
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from urllib.parse import urlsplit
import zipfile

from relay.config import Config
from relay.http import Handler, ROOT, viewer_archive
from relay.runtime import Relay
from relay.security import Sessions, hash_password, verify_password
from tests.helpers import PASSWORD
from tests.test_r2 import R2_PROFILE
from unittest.mock import patch


class HTTPTransport:
    def __init__(self, data):
        self.input = io.BytesIO(data)
        self.sent = bytearray()

    def makefile(self, *args):
        return self.input

    def sendall(self, data):
        self.sent.extend(data)

    def settimeout(self, timeout):
        pass


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        settings = self.config.snapshot()
        settings["ingest"]["enabled"] = False
        settings["security"]["password_hash"] = hash_password(PASSWORD)
        settings["s3"].update(access_key="private-access-key", secret_key="private-secret-key")
        settings["server"]["viewer_origin"] = "https://watch.example.com"
        self.config.save(settings)
        self.relay = Relay(self.config)
        self.server = SimpleNamespace(relay=self.relay, sessions=Sessions(), server_address=("127.0.0.1", 8788),
                                      visits={}, visit_lock=threading.RLock())
        self.cookie = self.csrf = ""

    def tearDown(self):
        self.config.values["s3"]["enabled"] = False
        self.config.values["r2"]["enabled"] = False
        self.relay.close()
        self.temporary.cleanup()

    def call(self, method, path, data=None, *, csrf=True, origin="http://127.0.0.1:8788", host="127.0.0.1:8788", headers=None):
        body = json.dumps(data).encode() if data is not None else b""
        values = {"Host": host, "Connection": "close", "Content-Length": str(len(body))}
        if origin is not None:
            values["Origin"] = origin
        if data is not None:
            values["Content-Type"] = "application/json"
        if self.cookie:
            values["Cookie"] = self.cookie
        if csrf:
            values["X-CSRF-Token"] = self.csrf
        values.update(headers or {})
        wire = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{key}: {value}\r\n" for key, value in values.items()) + "\r\n"
        transport = HTTPTransport(wire.encode() + body)
        Handler(transport, ("127.0.0.1", 1000), self.server)
        head, content = bytes(transport.sent).split(b"\r\n\r\n", 1)
        lines = head.decode().split("\r\n")
        status = int(lines[0].split()[1])
        fields = dict(line.split(": ", 1) for line in lines[1:])
        return status, fields, content

    def login(self):
        status, headers, body = self.call("POST", "/api/login", {"password": PASSWORD})
        self.assertEqual(status, 200, body)
        self.csrf = json.loads(body)["csrf"]
        self.cookie = headers["Set-Cookie"].split(";")[0]
        self.assertIn("HttpOnly", headers["Set-Cookie"])

    def test_authentication_origin_csrf_and_host_protection(self):
        self.assertEqual(self.call("GET", "/api/settings")[0], 401)
        self.assertEqual(self.call("GET", "/", host="evil.example")[0], 403)
        self.assertEqual(self.call("POST", "/api/login", {"password": PASSWORD}, origin="https://evil.example")[0], 403)
        self.login()
        for options in ({"csrf": False}, {"origin": "https://evil.example"}, {"origin": None}):
            with self.subTest(options=options):
                self.assertEqual(self.call("POST", "/api/settings", {"settings": {}}, **options)[0], 403)
        self.assertEqual(self.call("POST", "/api/logout", {})[0], 200)
        self.assertEqual(self.call("GET", "/api/state")[0], 401)

    def test_public_config_and_export_never_contain_private_credentials(self):
        self.login()
        for path in ("/api/settings", "/api/state", "/watch/viewer-config.json", "/api/viewer/export"):
            status, headers, body = self.call("GET", path)
            self.assertEqual(status, 200, body)
            if path.endswith("export"):
                with zipfile.ZipFile(io.BytesIO(body)) as archive:
                    self.assertIn("viewer-config.json", archive.namelist())
                    self.assertIn("viewer.js", archive.namelist())
                    body = b"\n".join(archive.read(name) for name in archive.namelist())
            for secret in (self.config.values["ingest"]["stream_key"], "private-access-key", "private-secret-key", PASSWORD):
                self.assertNotIn(secret.encode(), body)
        code, _, body = self.call("POST", "/api/key/reveal", {})
        self.assertEqual(code, 200)
        self.assertIn(self.config.values["ingest"]["stream_key"].encode(), body)

    def test_media_types_ranges_cors_and_private_path_rejection(self):
        directory = self.relay.media / ("a" * 32)
        directory.mkdir()
        (directory / "init.mp4").write_bytes(b"0123456789")
        path = f"/media/{directory.name}/init.mp4"
        code, headers, body = self.call("GET", path, origin="https://watch.example.com", headers={"Range": "bytes=2-5"})
        self.assertEqual((code, body), (206, b"2345"))
        self.assertEqual(headers["Content-Type"], "video/mp4")
        self.assertEqual(headers["Content-Range"], "bytes 2-5/10")
        self.assertEqual(headers["Access-Control-Allow-Origin"], "https://watch.example.com")
        self.assertIn("immutable", headers["Cache-Control"])
        self.assertNotIn("Access-Control-Allow-Origin", self.call("GET", path, origin="https://evil.example")[1])
        self.assertEqual(self.call("GET", path, headers={"Range": "bytes=100-"})[0], 416)
        for private in ("/media/../settings.json", "/media/%2e%2e/settings.json", "/settings.json", path + ".tmp"):
            self.assertEqual(self.call("GET", private)[0], 404)
        self.assertEqual(self.call("OPTIONS", path, origin="https://watch.example.com")[0], 204)
        self.assertEqual(self.call("OPTIONS", path, origin="https://evil.example")[0], 403)

    def test_statistics_are_opt_in_and_only_aggregate_counts_are_persisted(self):
        self.assertEqual(self.call("POST", "/api/visit", {"event": "visit"}, origin="https://watch.example.com")[0], 403)
        settings = self.config.snapshot()
        settings["viewer"]["analytics"] = True
        self.config.save(settings)
        code, headers, _ = self.call("POST", "/api/visit", {"event": "visit"}, origin="https://watch.example.com")
        self.assertEqual(code, 200)
        self.assertEqual(headers["Access-Control-Allow-Origin"], "https://watch.example.com")
        self.assertEqual(self.relay.store.stats()["usage"][0]["count"], 1)
        self.assertNotIn("127.0.0.1", str(self.relay.store.stats()["usage"]))
        self.assertEqual(self.call("POST", "/api/visit", {"event": "visit"}, origin="https://evil.example")[0], 403)

    def test_password_change_revokes_sessions_and_server_keys_stay_private(self):
        self.login()
        code, _, _ = self.call("POST", "/api/password", {"current": PASSWORD, "password": "a-new-private-password"})
        self.assertEqual(code, 200)
        self.assertTrue(verify_password("a-new-private-password", Config(self.temporary.name).values["security"]["password_hash"]))
        self.assertEqual(self.call("GET", "/api/settings")[0], 401)

    def test_stream_keys_rotate_and_s3_credentials_can_be_removed(self):
        self.login()
        key = self.config.values["ingest"]["stream_key"]
        self.assertEqual(self.call("POST", "/api/key/rotate", {})[0], 200)
        self.assertNotEqual(self.config.values["ingest"]["stream_key"], key)
        self.assertEqual(self.call("POST", "/api/s3/clear-credentials", {})[0], 200)
        self.assertEqual(self.config.values["s3"]["secret_key"], "")

    def test_r2_selection_round_trips_and_export_uses_public_domain(self):
        self.login()
        self.config.values["s3"].update(enabled=True, endpoint="https://s3.example.com", bucket="old-bucket", public_base_url="https://old.example.com")
        code, _, body = self.call("POST", "/api/settings", {"settings": {"r2": R2_PROFILE, "s3": {"enabled": False}}})
        self.assertEqual(code, 200, body)
        self.assertTrue(Config(self.temporary.name).values["r2"]["enabled"])
        self.assertEqual(self.relay.state()["delivery_provider"], "r2")
        code, _, body = self.call("GET", "/api/settings")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["r2"]["secret_access_key"], "")
        code, _, body = self.call("GET", "/watch/viewer-config.json")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["source_url"], "https://media.example.com/ubuncast-live/live.m3u8")
        self.assertNotIn(R2_PROFILE["secret_access_key"].encode(), body)
        code, _, body = self.call("POST", "/api/settings", {"settings": {
            "s3": {"enabled": True, "access_key": "", "secret_key": ""}, "r2": {"enabled": False}}})
        self.assertEqual(code, 200, body)
        self.assertEqual(self.relay.state()["delivery_provider"], "s3")
        self.assertEqual(self.config.values["s3"]["secret_key"], "private-secret-key")
        self.assertEqual(self.config.values["r2"]["secret_access_key"], R2_PROFILE["secret_access_key"])
        self.assertTrue(self.relay.viewer_config()["source_url"].startswith("https://old.example.com/"))

    def test_r2_connection_test_keeps_the_selected_s3_profile(self):
        self.login()
        values = self.config.snapshot()
        values["r2"].update(R2_PROFILE, enabled=False)
        values["s3"].update(enabled=True, endpoint="https://s3.example.com", bucket="old-bucket", public_base_url="https://old.example.com")
        self.config.save(values)
        with patch("relay.http.S3") as client:
            code, _, body = self.call("POST", "/api/r2/test", {})
            self.assertEqual(code, 200, body)
            self.assertEqual(client.call_args.args[0]["region"], "auto")
            self.assertFalse(client.call_args.args[0]["public_read"])
            client.return_value.test.assert_called_once()
        self.assertFalse(self.config.values["r2"]["enabled"])
        self.assertTrue(self.config.values["s3"]["enabled"])
        self.assertTrue(self.relay.viewer_config()["source_url"].startswith("https://old.example.com/"))

    def test_r2_cors_download_is_ready_for_cloudflare_and_replacement_needs_confirmation(self):
        self.assertEqual(self.call("GET", "/api/r2/cors-template")[0], 401)
        self.login()
        code, headers, body = self.call("GET", "/api/r2/cors-template")
        self.assertEqual(code, 200)
        rules = json.loads(body)
        self.assertIsInstance(rules, list)
        self.assertEqual(rules[0]["AllowedOrigins"], ["https://watch.example.com"])
        self.assertEqual(rules[0]["AllowedMethods"], ["GET", "HEAD"])
        self.assertNotIn(b"arn:aws", body)
        self.assertIn("r2-cors.json", headers["Content-Disposition"])
        self.config.values["r2"].update(R2_PROFILE, enabled=False)
        with patch("relay.http.S3") as client:
            self.assertEqual(self.call("POST", "/api/r2/cors", {})[0], 400)
            client.return_value.cors.assert_not_called()
            self.assertEqual(self.call("POST", "/api/r2/cors", {"replace_existing": True})[0], 200)
            client.return_value.cors.assert_called_once_with("https://watch.example.com")

    def test_r2_keys_can_be_removed_without_removing_s3_keys(self):
        self.login()
        self.config.values["r2"].update(R2_PROFILE)
        code, _, body = self.call("POST", "/api/r2/clear-credentials", {})
        self.assertEqual(code, 200, body)
        self.assertEqual(self.config.values["r2"]["secret_access_key"], "")
        self.assertEqual(self.config.values["r2"]["access_key_id"], "")
        self.assertFalse(self.config.values["r2"]["enabled"])
        self.assertEqual(self.config.values["s3"]["secret_key"], "private-secret-key")


class PageSemanticsTests(unittest.TestCase):
    def test_all_inputs_have_visible_labels_and_no_duplicate_ids(self):
        from html.parser import HTMLParser
        class Page(HTMLParser):
            def __init__(self, text):
                super().__init__()
                self.ids, self.inputs, self.labels, self.tabs = set(), [], set(), []
                self.feed(text)
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if "id" in attrs:
                    assert attrs["id"] not in self.ids, "Duplicate ID: " + attrs["id"]
                    self.ids.add(attrs["id"])
                if tag == "label" and "for" in attrs:
                    self.labels.add(attrs["for"])
                if tag in {"input", "textarea", "select"} and attrs.get("type") != "checkbox":
                    self.inputs.append(attrs)
                if attrs.get("role") == "tab":
                    self.tabs.append(attrs)
        page = Page((ROOT / "web" / "index.html").read_text())
        for node in page.inputs:
            self.assertIn(node.get("id"), page.labels)
        for tab in page.tabs:
            self.assertIn(tab["aria-controls"], page.ids)
        for path in (ROOT / "web" / "dashboard.js", ROOT / "viewer" / "viewer.js"):
            self.assertNotIn("innerHTML", path.read_text())
