import json
import subprocess
import unittest

from relay.http import Handler
from relay.mobile import Bridge, command
from relay.security import hash_password
from tests import test_http_viewer as http_fixtures
from tests.helpers import until
from tests.test_mobile_stacking import enable, feed
from tests.test_mobile_websocket import frame
from tests.test_recording import ready
from tests.test_rtmp_media import FFMPEG, decode_playlist, memory_relay, memory_publisher, flv_fixture


PASSWORD = "mobile-publish-password"


def browser_fixture(container="mp4", audio=False, size="320x180"):
    args = ["ffmpeg", "-v", "error", "-nostdin"]
    if not audio:
        args += ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate=15"]
    args += ["-f", "lavfi", "-i", "sine=frequency=820:sample_rate=48000", "-t", "6"]
    if container == "mp4":
        if not audio:
            args += ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-g", "15"]
        args += ["-c:a", "aac", "-movflags", "+frag_keyframe+empty_moov+default_base_moof", "-frag_duration", "1000000", "-f", "mp4"]
    else:
        if not audio:
            args += ["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-threads", "1", "-g", "15"]
        args += ["-c:a", "libopus", "-f", "webm", "-live", "1", "-cluster_time_limit", "1000"]
    return subprocess.run(args + ["pipe:1"], capture_output=True, check=True, timeout=15).stdout


@unittest.skipUnless(FFMPEG, "FFmpeg / ffprobe are required")
class BrowserMediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mp4, cls.webm = browser_fixture(), browser_fixture("webm")
        cls.audio = browser_fixture(audio=True)

    def test_safari_mp4_and_android_webm_both_produce_decodable_hls_and_mp4(self):
        for mime, data in (("video/mp4", self.mp4), ("video/webm;codecs=vp8,opus", self.webm), ("audio/mp4", self.audio)):
            with self.subTest(mime=mime), memory_relay() as relay:
                enable(relay)
                settings = relay.config.snapshot()
                settings["recording"].update(mode="auto", min_free_mb=0)
                relay.config.save(settings)
                bridge = Bridge(relay, mime, mime.startswith("audio/"), lambda: None)
                try:
                    for start in range(0, len(data), 32768):
                        bridge.offer(data[start:start + 32768])
                    until(lambda: relay.input_state()["active"] == "mobile" and relay.job and (relay.job.directory / "stream.m3u8").exists())
                    job, identity = relay.job, relay.recordings.current.row["id"]
                    expected = {"aac"} if mime.startswith("audio/") else {"h264", "aac"}
                    self.assertEqual(decode_playlist(job.directory / "stream.m3u8"), expected)
                finally:
                    bridge.close()
                self.assertFalse(relay.input_state()["mobile"])
                ready(relay, identity)
                self.assertEqual(decode_playlist(relay.recordings.download(identity)), expected)

    def test_camera_orientation_is_bounded_and_preserves_display_aspect(self):
        with memory_relay() as relay:
            settings = relay.config.snapshot()["mobile"]
            settings["height"] = 480
            for orientation, source, expected in (
                ("landscape", self.mp4, (832, 468, "16:9")),
                ("portrait", self.mp4, (270, 480, "9:16")),
                ("landscape", browser_fixture(size="180x320"), (832, 468, "16:9")),
                ("portrait", self.webm, (270, 480, "9:16")),
            ):
                with self.subTest(orientation=orientation, expected=expected):
                    mime = "video/webm" if source is self.webm else "video/mp4"
                    encoded = subprocess.run(command(settings, mime, False, orientation, 1080),
                                             input=source, capture_output=True, check=True, timeout=15).stdout
                    probe = subprocess.run(
                        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", "-f", "flv", "pipe:0"],
                        input=encoded, capture_output=True, check=True, timeout=10)
                    video = next(stream for stream in json.loads(probe.stdout)["streams"] if stream["codec_type"] == "video")
                    self.assertEqual((video["width"], video["height"], video["display_aspect_ratio"]), expected)
            for orientation, height in (("invalid", 480), ([], 480), ("portrait", True),
                                        ("portrait", 100000), ("portrait", "480")):
                with self.subTest(orientation=orientation, height=height), self.assertRaises(ValueError):
                    command(settings, "video/mp4", False, orientation, height)

    def test_portrait_bridge_reaches_hls_and_relay_recording(self):
        with memory_relay() as relay:
            enable(relay)
            settings = relay.config.snapshot()
            settings["recording"].update(mode="auto", min_free_mb=0)
            relay.config.save(settings)
            bridge = Bridge(relay, "video/mp4", False, lambda: None, orientation="portrait", video_height=480)
            try:
                for start in range(0, len(self.mp4), 32768):
                    bridge.offer(self.mp4[start:start + 32768])
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                job, identity = relay.job, relay.recordings.current.row["id"]
                self.assertEqual(decode_playlist(job.directory / "stream.m3u8"), {"h264", "aac"})
                result = subprocess.run(
                    ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json",
                     str(job.directory / "stream.m3u8")], capture_output=True, check=True, timeout=10)
                video = json.loads(result.stdout)["streams"][0]
                self.assertLess(video["width"], video["height"])
                self.assertEqual(video["display_aspect_ratio"], "9:16")
            finally:
                bridge.close()
            ready(relay, identity)
            result = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json",
                 str(relay.recordings.download(identity))], capture_output=True, check=True, timeout=10)
            video = json.loads(result.stdout)["streams"][0]
            self.assertEqual((video["width"], video["height"], video["display_aspect_ratio"]), (126, 224, "9:16"))

    def test_browser_format_and_upload_rate_are_bounded(self):
        with memory_relay() as relay:
            enable(relay)
            with self.assertRaises(ValueError):
                command(relay.config.values["mobile"], "file:///etc/passwd", False)
            bridge = Bridge(relay, "video/mp4", False, lambda: None)
            try:
                bridge.credit = 0
                with self.assertRaisesRegex(ValueError, "rate limit"):
                    bridge.offer(bytes(2 * 1024 * 1024))
                self.assertIsNone(relay.job, "No media should replace the program before it is valid.")
            finally:
                bridge.close()


