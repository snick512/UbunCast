"""Video Pad pictures, soundtracks, pause positions, stops and native controls."""

import copy
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from ubuncast.config import DEFAULTS, source_defaults, validate, validate_source
from ubuncast.media.output import build_output_command
from tests import test_media as media_tests, test_sample_pad as pad_tests

QT_AVAILABLE, FFMPEG_AVAILABLE = media_tests.QT_AVAILABLE, media_tests.FFMPEG_AVAILABLE
if QT_AVAILABLE:
    from ubuncast.qt import Qt, QtWidgets as W, BINDING
    if BINDING == "PySide6":
        from PySide6.QtTest import QTest
    else:
        from PyQt6.QtTest import QTest
    from ubuncast.ui.settings import SettingsDialog
    from ubuncast.ui.source_dialog import SourceDialog
    from ubuncast.ui.window import Window


def make_video(path, color="red", seconds=1, audio=True):
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=160x90:r=10:d={seconds}"]
    if audio:
        command += ["-f", "lavfi", "-i", f"sine=frequency=660:sample_rate=48000:duration={seconds}"]
    command += ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-pix_fmt", "yuv420p"]
    if audio:
        command += ["-c:a", "aac"]
    subprocess.run(command + [str(path)], capture_output=True, timeout=10, check=True)


class VideoPadConfigTests(unittest.TestCase):
    def test_video_slots_formats_and_legacy_audio_assignments(self):
        settings = source_defaults("video_pad")
        self.assertEqual(len(settings["pads"]), 10)
        self.assertTrue(settings["media_audio"])
        for suffix in ("mp4", "mkv", "mov", "webm", "avi", "M4V"):
            with self.subTest(suffix=suffix):
                self.assertEqual(validate_source("video_pad", {"pads": {"10": {"path": "clip." + suffix}}})["pads"]["10"]["path"], "clip." + suffix)
        for settings in ({"pads": {"11": {}}}, {"pads": {"1": {"path": "audio.mp3"}}}):
            with self.assertRaises(ValueError):
                validate_source("video_pad", settings)
        saved = validate({"sample_pad_shortcuts": {"1": "F8"}})
        self.assertEqual(saved["sample_pad_shortcuts"]["1"], "F8")
        self.assertTrue(all(value == "" for value in saved["video_pad_shortcuts"].values()))
        legacy = validate_source("sample_pad", {"pads": {"1": {"path": "jingle.wav", "label": "Jingle"}}})
        self.assertEqual(legacy["pads"]["1"]["label"], "Jingle")


