"""Recording preferences, mobile-only policy, real Relay → desktop media flow."""
import copy
import json
import queue
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError

from ubuncast.config import DEFAULTS, validate
from ubuncast.media.recording import RecordingSessions, relay_request, relay_state
from ubuncast.media.recording_captions import RecordingCaptions, srt_time


class RecordingPolicyTests(unittest.TestCase):
    def test_config_defaults_and_secure_origin(self):
        values = validate({})
        self.assertFalse(values["remote_recording"]["enabled"])
        values["remote_recording"].update(enabled=True, key="a"*32, relay_url="http://example.com")
        with self.assertRaises(ValueError):
            validate(values)
        values["remote_recording"]["relay_url"] = "https://example.com"
        self.assertTrue(validate(values)["remote_recording"]["enabled"])

    def test_manual_and_phone_override_are_session_specific(self):
        values = copy.deepcopy(DEFAULTS)
        values["remote_recording"].update(enabled=True, auto_start=True, allow_mobile_control=True)
        manager = RecordingSessions(values, ".", queue.Queue())
        manager.observe({"session": "a"*32, "ready": True, "enabled": True, "requested": None})
        self.assertTrue(manager.desired())
        manager.command(False)
        self.assertFalse(manager.desired())
        manager.observe({"session": "a"*32, "ready": True, "enabled": True, "requested": True})
        self.assertTrue(manager.desired())
        manager.observe({"session": "a"*32, "ready": True, "enabled": True, "requested": False})
        self.assertFalse(manager.desired())
        manager.observe({"session": "b"*32, "ready": True, "enabled": True, "requested": None})
        self.assertTrue(manager.desired())
        manager.config["remote_recording"]["allow_mobile_control"] = False
        manager.observe({"session": "b"*32, "ready": True, "enabled": True, "requested": False})
        self.assertTrue(manager.desired())

    def test_srt_segment_offsets_and_track_mux(self):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("FFmpeg is required")
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "Mobile-000001.mkv"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", str(p)], check=True, timeout=10)
            c = RecordingCaptions.__new__(RecordingCaptions)
            c.config = copy.deepcopy(DEFAULTS)
            c.config["remote_recording"]["captions"] = "track"
            c.cues = [{"start": 9.5, "end": 10.7, "text": "First"}, {"start": 11.0, "end": 12.5, "text": "Second"}]
            c.embed(p, 10, 12)
            srt = p.with_suffix(".srt").read_text()
            self.assertIn("00:00:00,000 --> 00:00:00,700", srt)
            self.assertIn("00:00:01,000 --> 00:00:02,000", srt)
            data = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(p)]))
            self.assertEqual({s["codec_type"] for s in data["streams"]}, {"audio", "subtitle"})
            self.assertEqual(srt_time(3601.1), "01:00:01,100")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class RelayIntegrationTests(unittest.TestCase):
    def test_mobile_only_capture_and_phone_stop(self):
        # Tests both projects without Qt or real cameras.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ubuncast-relay"))
        from relay.config import Config
        from relay.runtime import Relay
        from relay.http import WebServer
        from relay.security import hash_password
        import socket
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            conf = Config(root / "relay")
            settings = conf.snapshot()
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            settings["ingest"].update(host="127.0.0.1", port=port)
            settings["mobile"].update(enabled=True, password_hash=hash_password("test-mobile-password"),
                                      desktop_recording_key="r"*32)
            settings["transcode"].update(mode="audio", segment_seconds=1, window_segments=4, retention_seconds=30)
            conf.save(settings)
            relay = Relay(conf)
            server = WebServer(("127.0.0.1", 0), relay)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            procs = []
            values = validate({})
            values["remote_recording"].update(enabled=True, auto_start=True, allow_mobile_control=True,
                relay_url=f"http://127.0.0.1:{server.server_address[1]}", key="r"*32,
                directory=str(root / "recordings"), segment_minutes=1, min_free_mb=128)
            manager = RecordingSessions(values, root, queue.Queue())
            def wait(predicate, timeout=12):
                until = time.monotonic()+timeout
                while time.monotonic() < until:
                    if predicate():
                        return
                    time.sleep(.1)
                self.fail(f"Timed out waiting for recorder: {manager.status()}; relay={relay.input_state()}; files={list(root.rglob('Mobile-*'))}")
            def send(role, frequency):
                profile = settings["ingest" if role == "desktop" else "mobile"]
                url = f"rtmp://127.0.0.1:{port}/{profile['application']}/{profile['stream_key']}"
                p = subprocess.Popen(["ffmpeg", "-v", "error", "-re", "-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=48000",
                                      "-c:a", "aac", "-f", "flv", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                procs.append(p)
                return p
            try:
                relay.start()
                manager.start()
                desktop = send("desktop", 440)
                wait(lambda: relay.active_input and relay.active_input.role == "desktop")
                self.assertFalse(relay_state(values["remote_recording"])["ready"])
                self.assertIsNone(manager.capture)
                with self.assertRaises(HTTPError) as error:
                    relay_request({**values["remote_recording"], "key":"x"*32}, "state")
                self.assertEqual(error.exception.code, 401)
                mobile = send("mobile", 880)
                wait(lambda: relay.active_input and relay.active_input.role == "mobile")
                wait(lambda: manager.status()["state"] == "active")
                source = relay.active_input
                # Simulates the per-WebSocket phone request, verified by Relay tests.
                with relay.lock:
                    source.desktop_recording_requested = False
                wait(lambda: not manager.capture and not manager.retired)
                self.assertFalse(manager.desired())
                files = list((root / "recordings").rglob("Mobile-*.mkv"))
                self.assertTrue(files)
                import numpy as np
                pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(files[0]),
                                               "-f", "f32le", "-ac", "1", "-ar", "8000", "pipe:1"])
                data = np.frombuffer(pcm, dtype="<f4")
                self.assertGreater(data.size, 1000)
                spectrum = np.abs(np.fft.rfft(data))
                hz = np.fft.rfftfreq(data.size, 1/8000)[spectrum.argmax()]
                self.assertAlmostEqual(hz, 880, delta=10)
                with relay.lock:
                    source.desktop_recording_requested = True
                wait(lambda: manager.status()["state"] == "active")
                mobile.terminate()
                mobile.wait(5)
                wait(lambda: relay.active_input and relay.active_input.role == "desktop")
                wait(lambda: not manager.capture and not manager.retired)
                self.assertFalse(relay_state(values["remote_recording"])["ready"])
                self.assertIsNone(desktop.poll())
            finally:
                manager.close()
                for p in procs:
                    if p.poll() is None:
                        p.terminate()
                        p.wait(5)
                server.shutdown()
                server.server_close()
                relay.close()
