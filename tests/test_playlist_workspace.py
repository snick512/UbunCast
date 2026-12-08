"""Native workspace controls and playlist audio through real output encoders."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import unittest
from unittest.mock import patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from ubuncast.qt import Qt, QtWidgets as W, BINDING
if BINDING == "PySide6":
    from PySide6.QtTest import QTest
else:
    from PyQt6.QtTest import QTest
from ubuncast.controller import Controller
from ubuncast.config import Config, PLAYLIST_SOURCE_ID, source_tracks
from ubuncast.media.engine import Engine
from ubuncast.media.output import build_output_command
from ubuncast.ui.window import Window
from ubuncast.ui.mixing import MixingDialog
from tests.test_playlists import LibraryFixture
from tests import test_playlists as playlist_tests
from tests.test_multitrack import decode, spectrum


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
class WorkspaceTests(LibraryFixture, unittest.TestCase):
    add_tone = playlist_tests.PlayoutTests.add_tone

    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        super().setUp()
        self.config.values["video"].update(width=320, height=180, fps=10)
        self.engine = Engine(self.config.values, self.config.directory)
        self.controller = Controller(self.config, self.store, self.engine)
        self.library = self.controller.library
        self.music = self.library.save("Test music")
        self.ads = self.library.save("Test commercials")
        self.track = self.add_tone(self.music, "Orbital music", seconds=4, frequency=660)
        self.add_tone(self.ads, "Station ID", seconds=.3, frequency=1100)
        self.controller.playlists_changed()
        self.device = patch.object(self.engine, "_set_playback")
        self.device_mock = self.device.start()
        self.controller.perform("playlist.configure", {"settings": {"primary": self.music, "secondary": self.ads, "local_output": False}})
        self.wait(lambda: self.music in self.engine.playlist.catalog)
        self.window = None

    def tearDown(self):
        if self.window:
            self.window.closing = True
            self.window.timer.stop()
            self.window.close()
        self.engine.shutdown()
        self.device.stop()
        self.store = self.controller.store
        super().tearDown()

    def wait(self, predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.controller.tick()
            self.app.processEvents()
            if predicate():
                return
            time.sleep(.01)
        self.fail("Timed out: " + repr(self.engine.playlist.status()))

    def test_workspaces_mixer_keyboard_seek_and_scene_independence(self):
        self.engine.start()
        self.window = Window(self.controller)
        self.window.show()
        self.app.processEvents()
        self.assertEqual(self.window.workspace.tabText(0), "Studio")
        self.window.workspace.setCurrentIndex(1)
        self.assertEqual(self.window.workspaces.currentWidget(), self.window.playlist_page)
        self.assertEqual(Config(self.config.directory).values["studio"]["workspace"], "playlists")
        self.assertEqual(self.window.source_list.topLevelItemCount(), 0)
        self.assertIn(PLAYLIST_SOURCE_ID, self.window.strips)
        page = self.window.playlist_page
        page.play_pause.click()
        self.wait(lambda: self.engine.playlist.status()["position"] > .25)
        self.window.workspace.setCurrentIndex(0)
        before = self.engine.playlist.status()["position"]
        scene = self.store.add_scene("Other studio")
        self.controller.perform("scene.select", {"id": scene})
        self.wait(lambda: self.engine.playlist.status()["position"] > before + .1)
        self.window.workspace.setCurrentIndex(1)
        self.controller.perform("playlist.pause")
        self.window.tick()
        self.assertTrue(page.slider.isEnabled())
        page.slider.setFocus()
        QTest.keyClick(page.slider, Qt.Key.Key_Right)
        self.app.processEvents()
        self.wait(lambda: not self.engine.playlist.status()["loading"])
        self.assertFalse(self.engine.playlist.status()["playing"])
        self.assertGreater(self.engine.playlist.status()["position"], before + .9)
        dialog = MixingDialog(self.controller, PLAYLIST_SOURCE_ID)
        try:
            dialog.assignments[PLAYLIST_SOURCE_ID][3].setChecked(True)
            dialog.save(False)
            self.assertEqual(dialog.error.text(), "")
            self.assertEqual(source_tracks(self.controller.mix_source(PLAYLIST_SOURCE_ID)), [1, 3])
        finally:
            dialog.close()
        self.assertNotIn(str(self.config.directory), json.dumps(self.controller.status()["playlist"]))

    def test_small_layout_accessibility_and_unsaved_settings_survive_import_updates(self):
        values = self.config.snapshot()
        values["appearance"]["font_size"] = 13.5
        self.controller.apply_settings(values)
        self.window = Window(self.controller)
        self.window.workspace.setCurrentIndex(1)
        self.window.resize(900, 600)
        self.window.show()
        self.app.processEvents()
        page = self.window.playlist_page
        self.assertEqual(self.window.width(), 900)
        for target in (self.window.workspace, page.selector, page.search, page.tracks, page.slider, page.memory, page.mode):
            self.assertTrue(target.accessibleName())
            self.assertTrue(target.accessibleDescription())
        page.form.fields["playlists.interval_min"][0].setValue(12)
        self.controller.playlists_changed()
        self.window.tick()
        self.app.processEvents()
        self.assertEqual(page.form.fields["playlists.interval_min"][0].value(), 12)
        self.assertLess(page.slider.mapTo(self.window, page.slider.rect().bottomRight()).y(), self.window.height())
        self.assertGreater(page.tracks.height(), 80)
        self.assertGreater(page.slider.width(), 60)
        values = self.config.snapshot()
        values["appearance"]["mode"] = "light"
        self.controller.apply_settings(values)
        self.window.apply_appearance()
        self.app.processEvents()
        self.assertEqual(self.window.workspaces.currentWidget(), page)

    def test_database_migration_requires_stopped_playout_and_clear_history_does_not_stop(self):
        self.controller.perform("playlist.play")
        self.wait(lambda: self.engine.playlist.status()["state"] == "playing")
        self.controller.perform("playlist.pause")
        values = self.config.snapshot()
        values["database"]["backend"] = "mysql"
        with self.assertRaisesRegex(ValueError, "Stop playlist playback"):
            self.controller.apply_settings(values)
        self.controller.perform("playlist.clear_history", {"id": self.music})
        self.assertEqual(self.engine.playlist.status()["state"], "paused")
        self.assertEqual(self.engine.playlist.status()["current"]["id"], self.track["id"])

    def test_playlist_recording_tracks_and_two_radio_encoders_survive_scene_switch(self):
        values = self.config.snapshot()
        values["recording"].update(multitrack=True, audio_only=True, directory=str(self.config.directory / "recordings"))
        for identifier in ("icecast", "icecast_2"):
            values[identifier].update(host="example.invalid", password="test", selected=True)
        values["playlists"].update(program=False, radio=True, local_output=True)
        self.controller.apply_settings(values)
        self.controller.perform("source.tracks", {"id": PLAYLIST_SOURCE_ID, "tracks": [2, 6]})
        self.assertTrue(self.device_mock.call_args.args[0])
        self.engine.start()
        paths = iter([self.config.directory / "radio1.mp3", self.config.directory / "radio2.mp3"])
        radio_paths = []
        def local_output(kind, config, audio_fd, video_fd=None, destination=None):
            command = build_output_command(kind, config, audio_fd, video_fd, destination)
            if kind == "icecast":
                path = next(paths)
                radio_paths.append(path)
                command[-1] = str(path)
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_output):
            self.controller.perform("record.start")
            self.controller.perform("icecast.start")
        self.controller.perform("playlist.play")
        self.wait(lambda: self.engine.playlist.status()["position"] > .8)
        other = self.store.add_scene("New scene during song")
        self.controller.perform("scene.select", {"id": other})
        self.wait(lambda: self.engine.playlist.status()["position"] > 1.8)
        self.controller.perform("record.stop")
        self.controller.perform("icecast.stop")
        self.wait(lambda: not self.engine.finalizing)
        path = self.engine.outputs["record"].destination
        self.assertEqual(self.engine.outputs["record"].state, "stopped")
        for index in range(6):
            samples = decode(path, index)
            self.assertGreater(len(samples), 48000)
            if index in {1, 5}:
                self.assertGreater(spectrum(samples, 660), .15)
            else:
                self.assertLess(float(np.max(np.abs(samples))), .0001)
        self.assertEqual(len(radio_paths), 2)
        for path in radio_paths:
            samples = decode(path, 0)
            self.assertGreater(spectrum(samples, 660), .15)
        self.assertGreater(self.engine.playlist.status()["position"], 1.8)
        self.assertEqual(self.engine.playlist.status()["state"], "playing")


if __name__ == "__main__":
    unittest.main()
