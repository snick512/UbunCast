"""Real FFmpeg encodes, live mixer controls and replay exports, using synthetic inputs."""

import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

QT_AVAILABLE = bool(importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"))
FFMPEG_AVAILABLE = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
if QT_AVAILABLE:
    from ubuncast.qt import QtWidgets as W
    from ubuncast.media.engine import Engine
    from ubuncast.controller import Controller

from ubuncast.config import Config, DEFAULTS, RADIO_VOICE, RADIO_READY, source_defaults
from ubuncast.media.dsp import radio_filter
from ubuncast.media.output import build_output_command
from ubuncast.storage import Store


def probe(path):
    result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                            capture_output=True, text=True, timeout=10, check=True)
    return json.loads(result.stdout)


@unittest.skipUnless(FFMPEG_AVAILABLE, "FFmpeg / ffprobe not installed")
class DSPAndCodecTests(unittest.TestCase):
    def test_radio_processing_produces_audio_below_ceiling(self):
        command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1:sample_rate=48000",
                   "-af", "volume=6," + radio_filter(RADIO_VOICE), "-f", "f32le", "-c:a", "pcm_f32le", "pipe:1"]
        result = subprocess.run(command, capture_output=True, timeout=10, check=True)
        samples = np.frombuffer(result.stdout, dtype="<f4")
        self.assertGreater(np.sqrt(np.mean(samples ** 2)), .01)
        self.assertLessEqual(float(np.max(np.abs(samples))), 10 ** (-1 / 20) + 1e-5)

    def test_all_icecast_codecs_encode_with_production_arguments(self):
        # Swap only the network destination for a local file. This validates the
        # real output options and codecs without claiming a server handshake.
        with tempfile.TemporaryDirectory() as directory:
            tone = np.sin(np.arange(48000) * 440 * 2 * np.pi / 48000) * .1
            audio = np.stack((tone, tone), axis=1).astype("<f4").tobytes()
            for codec, expected in (("mp3", "mp3"), ("opus", "opus"), ("aac", "aac")):
                with self.subTest(codec=codec):
                    config = copy.deepcopy(DEFAULTS)
                    config["icecast"].update(host="example.invalid", password="test", codec=codec)
                    command = build_output_command("icecast", config, audio_fd=0)
                    path = Path(directory) / f"radio-{codec}.bin"
                    command[-1] = str(path)
                    subprocess.run(command, input=audio, capture_output=True, timeout=10, check=True)
                    info = probe(path)
                    self.assertEqual(info["streams"][0]["codec_name"], expected)
                    self.assertEqual({s["codec_type"] for s in info["streams"]}, {"audio"})


