"""Adversarial checks for the mobile-only desktop recording boundary."""
import copy
from email.message import Message
import io
import json
from pathlib import Path
import queue
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ubuncast.config import DEFAULTS
from ubuncast.media import recording
from ubuncast.media.recording_captions import RecordingCaptions, clean_cue


class RecordingSecurityTests(unittest.TestCase):
    def test_request_boundary_rejects_unsafe_origin_and_path(self):
        for origin, path, key in (
            ("http://example.org", "state", "a"*32),
            ("https://user@example.org", "state", "a"*32),
            ("https://example.org", "../settings", "a"*32),
            ("https://example.org", "stream/" + "a"*32 + "?key=x", "a"*32),
            ("https://example.org", "state", "bad\r\nkey"),
        ):
            with self.subTest(origin=origin, path=path), patch.object(recording, "build_opener") as opener:
                with self.assertRaises(ValueError):
                    recording.relay_request({"relay_url": origin, "key": key}, path)
                opener.assert_not_called()

    def test_state_rejects_oversized_ambiguous_and_inconsistent_payloads(self):
        for body in (
            b"x"*8193,
            b'{"ready":false,"ready":true,"enabled":true,"session":""}',
            b'{"ready":true,"enabled":true,"session":""}',
            b'{"ready":false,"enabled":true,"session":"","requested":true}',
        ):
            with self.subTest(body=body[:80]):
                data = io.BytesIO(body)
                data.headers = Message()
                data.headers["Content-Type"] = "application/json"
                with patch.object(recording, "relay_request", return_value=data):
                    with self.assertRaises(ValueError):
                        recording.relay_state({})

    def test_unreachable_state_stops_capture(self):
        config = copy.deepcopy(DEFAULTS)
        config["remote_recording"].update(enabled=True, auto_start=True)
        manager = recording.RecordingSessions(config, ".", queue.Queue())
        manager.session, manager.ready = "a"*32, True
        manager.capture = Mock(session=manager.session)
        manager.capture.finished_media.is_set.return_value = False
        def fail(_):
            manager.halt.set()
            manager.wake.set()
            raise PermissionError()
        with patch.object(recording, "relay_state", side_effect=fail):
            manager.run()
        manager.capture.stop.assert_called_once()
        self.assertFalse(manager.ready)

    def test_failed_directory_resolves_to_completed_attempt(self):
        config = copy.deepcopy(DEFAULTS)
        results = queue.Queue()
        with patch.object(Path, "resolve", side_effect=OSError("bad directory")):
            capture = recording.MobileCapture(config, ".", "a"*32, results)
            capture.thread.join(3)
        self.assertTrue(capture.finished_media.is_set())
        self.assertEqual(capture.state, "failed")
        self.assertEqual(results.get_nowait()[0], "error")

    def test_caption_markup_and_timing_injection(self):
        cue = clean_cue({"start": 0, "end": 1, "text": "Hi\n\n99\n00:00:00,000 --> 00:00:01,000\n{\\pos(1,1)}<b>"})
        self.assertNotIn("\n", cue["text"])
        for value in ("-->", "{", "}", "\\", "<", ">"):
            self.assertNotIn(value, cue["text"])
        self.assertIsNone(clean_cue({"start": float("nan"), "end": 1, "text": "x"}))
        self.assertLessEqual(len(clean_cue({"start": 0, "end": 1, "text": "x"*1000})["text"]), 512)

    def test_caption_disk_reserve_and_symlink_preserve_raw_bytes(self):
        captions = RecordingCaptions.__new__(RecordingCaptions)
        captions.config = copy.deepcopy(DEFAULTS)
        captions.config["remote_recording"]["captions"] = "sidecar"
        captions.cues = [{"start": 0, "end": 1, "text": "Safe"}]
        with tempfile.TemporaryDirectory() as directory:
            media = Path(directory) / "Mobile-000000.mkv"
            media.write_bytes(b"original")
            subtitle = media.with_suffix(".srt")
            with patch("ubuncast.media.recording_captions.shutil.disk_usage", return_value=SimpleNamespace(free=0)):
                with self.assertRaises(RuntimeError):
                    captions.embed(media, 0, 1)
            self.assertFalse(subtitle.exists())
            victim = Path(directory) / "private.txt"
            victim.write_bytes(b"untouched")
            subtitle.symlink_to(victim)
            with self.assertRaises(ValueError):
                captions.embed(media, 0, 1)
            self.assertEqual(victim.read_bytes(), b"untouched")
            self.assertEqual(media.read_bytes(), b"original")
