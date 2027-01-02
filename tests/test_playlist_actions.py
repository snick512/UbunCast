"""Exercise playlist buttons, modal pickers and imports from an empty studio."""

import os
from pathlib import Path
import shutil
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from ubuncast.qt import QtCore, QtWidgets as W
from ubuncast.controller import Controller
from ubuncast.media.engine import Engine
from ubuncast.ui.window import Window
from tests.test_playlists import LibraryFixture
from tests import test_playlists as playlist_tests


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class PlaylistActionTests(LibraryFixture, unittest.TestCase):
    add_tone = playlist_tests.PlayoutTests.add_tone

    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        super().setUp()
        self.engine = Engine(self.config.values, self.config.directory)
        self.controller = Controller(self.config, self.store, self.engine)
        self.device = patch.object(self.engine, "_set_playback")
        self.device.start()
        self.window = Window(self.controller)
        self.window.workspace.setCurrentIndex(1)
        self.window.show()
        self.page = self.window.playlist_page
        self.app.processEvents()

    def tearDown(self):
        self.window.closing = True
        self.window.timer.stop()
        self.window.close()
        self.engine.shutdown()
        self.device.stop()
        self.store = self.controller.store
        super().tearDown()

    def button(self, text):
        return next(button for button in self.page.findChildren(W.QPushButton) if button.text() == text)

    def wait(self, predicate, timeout=6):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            self.window.tick()
            if predicate():
                return
            time.sleep(.01)
        self.fail("Timed out: " + repr(self.engine.playlist_importer.status()) + " " + self.page.error.text())

    def media(self, title="Song [live] é", seconds=.3):
        temporary_playlist = self.library.save("Fixture")
        entry = self.add_tone(temporary_playlist, title, seconds)
        self.library.delete(temporary_playlist)
        return Path(entry["path"])

    def choose(self, text, paths=(), cancel=False, on_open=None):
        seen, errors = [], []
        def accept():
            dialog = self.app.activeModalWidget()
            if not isinstance(dialog, W.QFileDialog):
                errors.append("The media picker did not open.")
                return
            seen.append(dialog.fileMode())
            try:
                if on_open:
                    on_open()
                if cancel:
                    dialog.reject()
                else:
                    dialog.findChild(W.QLineEdit, "fileNameEdit").setText(" ".join('"' + str(path) + '"' for path in paths))
                    dialog.accept()
            except Exception as exc:
                errors.append(str(exc))
                dialog.reject()
        def reject():
            dialog = self.app.activeModalWidget()
            if dialog:
                errors.append("The media picker did not accept the selected path.")
                dialog.reject()
        timer, deadline = QtCore.QTimer(), QtCore.QTimer()
        for clock, delay, callback in ((timer, 50, accept), (deadline, 2500, reject)):
            clock.setSingleShot(True)
            clock.timeout.connect(callback)
            clock.start(delay)
        try:
            self.button(text).click()
        finally:
            timer.stop()
            deadline.stop()
        self.assertTrue(seen, "Clicking " + text + " silently did nothing.")
        self.assertEqual(errors, [])

    def test_add_files_to_empty_library_creates_playlist_and_shows_tracks(self):
        first, second = self.media("First song"), self.media("Second song")
        self.choose("Add files", [first, second])
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.assertEqual(len(self.library.lists()), 1)
        selected = self.page.selector.currentData()
        self.assertEqual(self.config.values["playlists"]["primary"], selected)
        self.assertEqual(len(self.library.entries(selected)), 2)
        self.assertEqual(self.page.tracks.topLevelItemCount(), 2)
        self.assertEqual(self.engine.playlist.status()["state"], "stopped")

    def test_add_folder_to_empty_library_includes_nested_uppercase_files(self):
        source = self.media()
        directory = self.config.directory / "Music folder"
        (directory / "nested").mkdir(parents=True)
        shutil.copy(source, directory / "TOP.WAV")
        shutil.copy(source, directory / "nested" / "more.wav")
        (directory / "notes.txt").write_text("Not audio")
        self.choose("Add folder", [directory])
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.assertEqual(self.page.tracks.topLevelItemCount(), 2)
        self.assertIn("Music folder", self.page.selector.currentText())

    def test_cancel_first_import_keeps_library_empty(self):
        self.choose("Add files", cancel=True)
        self.choose("Add folder", cancel=True)
        self.assertEqual(self.library.lists(), [])
        self.assertFalse(self.engine.playlist_importer.status()["active"])

    def test_import_to_existing_playlist_selects_primary_when_none_is_set(self):
        selected = self.library.save("Existing music")
        self.controller.playlists_changed()
        self.window.tick()
        self.assertEqual(self.page.selector.currentData(), selected)
        self.assertEqual(self.config.values["playlists"]["primary"], "")
        self.choose("Add files", [self.media()])
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.assertEqual(self.config.values["playlists"]["primary"], selected)
        self.assertEqual(self.page.tracks.topLevelItemCount(), 1)

    def test_new_playlist_import_search_reorder_remove_rename_and_delete(self):
        with patch("ubuncast.ui.playlists.W.QInputDialog.getText", return_value=("My music", True)):
            self.button("New").click()
        selected = self.page.selector.currentData()
        first, second = self.media("First song"), self.media("Second song")
        self.page.search.setText("a search that would hide imported songs")
        self.choose("Add files", [first, second])
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.assertEqual(self.page.search.text(), "")
        self.assertEqual(self.page.tracks.topLevelItemCount(), 2)
        self.page.tracks.setCurrentItem(self.page.tracks.topLevelItem(1))
        self.button("↑").click()
        self.assertEqual(self.library.entries(selected)[0]["title"], "Second song")
        self.button("Remove").click()
        self.assertEqual(len(self.library.entries(selected)), 1)
        self.page.mode.setCurrentIndex(self.page.mode.findData("shuffle"))
        self.page.memory.setValue(17)
        self.assertEqual(self.library.get(selected)["mode"], "shuffle")
        self.assertEqual(self.library.get(selected)["memory"], 17)
        with patch("ubuncast.ui.playlists.W.QInputDialog.getText", return_value=("Renamed", True)):
            self.button("Rename").click()
        self.assertEqual(self.library.get(selected)["name"], "Renamed")
        with patch("ubuncast.ui.playlists.W.QMessageBox.question", return_value=W.QMessageBox.StandardButton.Yes):
            self.button("Delete").click()
        self.assertEqual(self.library.lists(), [])
        self.assertTrue(first.is_file() and second.is_file())

    def test_import_failure_displays_reason_and_can_retry(self):
        source = self.media()
        values = self.config.snapshot()
        values["encoder"]["ffprobe"] = "missing-ubuncast-ffprobe"
        self.controller.apply_settings(values)
        self.choose("Add files", [source])
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.assertIn("ffprobe", self.page.import_status.text().lower())
        self.assertEqual(self.page.tracks.topLevelItemCount(), 0)
        values["encoder"]["ffprobe"] = "ffprobe"
        self.controller.apply_settings(values)
        self.choose("Add files", [source])
        # Worker completion and the queued GUI refresh are separate events.
        self.wait(lambda: not self.engine.playlist_importer.status()["active"]
                  and self.page.tracks.topLevelItemCount() == 1)
        self.assertEqual(self.page.tracks.topLevelItemCount(), 1)

    def test_file_picker_keeps_its_target_and_duplicate_import_needs_no_probe(self):
        first, second = self.library.save("First"), self.library.save("Second")
        self.controller.playlists_changed()
        self.window.tick()
        self.page.selector.setCurrentIndex(self.page.selector.findData(first))
        source = self.media()
        self.choose("Add files", [source], on_open=lambda: self.page.selector.setCurrentIndex(self.page.selector.findData(second)))
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.assertEqual(len(self.library.entries(first)), 1)
        self.assertEqual(len(self.library.entries(second)), 0)
        self.page.selector.setCurrentIndex(self.page.selector.findData(first))
        with patch("ubuncast.media.playlist.probe_pad_media", side_effect=AssertionError("Duplicate must not be probed again")):
            self.choose("Add files", [source])
            self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.assertEqual(self.engine.playlist_importer.status()["skipped"], 1)

    def test_rotation_edits_survive_live_mixer_changes(self):
        source = self.media()
        self.choose("Add files", [source])
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.page.form.fields["playlists.interval_min"][0].setValue(12)
        self.controller.perform("source.gain", {"id": "__playlist__", "value": -6})
        self.window.tick()
        self.assertEqual(self.page.form.fields["playlists.interval_min"][0].value(), 12)
        self.assertEqual(self.page.form.fields["playlists.gain_db"][0].value(), -6)
        self.button("Apply rotation & routing").click()
        self.assertEqual(self.config.values["playlists"]["interval_min"], 12)
        self.assertEqual(self.config.values["playlists"]["gain_db"], -6)

    def test_rotation_settings_and_transport_run_music_ads_and_music(self):
        source = self.media("Music", seconds=.5)
        self.choose("Add files", [source])
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        primary = self.page.selector.currentData()
        with patch("ubuncast.ui.playlists.W.QInputDialog.getText", return_value=("Commercials", True)):
            self.button("New").click()
        secondary = self.page.selector.currentData()
        ads = [self.media("Ad " + str(i)) for i in range(3)]
        self.choose("Add files", ads)
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.page.mode.setCurrentIndex(self.page.mode.findData("shuffle"))
        fields = self.page.form.fields
        fields["playlists.secondary"][0].setCurrentIndex(fields["playlists.secondary"][0].findData(secondary))
        fields["playlists.rotation"][0].setChecked(True)
        for key in ("interval_min", "interval_max"):
            fields["playlists." + key][0].setValue(.1)
        for key in ("break_min", "break_max"):
            fields["playlists." + key][0].setValue(2)
        self.button("Apply rotation & routing").click()
        self.assertEqual(self.page.error.text(), "")
        self.assertEqual(self.config.values["playlists"]["primary"], primary)
        self.assertEqual(self.config.values["playlists"]["secondary"], secondary)
        self.engine.start()
        self.page.play_pause.click()
        self.wait(lambda: self.engine.playlist.status()["state"] == "playing")
        # Move the music clock close to its configured boundary; the current
        # real song must still finish before the two-track commercial break.
        with self.engine.playlist.lock:
            self.engine.playlist.rotation.elapsed = 5.99
            self.engine.playlist._invalidate()
        self.wait(lambda: self.engine.playlist.status()["current"]["role"] == "secondary")
        self.wait(lambda: self.engine.playlist.status()["current"]["role"] == "primary")
        recent = self.engine.playlist.orders[secondary].snapshot()["recent"]
        self.assertEqual(len(recent), 2)
        self.assertEqual(len(set(recent)), 2)
        self.assertLess(self.engine.playlist.status()["music_seconds"], .5)

    def test_unsupported_selection_has_visible_result(self):
        path = self.config.directory / "notes.txt"
        path.write_text("Not media")
        self.choose("Add files", [path])
        self.wait(lambda: not self.engine.playlist_importer.status()["active"])
        self.assertIn("No supported media files found", self.page.import_status.text())
        self.assertIn("1 unsupported", self.page.import_status.text())
        self.assertFalse(self.button("Remove").isEnabled())
        self.assertTrue(self.button("Add files").isEnabled())
