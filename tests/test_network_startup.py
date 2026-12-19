"""Delayed encoder startup without a public broadcast or network sockets."""

import copy
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from ubuncast.config import DEFAULTS, NETWORK_OUTPUTS, validate
from ubuncast.media.output import Output, build_output_command


class ConnectionTimeoutTests(unittest.TestCase):
    def test_stream_buffer_defaults_and_bounds_keep_legacy_profiles_usable(self):
        for identifier in NETWORK_OUTPUTS:
            self.assertEqual(validate({})[identifier]["buffer_seconds"], 3.0)
            for invalid in (0, .49, 10.1, True, "3", None, float("nan")):
                with self.subTest(identifier=identifier, value=invalid), self.assertRaises(ValueError):
                    validate({identifier: {"buffer_seconds": invalid}})

    def test_existing_profiles_receive_defaults_and_invalid_timeouts_are_rejected(self):
        config = validate({"rtmp": {"url": "rtmp://example.invalid/live", "key": "existing"}})
        self.assertEqual(config["rtmp"]["key"], "existing")
        for identifier, kind in NETWORK_OUTPUTS.items():
            self.assertEqual(config[identifier]["connect_timeout"], 15)
            for invalid in (0, 1, 121, 2.5, True, "15"):
                with self.subTest(identifier=identifier, value=invalid), self.assertRaises(ValueError):
                    validate({identifier: {"connect_timeout": invalid}})
            config[kind]["connect_timeout"] = 27
            command = build_output_command(kind, config, 7)
            self.assertEqual(command[command.index("-rw_timeout") + 1], "27000000")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg / ffprobe required")
class NetworkStartupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.config = copy.deepcopy(DEFAULTS)
        self.config["video"].update(width=320, height=180, fps=30)
        self.config["encoder"]["preset"] = "ultrafast"
        self.config["rtmp"].update(url="rtmp://example.invalid/live", key="private-test-key")
        self.config["icecast"].update(host="example.invalid", password="private-test-password")

    def start_output(self, kind, *, command=None):
        self.target = self.directory / (kind + ".media")
        def delayed_builder(*args, **kwargs):
            if command:
                return command
            actual = build_output_command(*args, **kwargs)
            actual[-1] = str(self.target)
            # Delay consumption of the real FFmpeg input pipes, as happens
            # while a remote handshake stalls. Only the destination is local.
            return [sys.executable, "-c",
                    "import os,sys,time; time.sleep(1); os.execvp(sys.argv[1],sys.argv[1:])", *actual]
        output = Output(kind, self.config)
        with patch("ubuncast.media.output.build_output_command", side_effect=delayed_builder):
            output.start()
        self.addCleanup(output.stop)
        feeding_done = self.feeding_done = threading.Event()
        feeders = self.feeders = []
        audio = b"\0" * (960 * 2 * 4)
        video = b"\0" * (320 * 180 * 3)
        def feed(offer, data, period):
            deadline = time.monotonic()
            while not feeding_done.is_set():
                offer(data)
                deadline += period
                feeding_done.wait(max(0, deadline - time.monotonic()))
        for offer, data, period in ((output.offer_audio, audio, .02), (output.offer_video, video, 1 / self.config["video"]["fps"])):
            feeder = threading.Thread(target=feed, args=(offer, data, period), daemon=True)
            feeders.append(feeder)
            feeder.start()
        self.addCleanup(self.stop_feeding, feeding_done, feeders)
        return output

    def stop_feeding(self, feeding_done=None, feeders=None):
        (feeding_done or self.feeding_done).set()
        for feeder in self.feeders if feeders is None else feeders:
            feeder.join(2)

    def wait_for(self, output, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            if output.state == "failed":
                self.fail(output.error)
            time.sleep(.01)
        self.fail(f"Output did not progress: {output.status()}")

    def test_delayed_video_connection_recovers_with_aligned_audio_and_video(self):
        # Covers the lowest frame rate and a full small video queue at 60 FPS.
        for fps in (5, 30, 60):
            with self.subTest(fps=fps):
                self.config["video"]["fps"] = fps
                output = self.start_output("rtmp")
                self.wait_for(output, lambda: output.elapsed > .7)
                self.stop_feeding()
                output.stop()
                self.assertEqual(output.state, "stopped", output.error)
                result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_packets", "-of", "json", str(self.target)],
                                        capture_output=True, text=True, check=True, timeout=10)
                media = json.loads(result.stdout)
                self.assertEqual({stream["codec_name"] for stream in media["streams"]}, {"h264", "aac"})
                ends = {kind: max(float(packet["pts_time"]) for packet in media["packets"] if packet["codec_type"] == kind)
                        for kind in ("audio", "video")}
                self.assertLess(abs(ends["audio"] - ends["video"]), 1 / fps + .06)
                self.assertTrue(output.finished.is_set())
                self.assertFalse(any(thread.is_alive() for thread in output.writers + output.readers))

    def test_delayed_audio_only_rtmp_and_icecast_codecs_start(self):
        self.config["rtmp"]["audio_only"] = True
        for kind, codec in (("rtmp", "aac"), ("icecast", "mp3"), ("icecast", "opus"), ("icecast", "aac")):
            with self.subTest(kind=kind, codec=codec):
                self.config["icecast"]["codec"] = codec
                output = self.start_output(kind)
                self.wait_for(output, lambda: output.elapsed > .4)
                self.stop_feeding()
                output.stop()
                self.assertEqual(output.state, "stopped", output.error)
                self.assertGreater(self.target.stat().st_size, 100)

    def test_delayed_rejection_keeps_server_diagnostic_and_hides_stream_key(self):
        reason = "NetStream.Publish.BadName: rejected private-test-key"
        command = [sys.executable, "-c", "import sys,time; time.sleep(.8); print(sys.argv[1],file=sys.stderr); sys.exit(1)", reason]
        output = self.start_output("rtmp", command=command)
        self.assertTrue(output.finished.wait(4), "Rejected publisher did not finish")
        self.assertEqual(output.state, "failed")
        self.assertIn("NetStream.Publish.BadName", output.error)
        self.assertNotIn("private-test-key", output.error)
        self.assertNotIn("cannot keep up", output.error)

    def test_stalled_connection_times_out_and_releases_pipes(self):
        self.config["rtmp"]["connect_timeout"] = 2
        output = self.start_output("rtmp", command=[sys.executable, "-c", "import time; time.sleep(30)"])
        self.assertTrue(output.finished.wait(5), "Stalled publisher did not terminate")
        self.stop_feeding()
        output.stop()
        self.assertEqual(output.state, "failed")
        self.assertIn("connection timed out after 2 seconds", output.error)
        self.assertFalse(any(thread.is_alive() for thread in output.writers + output.readers))

    @unittest.skipUnless(hasattr(signal, "SIGSTOP"), "Requires Unix process suspension")
    def test_running_stream_survives_a_brief_encoder_stall_with_audio_in_sync(self):
        output = self.start_output("rtmp")
        self.wait_for(output, lambda: output.elapsed > .4)
        before = output.elapsed
        output.process.send_signal(signal.SIGSTOP)
        try:
            self.feeding_done.wait(.8)
        finally:
            if output.process.poll() is None:
                output.process.send_signal(signal.SIGCONT)
        self.wait_for(output, lambda: output.elapsed > before + 1.0)
        self.assertGreater(output.status()["repeated_video_frames"], 0)
        self.stop_feeding()
        output.stop()
        self.assertEqual(output.state, "stopped", output.error)
        result = subprocess.run(["ffprobe", "-v", "error", "-show_packets", "-of", "json", str(self.target)],
                                capture_output=True, text=True, check=True, timeout=10)
        packets = json.loads(result.stdout)["packets"]
        ends = {kind: max(float(packet["pts_time"]) for packet in packets if packet["codec_type"] == kind)
                for kind in ("audio", "video")}
        self.assertLess(abs(ends["audio"] - ends["video"]), .1)

    @unittest.skipUnless(hasattr(signal, "SIGSTOP"), "Requires Unix process suspension")
    def test_audio_only_stream_survives_a_stall_without_dropping_audio(self):
        self.config["rtmp"]["audio_only"] = True
        output = self.start_output("rtmp")
        self.wait_for(output, lambda: output.elapsed > .4)
        before = output.elapsed
        output.process.send_signal(signal.SIGSTOP)
        try:
            self.feeding_done.wait(1.9)
        finally:
            if output.process.poll() is None:
                output.process.send_signal(signal.SIGCONT)
        self.wait_for(output, lambda: output.elapsed > before + 2.0)
        self.stop_feeding()
        output.stop()
        self.assertEqual(output.state, "stopped", output.error)

    @unittest.skipUnless(hasattr(signal, "SIGSTOP"), "Requires Unix process suspension")
    def test_sustained_stall_stops_at_the_configured_buffer_limit(self):
        self.config["rtmp"]["buffer_seconds"] = .5
        output = self.start_output("rtmp")
        self.wait_for(output, lambda: output.elapsed > .4)
        output.process.send_signal(signal.SIGSTOP)
        try:
            self.assertTrue(output.finished.wait(5), "Persistent overload did not stop")
        finally:
            if output.process.poll() is None:
                output.process.send_signal(signal.SIGCONT)
        self.stop_feeding()
        output.stop()
        self.assertEqual(output.state, "failed")
        self.assertRegex(output.error, r"Stream (audio|video) buffer is full")
        self.assertIn("0.5 seconds", output.error)
        self.assertNotIn("private-test-key", output.error)


if __name__ == "__main__":
    unittest.main()
