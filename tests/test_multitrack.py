"""Six independent stereo mixes, native assignments and real recorded streams."""

import copy
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from ubuncast.config import Config, DEFAULTS, source_defaults, source_tracks, validate_source, validate_tracks
from ubuncast.media.output import build_output_command
from ubuncast.media.production import master_file, suggested_suffix
from tests import test_media as media_tests, test_desktop as desktop_tests

QT_AVAILABLE, FFMPEG_AVAILABLE = media_tests.QT_AVAILABLE, media_tests.FFMPEG_AVAILABLE
if QT_AVAILABLE:
    from ubuncast.qt import Qt, QtWidgets as W, BINDING
    if BINDING == "PySide6":
        from PySide6.QtTest import QTest
    else:
        from PyQt6.QtTest import QTest
    from ubuncast.ui.mixing import MixingDialog
    from ubuncast.ui.window import Window
    from ubuncast.ui.settings import SettingsDialog


def decode(path, track):
    result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", f"0:a:{track}",
                             "-ar", "48000", "-ac", "1", "-f", "f32le", "pipe:1"],
                            capture_output=True, timeout=15, check=True)
    return np.frombuffer(result.stdout, dtype="<f4")


def spectrum(samples, frequency):
    samples = samples[-48000:]
    amplitudes = np.abs(np.fft.rfft(samples)) / max(1, len(samples)) * 2
    bins = np.fft.rfftfreq(len(samples), 1 / 48000)
    return float(amplitudes[np.argmin(abs(bins - frequency))])