@unittest.skipUnless(QT_AVAILABLE, "Qt 6 required")
class VideoPadDesktopTests(unittest.TestCase):
    setUpClass = classmethod(pad_tests.PadDesktopTests.setUpClass.__func__)
    setUp = pad_tests.PadDesktopTests.setUp
    tearDown = pad_tests.PadDesktopTests.tearDown
    add_bank = pad_tests.PadDesktopTests.add_bank

    def add_video_bank(self):
        path = self.directory / "clip.mp4"
        path.write_bytes(b"assigned but not decoded until triggered")
        settings = source_defaults("video_pad")
        settings["pads"]["1"].update(path=str(path), label="Intro video")
        identifier = self.store.save_source({"scene_id": self.controller.scene_id, "kind": "video_pad", "name": "Video bank", "settings": settings})
        self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
        self.controller.refresh_status()
        return identifier

    def test_renamed_sources_video_assignments_position_and_shortcut_conflicts(self):
        dialog = SourceDialog(self.controller.scene_id, DEFAULTS["video"])
        try:
            self.assertEqual(dialog.kind.itemText(dialog.kind.findData("sample_pad")), "Audio Pad")
            dialog.kind.setCurrentIndex(dialog.kind.findData("video_pad"))
            self.assertEqual(dialog.tabs.tabText(0), "Clips")
            self.assertTrue(any(dialog.tabs.tabText(i) == "Position" for i in range(dialog.tabs.count())))
            path = self.directory / "clip.webm"
            path.write_bytes(b"not opened at save time")
            dialog.form.fields["settings.pads.10.path"][0].setText(str(path))
            dialog.save()
            self.assertEqual(dialog.error.text(), "")
            identifier = self.store.save_source(dialog.result_source)
            self.assertEqual(self.store.source(identifier)["settings"]["pads"]["10"]["path"], str(path))
        finally:
            dialog.close()
        settings = SettingsDialog(self.controller)
        try:
            settings.form.fields["sample_pad_shortcuts.1"][0].setText("F8")
            settings.form.fields["video_pad_shortcuts.1"][0].setText("F8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                settings.read()
            settings.form.fields["video_pad_shortcuts.1"][0].setText("F6")
            settings.save(False)
            self.assertEqual(settings.error.text(), "")
        finally:
            settings.close()

    def test_banks_stack_and_each_tile_has_an_independent_native_stop(self):
        audio = self.add_bank()
        video = self.add_video_bank()
        values = self.config.snapshot()
        values["sample_pad_shortcuts"]["1"] = "F8"
        values["video_pad_shortcuts"]["1"] = "F6"
        self.controller.apply_settings(values)
        window = Window(self.controller)
        window.show()
        window.activateWindow()
        for _ in range(5):
            self.app.processEvents()
        try:
            self.assertFalse(window.sample_pad.isHidden())
            self.assertFalse(window.video_pad.isHidden())
            self.assertLess(window.video_pad.y(), window.sample_pad.y())
            self.assertEqual(len(window.video_pad.buttons), 10)
            self.assertEqual(len(window.video_pad.stop_buttons), 10)
            self.assertTrue(window.video_pad.stop_buttons[0].accessibleName().startswith("Stop Video Pad 1"))
            with patch.object(self.engine, "sample_command") as command:
                window.video_pad.buttons[0].click()
                window.video_pad.stop_buttons[0].click()
                window.sample_pad.stop_buttons[0].click()
                QTest.keyClick(window, Qt.Key.Key_F8)
                QTest.keyClick(window, Qt.Key.Key_F6)
                self.app.processEvents()
                self.assertEqual(command.call_args_list, [unittest.mock.call(video, 1), unittest.mock.call(video, 1, stop=True),
                    unittest.mock.call(audio, 1, stop=True), unittest.mock.call(audio, 1), unittest.mock.call(video, 1)])
            for index in range(window.source_list.topLevelItemCount()):
                item = window.source_list.topLevelItem(index)
                if item.data(0, Qt.ItemDataRole.UserRole) == video:
                    window.source_list.setCurrentItem(item)
                    self.assertTrue(item.flags() & Qt.ItemFlag.ItemIsUserCheckable)
        finally:
            window.close()


@unittest.skipUnless(QT_AVAILABLE and FFMPEG_AVAILABLE, "Qt and FFmpeg required")
class VideoPadIntegrationTests(unittest.TestCase):
    setUpClass = classmethod(media_tests.StudioIntegrationTests.setUpClass.__func__)
    setUp = media_tests.StudioIntegrationTests.setUp
    tearDown = media_tests.StudioIntegrationTests.tearDown
    add_source = media_tests.StudioIntegrationTests.add_source
    wait_for = media_tests.StudioIntegrationTests.wait_for
    run_for = media_tests.StudioIntegrationTests.run_for

    def add_video_bank(self, seconds=2, audio=True, include_audio=True):
        for item in self.store.sources(self.scene_id):
            self.store.delete_source(item["id"])
        path = self.directory / "red.mp4"
        make_video(path, seconds=seconds, audio=audio)
        yellow = self.directory / "yellow.mkv"
        make_video(yellow, "yellow", seconds=seconds, audio=audio)
        settings = source_defaults("video_pad")
        settings.update(width=320, height=180, media_audio=include_audio)
        settings["pads"]["1"]["path"] = str(path)
        settings["pads"]["2"]["path"] = str(yellow)
        identifier = self.store.save_source({"scene_id": self.scene_id, "kind": "video_pad", "name": "Clips", "sort_order": 0, "settings": settings})
        background = source_defaults("color")
        background.update(color="#0000ff", width=320, height=180)
        self.store.save_source({"scene_id": self.scene_id, "kind": "color", "name": "Blue background", "sort_order": 1, "settings": background})
        self.engine.set_sources(self.store.sources(self.scene_id)).result(timeout=5)
        return identifier, self.engine.decoders[identifier]

    def center_color(self):
        with self.engine.lock:
            image = self.engine.preview
            return image.pixelColor(160, 90) if image else None

    def test_play_pause_resume_stop_and_replacement_keep_picture_and_audio_together(self):
        identifier, bank = self.add_video_bank(seconds=3)
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: self.center_color().red() > 220 and self.engine.master_levels["peak"] > -30)
        voice = bank.voices[1][1]
        self.run_for(.2)
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        position, picture = voice.position, bank.video_frame()[0]
        self.run_for(.5)
        self.assertEqual(bank.status()[0]["state"], "paused")
        self.assertEqual(voice.position, position)
        self.assertEqual(bank.video_frame()[0], picture)
        self.assertLessEqual(self.engine.master_levels["peak"], -89)
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: voice.position > position + .1)
        self.assertIs(bank.voices[1][1], voice)
        self.assertEqual(voice.video.overruns, 0)
        self.controller.perform("sample.stop", {"id": identifier, "number": 1})
        self.assertIsNone(bank.video_frame())
        self.wait_for(lambda: self.center_color().blue() > 220 and self.engine.master_levels["peak"] <= -89)
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: 1 in bank.voices and bank.voices[1][1] is not voice and self.center_color().red() > 220)
        restarted = bank.voices[1][1]
        self.assertLess(restarted.position, .5)
        self.controller.perform("sample.trigger", {"id": identifier, "number": 2})
        self.wait_for(lambda: self.center_color().red() > 200 and self.center_color().green() > 200)
        self.assertEqual(bank.status()[0]["state"], "ready")
        self.assertEqual(list(bank.voices), [2])
        self.controller.perform("sample.stop_all", {"id": identifier})
        self.assertIsNone(bank.video_frame())

    def test_silent_hidden_video_finishes_once_and_leaving_scene_closes_decoders(self):
        identifier, bank = self.add_video_bank(seconds=.8, audio=False)
        item = self.store.source(identifier)
        item["visible"] = False
        self.store.save_source(item)
        self.engine.update_mix(item)
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: bank.status()[0]["state"] == "playing")
        self.wait_for(lambda: bank.status()[0]["state"] == "ready", timeout=5)
        self.assertIsNone(bank.video_frame())
        self.assertLessEqual(self.engine.master_levels["peak"], -89)
        self.run_for(.3)
        self.assertFalse(bank.voices)
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: bool(bank.voices))
        voice = bank.voices[1][1]
        scene = self.store.add_scene("Intermission")
        self.controller.perform("scene.select", {"id": scene})
        self.wait_for(lambda: not bank.thread.is_alive())
        self.assertIsNotNone(voice.process.poll())

    def test_composited_video_reaches_stream_recording_and_replay_then_clears(self):
        identifier, bank = self.add_video_bank(seconds=.9, include_audio=False)
        self.engine.config["rtmp"].update(url="rtmp://example.invalid/live")
        stream = self.directory / "stream.flv"
        def local_builder(*args, **kwargs):
            command = build_output_command(*args, **kwargs)
            if args[0] == "rtmp":
                command[-1] = str(stream)
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            for output in ("rtmp", "record", "replay"):
                self.engine.start_output(output)
        self.wait_for(lambda: all(item.state == "active" for item in self.engine.outputs.values()))
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: self.center_color().red() > 220)
        self.wait_for(lambda: bank.status()[0]["state"] == "ready", timeout=5)
        self.wait_for(lambda: self.center_color().blue() > 220)
        self.run_for(1)
        self.engine.save_replay()
        for output in ("rtmp", "record", "replay"):
            self.engine.stop_output(output)
        self.wait_for(lambda: not self.engine.finalizing and not self.engine.exporting)
        paths = [stream, self.engine.outputs["record"].destination, next((self.directory / "recordings").glob("Replay-*.mkv"))]
        for path in paths:
            with self.subTest(path=path):
                result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf", "scale=16:16", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"], capture_output=True, timeout=10, check=True)
                frames = np.frombuffer(result.stdout, dtype=np.uint8).reshape(-1, 16, 16, 3).mean(axis=(1, 2))
                self.assertTrue(np.any((frames[:, 0] > 180) & (frames[:, 2] < 80)), "No clip picture in encoded output")
                self.assertTrue(np.any((frames[:, 2] > 180) & (frames[:, 0] < 80)), "Video did not clear to the scene")


if __name__ == "__main__":
    unittest.main()
