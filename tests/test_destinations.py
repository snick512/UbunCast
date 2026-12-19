import copy
import json
import os
import signal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from ubuncast.config import DEFAULTS, Config, NETWORK_OUTPUTS, validate
from ubuncast.security import redact
from tests import test_media as media_tests
QT_AVAILABLE, FFMPEG_AVAILABLE, probe = media_tests.QT_AVAILABLE, media_tests.FFMPEG_AVAILABLE, media_tests.probe

if QT_AVAILABLE:
    from ubuncast.qt import QtWidgets as W
    from ubuncast.storage import Store
    from ubuncast.media.engine import Engine
    from ubuncast.media.output import build_output_command
    from ubuncast.controller import Controller
    from ubuncast.ui.settings import SettingsDialog


class DestinationConfigTests(unittest.TestCase):
    def test_legacy_credentials_stay_in_first_server_and_new_servers_are_opt_in(self):
        config = validate({"rtmp": {"url": "rtmps://example.invalid/live", "key": "existing-key"},
                           "icecast": {"host": "radio.invalid", "password": "existing-password", "mount": "/existing.mp3"}})
        self.assertEqual(config["rtmp"]["key"], "existing-key")
        self.assertEqual(config["icecast"]["mount"], "/existing.mp3")
        self.assertTrue(config["rtmp"]["selected"])
        self.assertFalse(config["rtmp_2"]["selected"])
        self.assertFalse(config["icecast_2"]["selected"])
        self.assertEqual(config["rtmp_2"]["key"], "")
        for section, values in (("rtmp_2", {"url": "https://invalid.example"}),
                                ("icecast_2", {"host": "http://invalid.example"}),
                                ("icecast_2", {"port": 0}), ("rtmp_2", {"selected": "yes"})):
            with self.subTest(section=section, values=values), self.assertRaises(ValueError):
                validate({section: values})

    def test_all_four_destinations_have_credential_redaction(self):
        config = copy.deepcopy(DEFAULTS)
        secrets = ["first-stream-key", "second-stream-key", "first-password", "second-password"]
        config["rtmp"]["key"], config["rtmp_2"]["key"], config["icecast"]["password"], config["icecast_2"]["password"] = secrets
        result = redact(" ".join(secrets), config)
        for secret in secrets:
            self.assertNotIn(secret, result)


@unittest.skipUnless(QT_AVAILABLE, "Qt 6 required")
class DestinationControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        self.store = Store(self.config.directory, self.config.values["database"])
        self.engine = Engine(self.config.values, self.config.directory)
        self.controller = Controller(self.config, self.store, self.engine)

    def tearDown(self):
        self.engine.shutdown()
        self.store.close()
        self.temporary.cleanup()

    def test_selection_persists_while_broadcasting_but_connection_edits_wait(self):
        with patch.object(self.engine, "is_busy", return_value=True):
            self.controller.perform("destination.select", {"id": "rtmp_2", "value": True})
            self.assertTrue(Config(self.config.directory).values["rtmp_2"]["selected"])
            candidate = self.config.snapshot()
            candidate["rtmp_2"]["url"] = "rtmp://example.invalid/live"
            with self.assertRaisesRegex(ValueError, "Stop outputs"):
                self.controller.apply_settings(candidate)
        for args in ({"id": "rtmp_2", "value": "yes"}, {"id": "database", "value": True}):
            with self.assertRaises(ValueError):
                self.controller.perform("destination.select", args)

    def test_group_start_requires_complete_selected_profiles_before_launching(self):
        values = self.config.snapshot()
        values["rtmp"].update(url="rtmp://example.invalid/live", key="secret")
        values["rtmp_2"]["selected"] = True
        self.controller.apply_settings(values)
        with patch.object(self.engine, "start_output") as start:
            with self.assertRaisesRegex(ValueError, "RTMP 2"):
                self.controller.perform("rtmp.start")
            start.assert_not_called()

    def test_server_two_settings_are_independent_and_remote_state_omits_credentials(self):
        dialog = SettingsDialog(self.controller)
        dialog.select_destination("icecast_2")
        dialog.form.fields["icecast_2.host"][0].setText("second.invalid")
        dialog.form.fields["icecast_2.password"][0].setText("secret-second")
        dialog.form.fields["icecast_2.connect_timeout"][0].setValue(42)
        dialog.form.fields["icecast_2.buffer_seconds"][0].setValue(4.5)
        dialog.save(False)
        self.assertEqual(dialog.error.text(), "")
        self.assertEqual(self.config.values["icecast"]["host"], "")
        self.assertEqual(self.config.values["icecast_2"]["host"], "second.invalid")
        self.assertEqual(self.config.values["icecast_2"]["connect_timeout"], 42)
        self.assertEqual(self.config.values["icecast"]["connect_timeout"], 15)
        self.assertEqual(self.config.values["icecast_2"]["buffer_seconds"], 4.5)
        self.assertEqual(self.config.values["icecast"]["buffer_seconds"], 3.0)
        data = json.dumps(self.controller.status())
        self.assertNotIn("second.invalid", data)
        self.assertNotIn("secret-second", data)
        self.assertEqual(len(self.controller.status()["destinations"]), 4)
        dialog.close()