class TrackConfigurationTests(unittest.TestCase):
    def test_inputs_default_to_main_and_legacy_routes_are_preserved(self):
        for kind in ("microphone", "desktop_audio", "audio_file", "video_file", "tone", "sample_pad", "video_pad"):
            with self.subTest(kind=kind):
                settings = validate_source(kind, {})
                self.assertEqual(source_tracks({"settings": settings}), [1])
                self.assertFalse(any(settings["recording_tracks"].values()))
        legacy = validate_source("audio_file", {"program": False, "radio": True})
        self.assertEqual(source_tracks({"settings": legacy}), [])
        self.assertTrue(legacy["radio"])
        self.assertFalse(DEFAULTS["recording"]["multitrack"])

    def test_any_track_combination_is_validated_without_boolean_or_unknown_tracks(self):
        self.assertEqual(validate_tracks([6, 1, 3]), [1, 3, 6])
        self.assertEqual(validate_tracks([]), [])
        for values in ([1, 1], [0], [7], [True], [2.0], "1,2", None):
            with self.subTest(values=values), self.assertRaises(ValueError):
                validate_tracks(values)
        for values in ([], {"1": True}, {"7": True}, {"2": "yes"}, {"2": 1}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                validate_source("tone", {"recording_tracks": values})


@unittest.skipUnless(QT_AVAILABLE, "Qt 6 required")
class TrackDesktopTests(unittest.TestCase):
    setUpClass = classmethod(desktop_tests.DesktopTests.setUpClass.__func__)
    setUp = desktop_tests.DesktopTests.setUp
    tearDown = desktop_tests.DesktopTests.tearDown

    def add_input(self):
        identifier = self.store.save_source({"scene_id": self.controller.scene_id, "kind": "tone", "name": "Voice input", "settings": source_defaults("tone")})
        self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
        self.controller.refresh_status()
        return identifier

    def test_matrix_defaults_keyboard_assignments_persistence_and_reset(self):
        identifier = self.add_input()
        dialog = MixingDialog(self.controller, identifier)
        dialog.show()
        self.app.processEvents()
        try:
            controls = dialog.assignments[identifier]
            self.assertTrue(controls[1].isChecked())
            self.assertTrue(all(not controls[number].isChecked() for number in range(2, 7)))
            self.assertEqual(len(dialog.meters), 6)
            for control in controls.values():
                self.assertIn("Voice input", control.accessibleName())
                self.assertTrue(control.accessibleDescription())
            controls[1].setChecked(False)
            controls[4].setFocus()
            QTest.keyClick(controls[4], Qt.Key.Key_Space)
            self.assertTrue(controls[4].isChecked())
            self.assertIn("will not save", dialog.hint.text())
            dialog.multitrack.setChecked(True)
            dialog.save(False)
            self.assertEqual(dialog.error.text(), "")
            self.assertEqual(source_tracks(self.store.source(identifier)), [4])
            self.assertTrue(Config(self.directory).values["recording"]["multitrack"])
            dialog.reset_main()
            dialog.save(False)
            self.assertEqual(source_tracks(self.store.source(identifier)), [1])
        finally:
            dialog.close()

    def test_mixing_buttons_open_global_and_source_selections_near_the_meters(self):
        identifier = self.add_input()
        window = Window(self.controller)
        try:
            self.assertEqual(window.mixing_button.accessibleName(), "Mixing selections")
            self.assertIn("Voice input", window.strips[identifier].mixing.accessibleName())
            with patch("ubuncast.ui.window.MixingDialog") as dialog:
                window.mixing_button.click()
                dialog.assert_called_with(self.controller, None, window)
                window.strips[identifier].mixing.click()
                dialog.assert_called_with(self.controller, identifier, window)
            settings = SettingsDialog(self.controller)
            settings.multitrack.setChecked(True)
            self.assertFalse(settings.single_audio_format.isEnabled())
            settings.close()
        finally:
            window.close()

    def test_assignments_can_change_live_but_file_mode_and_scene_are_guarded(self):
        identifier = self.add_input()
        dialog = MixingDialog(self.controller)
        try:
            with patch.object(self.engine, "is_busy", return_value=True):
                dialog.poll()
                self.assertFalse(dialog.multitrack.isEnabled())
                dialog.assignments[identifier][6].setChecked(True)
                dialog.save(False)
                self.assertEqual(dialog.error.text(), "")
                self.assertEqual(source_tracks(self.store.source(identifier)), [1, 6])
                candidate = self.config.snapshot()
                candidate["recording"]["multitrack"] = True
                with self.assertRaisesRegex(ValueError, "Stop outputs"):
                    self.controller.apply_settings(candidate)
            other = self.store.add_scene("Another scene")
            self.controller.perform("scene.select", {"id": other})
            dialog.save(False)
            self.assertIn("active scene changed", dialog.error.text())
        finally:
            dialog.close()


@unittest.skipUnless(QT_AVAILABLE and FFMPEG_AVAILABLE, "Qt and FFmpeg required")
class TrackRecordingTests(unittest.TestCase):
    setUpClass = classmethod(media_tests.StudioIntegrationTests.setUpClass.__func__)
    setUp = media_tests.StudioIntegrationTests.setUp
    tearDown = media_tests.StudioIntegrationTests.tearDown
    add_source = media_tests.StudioIntegrationTests.add_source
    wait_for = media_tests.StudioIntegrationTests.wait_for
    run_for = media_tests.StudioIntegrationTests.run_for

    def add_tone(self, frequency, tracks):
        settings = source_defaults("tone")
        settings["frequency"] = frequency
        identifier = self.store.save_source({"scene_id": self.scene_id, "kind": "tone", "name": f"Tone {frequency}", "settings": settings})
        self.engine.set_sources(self.store.sources(self.scene_id)).result(timeout=5)
        self.controller.perform("source.tracks", {"id": identifier, "tracks": tracks})
        return identifier

    def start_recording(self, audio_only=True, fmt="mkv"):
        self.engine.config["recording"].update(multitrack=True, audio_only=audio_only, format=fmt)
        self.engine.start_output("record")
        self.wait_for(lambda: self.engine.outputs["record"].state == "active", timeout=10)

    def finish_recording(self):
        self.engine.stop_output("record")
        self.wait_for(lambda: not self.engine.finalizing)
        output = self.engine.outputs["record"]
        self.assertEqual(output.state, "stopped", output.error)
        self.assertEqual(output.status()["audio_tracks"], 6)
        return output.destination

    def check_tracks(self, path, codec):
        info = media_tests.probe(path)
        streams = [stream for stream in info["streams"] if stream["codec_type"] == "audio"]
        self.assertEqual(len(streams), 6)
        for index, stream in enumerate(streams):
            self.assertEqual((stream["codec_name"], stream["channels"], stream["sample_rate"]), (codec, 2, "48000"))
            name = "Main" if index == 0 else f"Track {index + 1}"
            self.assertIn(name, stream.get("tags", {}).values())
            self.assertEqual(stream["disposition"]["default"], int(index == 0))
        return info

    def test_mka_keeps_combinations_isolated_and_mastering_preserves_extra_tracks(self):
        self.controller.perform("source.tracks", {"id": self.audio_id, "tracks": [1, 2, 3]})
        self.add_tone(880, [1, 3, 6])
        self.add_tone(1320, [4])
        self.start_recording()
        self.run_for(1.5)
        path = self.finish_recording()
        self.assertEqual(Path(path).suffix, ".mka")
        self.check_tracks(path, "flac")
        expected = [{440, 880}, {440}, {440, 880}, {1320}, set(), {880}]
        lengths = []
        for track, frequencies in enumerate(expected):
            samples = decode(path, track)
            lengths.append(len(samples))
            for frequency in (440, 880, 1320):
                value = spectrum(samples, frequency)
                if frequency in frequencies:
                    self.assertGreater(value, .01, (track, frequency, value))
                else:
                    self.assertLess(value, .0001, (track, frequency, value))
        self.assertEqual(len(set(lengths)), 1)
        self.assertLess(float(np.max(np.abs(decode(path, 4)))), 1e-7)
        self.assertEqual(suggested_suffix(path), ".mka")
        values = copy.deepcopy(self.engine.config)
        values["production"]["normalize"] = False
        target = self.directory / "produced.mka"
        master_file(path, target, values)
        self.check_tracks(target, "flac")
        np.testing.assert_array_equal(decode(path, 2), decode(target, 2))
        with self.assertRaisesRegex(ValueError, "multiple audio tracks"):
            master_file(path, self.directory / "would-drop-tracks.flac", values)

    def test_mkv_and_mp4_record_video_with_six_named_stereo_aac_tracks(self):
        self.controller.perform("source.tracks", {"id": self.audio_id, "tracks": [1, 2]})
        for fmt in ("mkv", "mp4"):
            with self.subTest(format=fmt):
                self.start_recording(audio_only=False, fmt=fmt)
                self.run_for(.6)
                path = self.finish_recording()
                info = self.check_tracks(path, "aac")
                self.assertEqual([stream["codec_name"] for stream in info["streams"] if stream["codec_type"] == "video"], ["h264"])
                self.assertGreater(float(np.max(np.abs(decode(path, 1)))), .01)

    def test_live_assignment_and_mute_keep_capture_and_other_output_routes_independent(self):
        self.controller.perform("source.tracks", {"id": self.audio_id, "tracks": [1, 2]})
        capture_pid = self.engine.decoders[self.audio_id].process.pid
        self.engine.config["icecast"].update(host="example.invalid", password="private-test")
        self.engine.config["rtmp"].update(url="rtmp://example.invalid/live", audio_only=True)
        radio, stream = self.directory / "radio.mp3", self.directory / "stream.flv"
        def local_builder(*args, **kwargs):
            command = build_output_command(*args, **kwargs)
            if args[0] == "icecast":
                command[-1] = str(radio)
            elif args[0] == "rtmp":
                command[-1] = str(stream)
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            self.start_recording()
            self.engine.start_output("icecast")
            self.engine.start_output("rtmp")
        self.wait_for(lambda: all(output.state == "active" for output in self.engine.outputs.values()))
        self.run_for(.5)
        self.controller.perform("source.tracks", {"id": self.audio_id, "tracks": [4]})
        self.wait_for(lambda: self.engine.master_levels["peak"] <= -89 and self.engine.track_levels[4]["peak"] > -40)
        self.assertEqual(self.engine.decoders[self.audio_id].process.pid, capture_pid)
        self.assertLessEqual(self.engine.track_levels[2]["peak"], -89)
        self.run_for(.6)
        self.controller.perform("source.mute", {"id": self.audio_id, "value": True})
        self.wait_for(lambda: self.engine.track_levels[4]["peak"] <= -89)
        self.controller.perform("source.mute", {"id": self.audio_id, "value": False})
        self.wait_for(lambda: self.engine.track_levels[4]["peak"] > -40)
        self.run_for(.4)
        path = self.finish_recording()
        for key in ("icecast", "rtmp"):
            self.engine.stop_output(key)
        self.wait_for(lambda: not self.engine.finalizing)
        track2, track4 = decode(path, 1), decode(path, 3)
        self.assertGreater(float(np.max(np.abs(track2[:24000]))), .01)
        self.assertLess(float(np.max(np.abs(track2[-12000:]))), 1e-7)
        self.assertGreater(float(np.max(np.abs(track4[-12000:]))), .01)
        self.assertLess(float(np.max(np.abs(track4[:12000]))), 1e-7)
        self.assertLess(float(np.max(np.abs(decode(stream, 0)[-12000:]))), .001)
        self.assertGreater(float(np.max(np.abs(decode(radio, 0)[-12000:]))), .01)


if __name__ == "__main__":
    unittest.main()