class MobileHTTPTests(unittest.TestCase):
    call = http_fixtures.HTTPTests.call
    login = http_fixtures.HTTPTests.login

    def setUp(self):
        http_fixtures.HTTPTests.setUp(self)
        enable(self.relay)

    def tearDown(self):
        self.relay.receiver = None
        http_fixtures.HTTPTests.tearDown(self)

    def mobile_login(self):
        code, headers, body = self.call("POST", "/api/mobile/login", {"password": PASSWORD})
        self.assertEqual(code, 200, body)
        self.cookie = headers["Set-Cookie"].split(";")[0]
        self.csrf = json.loads(body)["csrf"]
        return headers

    def test_mobile_credentials_cannot_open_administrator_apis(self):
        headers = self.mobile_login()
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("Path=/api/mobile", headers["Set-Cookie"])
        self.assertEqual(self.call("GET", "/api/mobile/state")[0], 200)
        self.assertEqual(self.call("GET", "/api/settings")[0], 401)
        self.assertEqual(self.call("POST", "/api/mobile-admin/settings", {"settings": {"enabled": False}})[0], 403)
        self.assertEqual(self.call("POST", "/api/mobile/logout", {}, csrf=False)[0], 403)
        self.assertEqual(self.call("POST", "/api/mobile/logout", {}, origin="https://evil.example")[0], 403)
        self.assertEqual(self.call("POST", "/api/mobile/logout", {})[0], 200)
        self.assertEqual(self.call("GET", "/api/mobile/state")[0], 401)

    def test_logout_is_scoped_to_its_own_browser_publisher(self):
        self.mobile_login()
        first = self.cookie, self.csrf
        self.relay.receiver = object()
        owner = self.cookie.split("=", 1)[1]
        source = self.relay.begin("mobile", owner=owner)
        source.desktop_recording_requested = True
        self.mobile_login()
        state = json.loads(self.call("GET", "/api/mobile/state")[2])
        self.assertIsNone(state["desktop_recording"]["requested"])
        self.assertNotIn("session", state["desktop_recording"])
        self.assertEqual(self.call("POST", "/api/mobile/logout", {})[0], 200)
        self.assertIs(self.relay.inputs["mobile"], source)
        self.cookie, self.csrf = first
        self.assertEqual(self.call("POST", "/api/mobile/logout", {})[0], 200)
        self.assertNotIn("mobile", self.relay.inputs)
        self.mobile_login()
        native = self.relay.begin("mobile")
        self.assertEqual(self.call("POST", "/api/mobile/logout", {})[0], 200)
        self.assertIs(self.relay.inputs["mobile"], native)
        self.relay.end(native)

    def test_invalid_orientation_is_rejected_before_claiming_mobile_slot(self):
        self.mobile_login()
        self.relay.receiver = object()
        setup = frame(json.dumps({"event": "start", "csrf": self.csrf, "mime": "video/mp4",
                                  "audio_only": False, "orientation": "invalid"}).encode(), opcode=1)
        response = self.websocket(setup)
        self.assertIn(b"orientation must be", response)
        self.assertNotIn("mobile", self.relay.inputs)

    def test_revoked_session_cannot_start_bridge_after_upgrade(self):
        from unittest.mock import patch
        self.mobile_login()
        startup = json.dumps({"event": "start", "csrf": self.csrf, "mime": "video/mp4", "audio_only": False})
        def receive(_):
            self.server.mobile_sessions.revoke()
            return startup
        with patch("relay.mobile_http.WebSocket.receive", receive), patch("relay.mobile_http.Bridge") as bridge:
            response = self.websocket(b"")
        bridge.assert_not_called()
        self.assertIn(b"Sign in", response)
        self.assertFalse(self.relay.inputs)

    def test_rotation_discards_tap_and_resets_phone_request(self):
        from relay.desktop_recording import Subscription
        self.login()
        self.relay.receiver = object()
        source = self.relay.begin("mobile")
        source.desktop_recording_requested = True
        tap = Subscription()
        tap.offer(source, 8, 0, b"audio", False, True)
        source.desktop_subscribers.add(tap)
        self.assertGreater(tap.size, 0)
        self.assertEqual(self.call("POST", "/api/desktop-recording-admin/enable", {})[0], 200)
        self.assertIsNone(source.desktop_recording_requested)
        self.assertIsNone(tap.read(0))
        self.assertEqual(tap.size, 0)
        self.assertIs(self.relay.inputs["mobile"], source)
        self.assertEqual(self.call("POST", "/api/mobile-admin/settings",
                                  {"settings": {"desktop_recording_key": "x"*32}})[0], 400)
        self.relay.end(source)

    def test_tap_enforces_exact_packet_bound(self):
        from relay.desktop_recording import Subscription
        from types import SimpleNamespace
        source = SimpleNamespace(headers={})
        tap = Subscription()
        for _ in range(4095):
            tap.offer(source, 8, 0, b"audio", False, True)
        self.assertEqual(len(tap.items), 4096)
        tap.offer(source, 8, 0, b"audio", False, True)
        self.assertTrue(tap.closed)
        self.assertEqual(len(tap.items), 4096)

    def test_desktop_recording_key_is_scoped_and_revocable(self):
        self.login()
        code, _, body = self.call("POST", "/api/desktop-recording-admin/enable", {})
        self.assertEqual(code, 200)
        key = json.loads(body)["key"]
        self.assertNotIn(key.encode(), self.call("GET", "/api/settings")[2])
        self.cookie = self.csrf = ""
        auth = {"Authorization": "Bearer " + key}
        self.assertEqual(self.call("GET", "/api/desktop-recording/state", headers=auth)[0], 200)
        self.assertEqual(self.call("GET", "/api/settings", headers=auth)[0], 401)
        self.assertEqual(self.call("GET", "/api/desktop-recording/state")[0], 401)
        self.assertEqual(self.call("GET", "/api/desktop-recording/stream/" + "0"*32, headers=auth)[0], 409)
        self.login()
        self.assertEqual(self.call("POST", "/api/desktop-recording-admin/disable", {})[0], 200)
        self.assertEqual(self.call("GET", "/api/desktop-recording/state", headers=auth)[0], 401)

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_phone_recording_requests_are_acknowledged_on_publisher_socket(self):
        self.mobile_login()
        settings = self.config.snapshot()
        settings["mobile"]["desktop_recording_key"] = "r"*32
        self.config.save(settings)
        self.relay.receiver = object()
        setup = frame(json.dumps({"event": "start", "csrf": self.csrf, "mime": "video/webm", "audio_only": False}).encode(), opcode=1)
        wire = setup + frame(b'{"event":"desktop_recording","enabled":true}', opcode=1)
        wire += frame(b'{"event":"desktop_recording","enabled":false}', opcode=1)
        response = self.websocket(wire)
        self.assertIn(b'"requested":true', response)
        self.assertIn(b'"requested":false', response)
        self.assertFalse(self.relay.inputs)

    def test_mobile_password_throttle_and_network_spoofing(self):
        for _ in range(5):
            self.assertEqual(self.call("POST", "/api/mobile/login", {"password": "wrong"})[0], 403)
        self.assertEqual(self.call("POST", "/api/mobile/login", {"password": PASSWORD})[0], 403)
        self.assertEqual(self.call("POST", "/api/mobile/login", {"password": PASSWORD},
                                  headers={"X-Forwarded-For": "10.66.0.2"})[0], 403)

    def test_public_https_loopback_proxy_cannot_silently_masquerade_as_a_lan_client(self):
        settings = self.config.snapshot()
        settings["server"]["public_url"] = "https://relay.example.com"
        self.config.save(settings)
        options = dict(host="relay.example.com", origin="https://relay.example.com")
        self.assertEqual(self.call("POST", "/api/mobile/login", {"password": PASSWORD}, **options)[0], 403)
        settings["mobile"]["trusted_proxies"] = "127.0.0.1/32"
        self.config.save(settings)
        self.assertEqual(self.call("POST", "/api/mobile/login", {"password": PASSWORD}, **options)[0], 403)
        code, headers, body = self.call("POST", "/api/mobile/login", {"password": PASSWORD},
            headers={"X-Forwarded-For": "10.66.0.2"}, **options)
        self.assertEqual(code, 200, body)
        self.assertIn("Secure", headers["Set-Cookie"])

    def test_admin_can_update_mobile_policy_and_secrets_stay_private(self):
        self.login()
        code, _, body = self.call("POST", "/api/mobile-admin/settings", {"settings": {"network_mode": "allowlist", "allowed_networks": "10.66.0.0/24"}})
        self.assertEqual(code, 200, body)
        settings = json.loads(self.call("GET", "/api/settings")[2])
        self.assertEqual(settings["mobile"]["password_hash"], "")
        self.assertEqual(settings["mobile"]["stream_key"], "")
        self.assertNotIn(PASSWORD.encode(), self.call("GET", "/api/state")[2])
        self.assertEqual(self.call("POST", "/api/mobile/login", {"password": PASSWORD})[0], 403)
        code, _, body = self.call("POST", "/api/mobile-admin/reveal", {})
        self.assertEqual(code, 200)
        self.assertIn(b"/mobile", body)

    @unittest.skipUnless(FFMPEG, "FFmpeg / ffprobe are required")
    def test_live_policy_disable_returns_to_desktop_without_closing_its_connection(self):
        self.relay.receiver = object()
        mobile = self.config.values["mobile"]
        video = flv_fixture()
        with memory_publisher(self.relay, video) as (desktop_sock, desktop_connection):
            until(lambda: self.relay.job and (self.relay.job.directory / "stream.m3u8").exists())
            desktop_source = desktop_connection.job
            with memory_publisher(self.relay, video, key=mobile["stream_key"], app=mobile["application"]):
                until(lambda: self.relay.input_state()["active"] == "mobile")
                self.login()
                code, _, body = self.call("POST", "/api/mobile-admin/settings", {"settings": {"enabled": False}})
                self.assertEqual(code, 200, body)
                self.assertEqual(self.relay.input_state()["active"], "desktop")
                self.assertIs(self.relay.inputs["desktop"], desktop_source)
                self.assertFalse(desktop_source.ended)
                feed(desktop_sock, video, 20000, b"live")
                until(lambda: (self.relay.job.directory / "stream.m3u8").exists())
                self.assertEqual(decode_playlist(self.relay.job.directory / "stream.m3u8"), {"h264", "aac"})

    def test_camera_permission_policy_and_mobile_page_are_separate_from_dashboard(self):
        code, headers, body = self.call("GET", "/broadcast/")
        self.assertEqual(code, 200)
        self.assertIn("camera=(self)", headers["Permissions-Policy"])
        self.assertIn("ws://127.0.0.1:8788", headers["Content-Security-Policy"])
        self.assertIn(b"playsinline", body)
        self.assertIn(b"Mobile publishing password", body)
        self.assertIn("camera=()", self.call("GET", "/")[1]["Permissions-Policy"])
        self.assertEqual(self.call("GET", "/broadcast/../config.py")[0], 404)
        self.assertEqual(self.call("GET", "/broadcast/broadcast.js")[0], 200)

    def websocket(self, wire, *, key="dGhlIHNhbXBsZSBub25jZQ==", origin="http://127.0.0.1:8788", headers=None, upgrade=True):
        fields = {"Host": "127.0.0.1:8788", "Connection": "Upgrade" if upgrade else "close",
                  "Sec-WebSocket-Version": "13", "Sec-WebSocket-Protocol": "ubuncast.broadcast.v1",
                  "Sec-WebSocket-Key": key, "Cookie": self.cookie, "Origin": origin}
        if upgrade:
            fields["Upgrade"] = "websocket"
        fields.update(headers or {})
        request = ("GET /api/mobile/socket HTTP/1.1\r\n" +
                   "".join(f"{key}: {value}\r\n" for key, value in fields.items()) + "\r\n").encode()
        transport = http_fixtures.HTTPTransport(request + wire)
        Handler(transport, ("127.0.0.1", 1000), self.server)
        return bytes(transport.sent)

    def test_websocket_requires_origin_and_first_message_security_token(self):
        self.mobile_login()
        response = self.websocket(b"", origin="https://evil.example")
        self.assertTrue(response.startswith(b"HTTP/1.0 401"))
        response = self.websocket(frame(json.dumps({"event": "start", "csrf": "wrong", "mime": "video/mp4", "audio_only": False}).encode(), opcode=1))
        self.assertTrue(response.startswith(b"HTTP/1.1 101"))
        self.assertIn(b"security token", response)
        self.assertFalse(self.relay.inputs)

    def test_proxy_stripping_upgrade_is_reported_in_administrator_activity(self):
        self.mobile_login()
        response = self.websocket(b"", upgrade=False)
        self.assertTrue(response.startswith(b"HTTP/1.0 400"))
        events = self.relay.store.events("Mobile WebSocket upgrade rejected")
        self.assertEqual(len(events), 1)
        self.assertIn("Upgrade", events[0]["message"])
        self.assertNotIn(self.cookie, events[0]["message"])
        self.assertNotIn(self.csrf, events[0]["message"])
        self.assertFalse(self.relay.inputs)

    @unittest.skipUnless(FFMPEG, "FFmpeg / ffprobe are required")
    def test_actual_websocket_media_is_converted_and_published(self):
        self.mobile_login()
        self.relay.receiver = object()
        media = browser_fixture("webm")
        setup = frame(json.dumps({"event": "start", "csrf": self.csrf, "mime": "video/webm", "audio_only": False}).encode(), opcode=1)
        wire = setup + b"".join(frame(media[start:start + 32768]) for start in range(0, len(media), 32768))
        wire += frame(b'{"event":"stop"}', opcode=1)
        response = self.websocket(wire, headers={"Content-Length": "0"})
        self.assertTrue(response.startswith(b"HTTP/1.1 101"))
        self.assertIn(b'"event":"ready"', response)
        self.assertIn(b'"event":"stopped"', response)
        self.assertFalse(self.relay.inputs)
        self.assertEqual(decode_playlist(self.relay.latest.directory / "stream.m3u8"), {"h264", "aac"})