@unittest.skipUnless(QT_AVAILABLE and FFMPEG_AVAILABLE, "Qt and FFmpeg required")
class MultiDestinationIntegrationTests(media_tests.StudioIntegrationTests):
    # Reuse the media fixture and real event-loop helpers, without rerunning the
    # inherited baseline cases from test_media in this subclass.
    test_record_replay_and_live_mute_share_one_device = None
    test_audio_only_recording_formats = None
    test_video_soundtrack_routes_to_radio_without_program_audio = None
    test_rtmp_audio_only_flv_and_output_failure_isolation = None
    test_radio_ready_suppression_reaches_recording_and_radio_from_one_decoder = None

    def configure(self):
        values = self.config.snapshot()
        for key, kind in NETWORK_OUTPUTS.items():
            values[key]["selected"] = True
            if kind == "rtmp":
                values[key].update(url="rtmp://example.invalid/" + key, key="private-" + key)
            else:
                values[key].update(host="example.invalid", password="private-" + key, mount="/" + key + ".mp3")
        values["icecast_2"].update(codec="opus", mount="/second.ogg", bitrate_kbps=96)
        self.controller.apply_settings(values)

    @unittest.skipUnless(hasattr(signal, "SIGSTOP"), "Requires Unix process suspension")
    def test_one_stalled_stream_recovers_while_other_stream_and_recording_continue(self):
        self.configure()
        paths = {key: self.directory / (key + ".flv") for key in ("rtmp", "rtmp_2")}
        def local_builder(kind, config, *args, **kwargs):
            command = build_output_command(kind, config, *args, **kwargs)
            if kind == "rtmp":
                identifier = "rtmp_2" if config["rtmp"]["url"].endswith("rtmp_2") else "rtmp"
                command[-1] = str(paths[identifier])
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            self.controller.perform("rtmp.start")
            self.controller.perform("record.start")
        self.wait_for(lambda: all(self.engine.outputs[key].state == "active" for key in ("rtmp", "rtmp_2", "record")))
        stalled, healthy = self.engine.outputs["rtmp_2"], self.engine.outputs["rtmp"]
        before_stalled, before_healthy = stalled.elapsed, healthy.elapsed
        capture_pid = self.engine.decoders[self.audio_id].process.pid
        stalled.process.send_signal(signal.SIGSTOP)
        try:
            self.run_for(1.4)
            self.assertEqual(stalled.state, "active", stalled.error)
            self.assertGreater(stalled.status()["repeated_video_frames"], 0)
            self.assertGreater(healthy.elapsed, before_healthy + .5)
            self.assertEqual(self.engine.outputs["record"].state, "active")
        finally:
            if stalled.process.poll() is None:
                stalled.process.send_signal(signal.SIGCONT)
        self.wait_for(lambda: stalled.elapsed > before_stalled + 1.5)
        self.assertEqual(self.engine.decoders[self.audio_id].process.pid, capture_pid)
        self.controller.perform("rtmp.stop")
        self.controller.perform("record.stop")
        self.wait_for(lambda: all(self.engine.outputs[key].state == "stopped" for key in ("rtmp", "rtmp_2", "record")))
        for path in paths.values():
            self.assertEqual({stream["codec_name"] for stream in probe(path)["streams"]}, {"h264", "aac"})

    def test_four_network_outputs_recording_and_replay_share_capture_and_stop_independently(self):
        self.configure()
        from ubuncast.config import source_defaults
        program = self.store.source(self.audio_id)
        program["settings"]["radio"] = False
        self.store.save_source(program)
        radio_settings = source_defaults("tone")
        radio_settings.update(frequency=880, program=False, radio=True)
        radio_id = self.store.save_source({"scene_id": self.scene_id, "name": "Radio tone", "kind": "tone", "settings": radio_settings})
        self.controller.refresh_sources()
        self.wait_for(lambda: self.engine.source_levels.get(radio_id, {}).get("peak", -90) > -50)
        original_pid = self.engine.decoders[self.audio_id].process.pid
        paths = {key: self.directory / (key + (".flv" if kind == "rtmp" else ".ogg" if key == "icecast_2" else ".mp3")) for key, kind in NETWORK_OUTPUTS.items()}
        def local_builder(kind, config, *args, **kwargs):
            command = build_output_command(kind, config, *args, **kwargs)
            if kind in {"rtmp", "icecast"}:
                key = "rtmp_2" if config["rtmp"]["url"].endswith("rtmp_2") else "rtmp"
                if kind == "icecast":
                    key = "icecast_2" if config["icecast"]["codec"] == "opus" else "icecast"
                command[-1] = str(paths[key])
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            self.controller.perform("rtmp.start")
            self.controller.perform("icecast.start")
            self.controller.perform("record.start")
            self.controller.perform("replay.start")
        keys = [*NETWORK_OUTPUTS, "record", "replay"]
        self.wait_for(lambda: all(self.engine.outputs[key].state == "active" for key in keys), timeout=8)
        self.run_for(1.3)
        self.assertEqual(self.engine.decoders[self.audio_id].process.pid, original_pid)
        self.assertEqual(self.controller.status()["outputs"]["rtmp"]["active_count"], 2)
        self.assertEqual(self.controller.status()["outputs"]["icecast"]["active_count"], 2)
        self.controller.perform("destination.select", {"id": "rtmp", "value": False})
        self.assertEqual(self.engine.outputs["rtmp"].state, "active")
        self.controller.perform("rtmp.stop", {"destination": "rtmp_2"})
        self.wait_for(lambda: self.engine.outputs["rtmp_2"].state == "stopped")
        self.assertEqual(self.engine.outputs["rtmp"].state, "active")
        self.assertEqual(self.engine.outputs["icecast_2"].state, "active")
        for kind in ("rtmp", "icecast", "record", "replay"):
            self.controller.perform(kind + ".stop")
        self.wait_for(lambda: all(self.engine.outputs[key].state == "stopped" for key in keys), timeout=8)
        self.wait_for(lambda: not self.engine.finalizing)
        for key, path in paths.items():
            streams = probe(path)["streams"]
            codecs = {stream["codec_name"] for stream in streams}
            self.assertEqual(codecs, {"h264", "aac"} if key.startswith("rtmp") else {"opus"} if key.endswith("_2") else {"mp3"})
            import subprocess
            import numpy as np
            decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ar", "48000", "-ac", "1", "-f", "f32le", "-"],
                                     capture_output=True, check=True, timeout=10)
            samples = np.frombuffer(decoded.stdout, dtype="<f4")[-48000:]
            dominant = float(np.fft.rfftfreq(len(samples), 1 / 48000)[np.argmax(np.abs(np.fft.rfft(samples)))])
            self.assertLess(abs(dominant - (440 if key.startswith("rtmp") else 880)), 5)
        self.assertEqual(self.engine.decoders[self.audio_id].process.pid, original_pid)

    def test_unreachable_second_server_does_not_interrupt_healthy_stream_or_recording(self):
        self.configure()
        self.engine.config["rtmp_2"]["url"] = "rtmp://127.0.0.1:1/live"
        local = self.directory / "healthy.flv"
        def local_builder(kind, config, *args, **kwargs):
            command = build_output_command(kind, config, *args, **kwargs)
            if kind == "rtmp" and config["rtmp"]["url"].endswith("/rtmp"):
                command[-1] = str(local)
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            self.controller.perform("rtmp.start")
            self.controller.perform("record.start")
        self.wait_for(lambda: self.engine.outputs["rtmp_2"].state == "failed")
        self.wait_for(lambda: self.engine.outputs["rtmp"].state == "active" and self.engine.outputs["record"].state == "active")
        self.wait_for(lambda: "rtmp_2" not in self.engine.finalizing)
        self.assertEqual(self.controller.status()["outputs"]["rtmp"]["active_count"], 1)
        self.assertNotIn("private-rtmp_2", json.dumps(self.controller.status()))
        self.assertEqual(self.engine.outputs["rtmp"].state, "active")
        self.wait_for(lambda: getattr(self.engine.outputs["rtmp_2"], "finalized", False))
        previous = self.engine.outputs["rtmp_2"]
        primary_pid = self.engine.outputs["rtmp"].process.pid
        self.controller.perform("rtmp.start", {"destination": "rtmp_2"})
        self.wait_for(lambda: self.engine.outputs["rtmp_2"].state == "failed")
        self.assertIsNot(self.engine.outputs["rtmp_2"], previous)
        self.assertEqual(self.engine.outputs["rtmp"].process.pid, primary_pid)
