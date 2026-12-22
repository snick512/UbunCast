"""Regression cases for the December 22 live-publishing security review."""

import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from relay.audience_captions import AudienceCaptions, Segment, recognize
from relay.config import DEFAULTS
from relay.media_files import read_media_file
from relay.mobile_http import control
from relay.s3 import Publisher, S3, references
from relay.security import hash_password
from relay.store import Store
from relay.websocket import WebSocket, WebSocketError
from tests.helpers import FakeS3, PASSWORD
from tests import test_http_viewer as http
from tests.test_mobile_websocket import frame
from tests.test_s3 import PLAYLIST


class RequestAuditTests(unittest.TestCase):
    def test_control_rejects_ambiguous_and_unbounded_json(self):
        for text in ('{"event":"stop","event":"ping"}', '{"event":"ping","n":NaN}',
                     '{"event":"ping","n":1e999}', '{"nested":{"x":1,"x":2}}',
                     '{"nested":' + '[' * 40 + '0' + ']' * 40 + '}',
                     '[]', '{"event":"ping","extra":"' + 'x' * 4096 + '"}'):
            with self.subTest(text=text[:60]), self.assertRaises(ValueError):
                control(text)
        self.assertEqual(control('{"event":"desktop_recording","enabled":true}'),
                         {"event": "desktop_recording", "enabled": True})

    def test_control_size_rejected_before_frame_mask_or_payload(self):
        # No mask or body follows: reaching either would produce EOFError.
        header = b"\x81\xfe" + struct.pack(">H", 4097)
        with self.assertRaises(WebSocketError) as exc:
            WebSocket(io.BytesIO(header), io.BytesIO()).receive()
        self.assertEqual(exc.exception.code, 1009)
        fragmented = frame(b"x" * 4096, opcode=1, final=False) + b"\x80\x81"
        with self.assertRaises(WebSocketError) as exc:
            WebSocket(io.BytesIO(fragmented), io.BytesIO()).receive()
        self.assertEqual(exc.exception.code, 1009)


class HTTPAuditTests(unittest.TestCase):
    setUp = http.HTTPTests.setUp
    tearDown = http.HTTPTests.tearDown
    call = http.HTTPTests.call
    login = http.HTTPTests.login

    def test_https_public_host_rejects_matching_cleartext_origin(self):
        self.config.save(self.config.patched({"server": {"public_url": "https://relay.example.com"}}))
        self.assertEqual(self.call("POST", "/api/login", {"password": PASSWORD},
                                  host="relay.example.com", origin="http://relay.example.com")[0], 403)
        self.assertEqual(self.call("POST", "/api/login", {"password": PASSWORD},
                                  host="relay.example.com", origin="https://relay.example.com")[0], 200)

    def test_queued_admin_login_cannot_use_rotated_password(self):
        original = self.server.sessions.login
        def rotate_then_login(*args):
            settings = self.config.snapshot()
            settings["security"]["password_hash"] = hash_password("new-admin-password")
            self.config.save(settings)
            self.server.sessions.revoke()
            return original(*args)
        with patch.object(self.server.sessions, "login", side_effect=rotate_then_login):
            self.assertEqual(self.call("POST", "/api/login", {"password": PASSWORD})[0], 403)
        self.assertFalse(self.server.sessions.items)
        self.assertEqual(self.call("POST", "/api/login", {"password": "new-admin-password"})[0], 200)

    def test_queued_mobile_login_cannot_use_rotated_password_or_disabled_policy(self):
        self.config.save(self.config.patched({"mobile": {"enabled": True,
            "network_mode": "private", "password_hash": hash_password("old-mobile-password")}}))
        original = self.server.mobile_sessions.login
        for changes, supplied in (({"password_hash": hash_password("new-mobile-password")},
                                   "old-mobile-password"), ({"enabled": False}, "new-mobile-password")):
            def change_then_login(*args):
                self.config.save(self.config.patched({"mobile": changes}))
                self.server.mobile_sessions.revoke()
                return original(*args)
            with patch.object(self.server.mobile_sessions, "login", side_effect=change_then_login):
                self.assertEqual(self.call("POST", "/api/mobile/login", {"password": supplied})[0], 403)
            self.assertFalse(self.server.mobile_sessions.items)


class MediaAuditTests(unittest.TestCase):
    def test_read_rejects_symlinks_fifo_traversal_and_oversize(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            session = root / ("a" * 32)
            session.mkdir()
            private = root / "private.txt"
            private.write_text("private")
            (session / "linked").symlink_to(private)
            (root / "linked-session").symlink_to(session, target_is_directory=True)
            os.mkfifo(session / "fifo")
            (session / "big").write_bytes(b"12345")
            for directory, name, limit in ((session, "linked", 100), (session, "fifo", 100),
                                           (session, "big", 4), (session, "../private.txt", 100),
                                           (root / "linked-session", "big", 100)):
                with self.subTest(name=name), self.assertRaises((OSError, ValueError)):
                    read_media_file(directory, name, limit)
            self.assertEqual(read_media_file(session, "big", 5), b"12345")

    def test_s3_never_uploads_a_symlink_target(self):
        with FakeS3() as service, tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / ("a" * 32)
            directory.mkdir()
            secret = root / "secret.txt"
            secret.write_text("do not upload")
            (directory / "init.mp4").write_bytes(b"init")
            (directory / "segment_000000001.m4s").symlink_to(secret)
            store = Store(root, DEFAULTS["database"])
            try:
                publisher = Publisher(service.settings, store)
                with self.assertRaises(OSError):
                    publisher.sync(directory, PLAYLIST, {"live": True})
                self.assertNotIn(b"do not upload", service.objects.values())
                self.assertFalse(any(name.endswith(("m3u8", "m4s")) for name in service.objects))
            finally:
                store.close()

    def test_playlist_limit_and_remote_cache_policy(self):
        for playlist in ("x" * 131073, PLAYLIST + "segment_000000001.m4s\n",
                         PLAYLIST + "".join(f"segment_{i}.m4s\n" for i in range(100))):
            with self.assertRaises(ValueError):
                references(playlist)
        with FakeS3() as service:
            client = S3(service.settings)
            client.put("live/a.vtt", b"WEBVTT", "text/vtt")
            self.assertEqual(service.metadata["/relay-tests/live/a.vtt"]["Cache-Control"],
                             "public, max-age=30, must-revalidate")

    def test_recognition_rejects_symlink_before_launching_decoder(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "init.mp4").write_bytes(b"init")
            (directory / "segment_7.m4s").symlink_to(directory / "init.mp4")
            with patch("relay.audience_captions.subprocess.run") as run, self.assertRaises(OSError):
                recognize(directory, [Segment(7, "segment_7.m4s", 2)], None, "en")
            run.assert_not_called()

    def test_caption_diagnostics_exclude_unexpected_text_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            captions = AudienceCaptions(root, DEFAULTS["audience_captions"], DEFAULTS["transcode"],
                                        root, start_worker=False)
            (root / "caption-worker-metrics.json").write_text(json.dumps({
                "stage": "recognized", "sequence": 1, "cues": 2, "audio_seconds": float("nan"),
                "error_type": "private raw message", "transcript": "private speech"}))
            self.assertEqual(captions.diagnostics()["worker"], {"sequence": 1, "cues": 2, "stage": "recognized"})