@unittest.skipUnless(QT_AVAILABLE and FFMPEG_AVAILABLE, "Qt 6 and FFmpeg are required")
class StudioIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.config = Config(self.directory)
        values = self.config.snapshot()
        values["video"].update(width=320, height=180, fps=10)
        values["encoder"]["preset"] = "ultrafast"
        values["recording"]["directory"] = str(self.directory / "recordings")
        values["replay"].update(seconds=5, megabytes=8, segment_seconds=1)
        self.config.save(values)
        self.store = Store(self.directory, values["database"])
        self.scene_id = self.store.add_scene("Integration")
        self.audio_id = self.add_source("tone")
        self.add_source("test_pattern")
        self.engine = Engine(values, self.directory)
        self.controller = Controller(self.config, self.store, self.engine)
        self.engine.start()
        self.wait_for(lambda: self.engine.master_levels["peak"] > -50)

    def tearDown(self):
        self.engine.shutdown()
        self.controller.collect_completions()
        self.controller.store.close()
        self.temporary.cleanup()

    def add_source(self, kind):
        settings = source_defaults(kind)
        settings.update(width=320, height=180)
        return self.store.save_source({"scene_id": self.scene_id, "kind": kind, "name": kind, "settings": settings})

    def wait_for(self, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            self.controller.tick()
            if predicate():
                return
            time.sleep(.025)
        self.fail(f"Timed out. Outputs: {self.controller.status().get('outputs')}; sources: {self.engine.source_status()}")

    def run_for(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            self.controller.tick()
            time.sleep(.025)

    def test_record_replay_and_live_mute_share_one_device(self):
        decoder_pid = self.engine.decoders[self.audio_id].process.pid
        self.controller.perform("record.start")
        self.controller.perform("replay.start")
        self.wait_for(lambda: all(self.engine.outputs[k].state == "active" for k in ("record", "replay")))
        self.run_for(.6)
        self.controller.perform("source.mute", {"id": self.audio_id, "value": True})
        self.wait_for(lambda: self.engine.master_levels["peak"] <= -89)
        self.run_for(.9)
        self.controller.perform("source.mute", {"id": self.audio_id, "value": False})
        self.wait_for(lambda: self.engine.master_levels["peak"] > -50)
        self.run_for(2.4)
        self.assertEqual(self.engine.decoders[self.audio_id].process.pid, decoder_pid)
        self.assertGreater(self.engine.replay.status()["segments"], 0)
        self.assertLessEqual(self.engine.replay.status()["seconds"], 5)
        self.controller.perform("record.stop")
        self.wait_for(lambda: self.engine.outputs["record"].state == "stopped")
        self.assertEqual(self.engine.outputs["replay"].state, "active")
        self.controller.perform("replay.save")
        self.controller.perform("replay.stop")
        self.wait_for(lambda: not self.engine.exporting)
        self.wait_for(lambda: "replay" not in self.engine.finalizing)
        self.controller.collect_completions()
        records = self.store.recordings()
        self.assertEqual({r["kind"] for r in records}, {"record", "replay"})
        for record in records:
            info = probe(record["path"])
            self.assertEqual({s["codec_name"] for s in info["streams"]}, {"h264", "aac"})
            self.assertGreater(float(info["format"]["duration"]), 1)
        recording = next(r for r in records if r["kind"] == "record")
        decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", recording["path"], "-vn", "-ar", "48000", "-ac", "1", "-f", "f32le", "pipe:1"],
                                 capture_output=True, check=True, timeout=10)
        samples = np.frombuffer(decoded.stdout, dtype="<f4")
        blocks = samples[:len(samples)//4800*4800].reshape(-1, 4800)
        rms = np.sqrt(np.mean(blocks ** 2, axis=1))
        self.assertGreater(float(rms.max()), .01)
        # Mute is actually present in the recorded sound, beyond AAC tails.
        self.assertGreaterEqual(int(np.count_nonzero(rms < .0005)), 5)

    def test_audio_only_recording_formats(self):
        self.engine.config["replay"]["audio_only"] = True
        self.engine.start_output("replay")
        for fmt, expected in (("flac", "flac"), ("wav", "pcm_s24le"), ("mp3", "mp3")):
            with self.subTest(fmt=fmt):
                self.engine.config["recording"].update(audio_only=True, audio_format=fmt)
                self.engine.start_output("record")
                self.wait_for(lambda: self.engine.outputs["record"].state == "active")
                self.run_for(.25)
                self.engine.stop_output("record")
                self.wait_for(lambda: self.engine.outputs["record"].state == "stopped")
                info = probe(self.engine.outputs["record"].destination)
                self.assertEqual([s["codec_name"] for s in info["streams"]], [expected])
        self.wait_for(lambda: self.engine.replay.status()["segments"] > 0)
        self.engine.save_replay()
        self.wait_for(lambda: not self.engine.exporting)
        paths = list((self.directory / "recordings").glob("Replay-*.mka"))
        self.assertEqual(len(paths), 1)
        self.assertEqual([s["codec_name"] for s in probe(paths[0])["streams"]], ["aac"])

    def test_video_soundtrack_routes_to_radio_without_program_audio(self):
        media = self.directory / "media.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=10",
                        "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000", "-t", "2", "-c:v", "libx264",
                        "-preset", "ultrafast", "-threads", "2", "-c:a", "aac", str(media)], capture_output=True, timeout=10, check=True)
        settings = source_defaults("video_file")
        settings.update(path=str(media), width=320, height=180, program=False, radio=True)
        source = {"id": "soundtrack", "name": "Video soundtrack", "kind": "video_file", "settings": settings,
                  "scene_id": self.scene_id, "muted": False, "visible": True, "gain_db": 0, "sort_order": 0}
        self.engine.set_sources([source]).result(timeout=5)
        self.engine.config["icecast"].update(host="example.invalid", password="test")
        radio = self.directory / "radio.mp3"
        def local_builder(*args, **kwargs):
            command = build_output_command(*args, **kwargs)
            command[-1] = str(radio)
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            self.engine.start_output("icecast")
        self.wait_for(lambda: self.engine.outputs["icecast"].state == "active")
        # Include live media after the connection's short priming block.
        self.wait_for(lambda: self.engine.outputs["icecast"].elapsed > .25)
        self.assertLessEqual(self.engine.master_levels["peak"], -89)
        self.assertGreater(self.engine.source_levels["soundtrack"]["peak"], -50)
        self.engine.stop_output("icecast")
        self.wait_for(lambda: self.engine.outputs["icecast"].state == "stopped")
        decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(radio), "-f", "f32le", "pipe:1"], capture_output=True, check=True, timeout=10)
        self.assertGreater(float(np.max(np.abs(np.frombuffer(decoded.stdout, dtype="<f4")))), .01)

    def test_rtmp_audio_only_flv_and_output_failure_isolation(self):
        self.engine.config["rtmp"].update(url="rtmp://127.0.0.1:1/live", key="private-test-key", audio_only=True)
        local = self.directory / "audio-only.flv"
        real_builder = build_output_command
        def local_builder(*args, **kwargs):
            result = real_builder(*args, **kwargs)
            result[-1] = str(local)
            return result
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            self.engine.start_output("rtmp")
        self.wait_for(lambda: self.engine.outputs["rtmp"].state == "active")
        self.engine.stop_output("rtmp")
        self.wait_for(lambda: self.engine.outputs["rtmp"].state == "stopped")
        self.assertEqual([s["codec_name"] for s in probe(local)["streams"]], ["aac"])
        self.engine.start_output("record")
        self.wait_for(lambda: self.engine.outputs["record"].state == "active")
        self.engine.start_output("rtmp")  # Unreachable destination / denied socket.
        self.wait_for(lambda: self.engine.outputs["rtmp"].state == "failed")
        self.assertNotIn("private-test-key", self.engine.outputs["rtmp"].error)
        self.assertEqual(self.engine.outputs["record"].state, "active")
        self.engine.stop_output("record")
        self.wait_for(lambda: self.engine.outputs["record"].state == "stopped")

    def test_radio_ready_suppression_reaches_recording_and_radio_from_one_decoder(self):
        source_path = self.directory / "room-noise.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anoisesrc=d=4:r=48000:a=0.03:s=42", str(source_path)],
                       capture_output=True, timeout=10, check=True)
        settings = source_defaults("audio_file")
        settings.update(path=str(source_path), processing=copy.deepcopy(RADIO_READY))
        self.engine.set_sources([{"id": "voice", "name": "Room noise", "kind": "audio_file", "settings": settings,
                                  "scene_id": self.scene_id, "muted": False, "visible": True, "gain_db": 0}]).result(timeout=10)
        self.wait_for(lambda: "voice" in self.engine.decoders and self.engine.decoders["voice"].state == "active")
        pid = self.engine.decoders["voice"].process.pid
        self.engine.config["recording"].update(audio_only=True, audio_format="flac")
        self.engine.config["icecast"].update(host="example.invalid", password="test")
        radio_path = self.directory / "processed-radio.mp3"
        def local_builder(*args, **kwargs):
            command = build_output_command(*args, **kwargs)
            if args[0] == "icecast":
                command[-1] = str(radio_path)
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            self.engine.start_output("record")
            self.engine.start_output("icecast")
        self.wait_for(lambda: all(self.engine.outputs[k].state == "active" for k in ("record", "icecast")))
        self.run_for(1)
        self.assertEqual(self.engine.decoders["voice"].process.pid, pid)
        for key in ("record", "icecast"):
            self.engine.stop_output(key)
        self.wait_for(lambda: all(self.engine.outputs[k].state == "stopped" for k in ("record", "icecast")))
        for path in (self.engine.outputs["record"].destination, radio_path):
            result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ar", "48000", "-ac", "1", "-f", "f32le", "-"],
                                    capture_output=True, timeout=10, check=True)
            samples = np.frombuffer(result.stdout, dtype="<f4")
            self.assertGreater(len(samples), 12000)
            self.assertLess(float(np.sqrt(np.mean(samples[12000:] ** 2))), .004)


if __name__ == "__main__":
    unittest.main()
