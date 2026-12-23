"""Standalone relay Whisper server settings, secret handling and worker startup."""
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from relay.audience_captions import AudienceCaptions, worker, parse_playlist, recognize, probe_capture
from relay.config import Config, DEFAULTS, validate
from relay.whisper_api import WHISPER_DEFAULTS, WhisperAPI
from tests.helpers import until
from tests.test_rtmp_media import FFMPEG, flv_fixture, memory_relay, memory_publisher


class WhisperServerTests(unittest.TestCase):
    def test_server_model_and_language_persist_without_local_model_restrictions(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            self.assertEqual(config.snapshot()["whisper"], WHISPER_DEFAULTS)
            candidate = config.patched({"whisper": {"backend": "server", "api_url": "http://192.168.1.4:8000/v1",
                                                   "api_key": "private-relay-token", "api_model": "custom/french-model"},
                                        "audience_captions": {"language": "fr"}})
            config.save(candidate)
            self.assertEqual(Config(directory).snapshot()["whisper"]["api_model"], "custom/french-model")
            self.assertEqual(config.public()["whisper"]["api_key"], "")
            self.assertTrue(config.public()["whisper"]["api_key_configured"])
            self.assertNotIn("private-relay-token", config.redact("failure private-relay-token"))
            self.assertEqual(config.patched({"whisper": {"api_key": ""}})["whisper"]["api_key"], "private-relay-token")
            config.save(config.patched({"whisper": {"api_key": None}}))
            self.assertFalse(config.public()["whisper"]["api_key_configured"])
            with self.assertRaises(ValueError):
                config.patched({"whisper": {"backend": "local"}})

    def test_bad_api_settings_are_rejected(self):
        for changes in ({"api_url": "file:///tmp/model"}, {"api_key": "key\rheader"}, {"api_timeout": 0},
                        {"api_timeout": True}, {"backend": "other"}, {"api_model": ""}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate({"whisper": {**WHISPER_DEFAULTS, "backend": "server", **changes}})

    def test_worker_receives_api_key_through_stdin_not_process_arguments(self):
        class Pipe(io.BytesIO):
            def close(self): pass
        pipe = Pipe()
        process = SimpleNamespace(stdin=pipe)
        options = {**DEFAULTS["audience_captions"], "whisper": {**WHISPER_DEFAULTS, "backend": "server", "api_key": "private-pipe-token"}}
        with tempfile.TemporaryDirectory() as directory, patch("relay.audience_captions.subprocess.Popen", return_value=process) as spawn:
            AudienceCaptions(Path(directory), options, DEFAULTS["transcode"], Path(directory))
        self.assertNotIn("private-pipe-token", repr(spawn.call_args))
        self.assertEqual(json.loads(pipe.getvalue()), options)

    def test_server_worker_initializes_without_faster_whisper(self):
        options = {**DEFAULTS["audience_captions"], "whisper": {**WHISPER_DEFAULTS, "backend": "server"}}
        with tempfile.TemporaryDirectory() as directory, patch.dict("sys.modules", {"faster_whisper": None}), patch("relay.audience_captions.time.sleep", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                worker(Path(directory), options, Path(directory))
            self.assertEqual(Path(directory, "caption-status").read_text(), "listening")

    def test_dashboard_exposes_labeled_setup_and_model_controls(self):
        root = Path(__file__).resolve().parents[1] / "relay/web"
        html = (root / "index.html").read_text()
        script = (root / "dashboard.js").read_text()
        for identifier in ("whisper-backend", "whisper-url", "whisper-key", "whisper-model", "whisper-timeout"):
            self.assertIn(f'for="{identifier}"', html)
            self.assertIn(f'id="{identifier}"', html)
        self.assertIn('data-setting="whisper.api_model" list="whisper-models"', html)
        self.assertIn("set(changes,'whisper.api_key',null)", script)

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_caption_probe_uses_selected_api_model_without_local_dependencies(self):
        with memory_relay(audio=True) as relay:
            settings = relay.config.snapshot()
            settings["whisper"].update(backend="server", api_model="custom/probe-model", api_key="private-probe-token")
            settings["audience_captions"].update(enabled=True, source="all", speech_window=2, delay_seconds=0)
            relay.config.save(settings)
            with memory_publisher(relay, flv_fixture(audio=True)):
                until(lambda: relay.job and (relay.job.directory / "encoder.m3u8").exists())
                until(lambda: (relay.maintain_once() or relay.public_status()["live"]))
                before = relay.config.path.read_bytes()
                with patch.object(WhisperAPI, "transcribe", return_value=(iter([SimpleNamespace(start=.1, end=.5, text="private speech")]), None)), patch.dict("sys.modules", {"numpy": None, "faster_whisper": None}):
                    result = probe_capture(relay.config.directory)
                self.assertEqual(result["model"], "custom/probe-model")
                self.assertEqual(result["cues"], 1)
                self.assertNotIn("private speech", json.dumps(result))
                self.assertNotIn("private-probe-token", json.dumps(result))
                self.assertEqual(relay.config.path.read_bytes(), before)

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_real_hls_audio_uses_api_without_numpy_and_preserves_media_clock(self):
        with memory_relay(audio=True) as relay:
            with memory_publisher(relay, flv_fixture(audio=True)):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                job = relay.job
                def completed():
                    return len(parse_playlist((job.directory / "stream.m3u8").read_text())[1]) >= 2
                until(completed)
                _, segments = parse_playlist((job.directory / "stream.m3u8").read_text())
                client = WhisperAPI({**WHISPER_DEFAULTS, "backend": "server", "api_model": "test/model"})
                client.opener = Mock()
                client.opener.open.side_effect = lambda *a, **k: io.BytesIO(b'{"segments":[{"start":0.1,"end":0.5,"text":"API caption"}]}')
                with patch.dict("sys.modules", {"numpy": None, "faster_whisper": None}):
                    earlier, _ = recognize(job.directory, segments[:1], client, "en")
                    later, cues = recognize(job.directory, segments[1:2], client, "en")
                self.assertGreater(later, earlier)
                self.assertEqual(cues, [(.1, .5, "API caption")])
                self.assertIn(b'name="model"\r\n\r\ntest/model', client.opener.open.call_args.args[0].data)
