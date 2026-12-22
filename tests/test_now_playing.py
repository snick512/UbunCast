"""Automatic playlist overlays, placement presets and real composed recordings."""

from collections import deque
import importlib.util
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from ubuncast.config import Config, source_defaults, validate_source
from ubuncast.media.now_playing import now_playing_text
from ubuncast.storage import Store

QT_AVAILABLE = bool(importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"))
if QT_AVAILABLE:
    from ubuncast.qt import Qt, QtCore, QtGui, QtWidgets as W
    from ubuncast.controller import Controller
    from ubuncast.media.engine import Engine
    from ubuncast.media.text_overlay import overlay_layout, draw_overlay
    from ubuncast.ui.now_playing import PlacementPicker, NowPlayingPreview
    from ubuncast.ui.source_dialog import SourceDialog


def playing(title="First song", artist="Artist", *, state="playing", role="primary"):
    return {"state": state, "current": {"id": title, "title": title, "artist": artist, "role": role},
            "next": {"title": "Prepared song", "artist": "Lookahead"}}


class NowPlayingPolicyTests(unittest.TestCase):
    def test_current_song_updates_and_never_shows_lookahead_or_private_path(self):
        settings = source_defaults("now_playing")
        state = playing()
        state["current"]["path"] = "/private/music/secret.wav"
        self.assertEqual(now_playing_text(state, settings), "Now playing: Artist — First song")
        state["current"].update(title="Second song", artist="Second artist")
        self.assertEqual(now_playing_text(state, settings), "Now playing: Second artist — Second song")
        state["current"].update(title="Filename fallback", artist="")
        self.assertEqual(now_playing_text(state, settings), "Now playing: Filename fallback")
        settings["now_playing"].update(show_artist=False, prefix="")
        self.assertEqual(now_playing_text(playing(), settings), "First song")
        self.assertEqual(now_playing_text(playing("<b>Song</b>\nTitle", "Artist\tName"), settings), "<b>Song</b> Title")

    def test_pause_stop_rotation_and_disabled_player_never_leave_stale_titles(self):
        settings = source_defaults("now_playing")
        self.assertEqual(now_playing_text(playing(state="paused"), settings), "Now playing: Artist — First song")
        settings["now_playing"].update(show_when_paused=False, idle_text="Live with Ty")
        for state in ("paused", "stopped", "loading", "finished", "failed"):
            self.assertEqual(now_playing_text(playing(state=state), settings), "Live with Ty")
        self.assertEqual(now_playing_text(None, settings), "Live with Ty")
        self.assertEqual(now_playing_text({"state": "playing", "current": None}, settings), "Live with Ty")
        self.assertIn("Station ID", now_playing_text(playing("Station ID", role="secondary"), settings))
        settings["now_playing"]["show_secondary"] = False
        self.assertEqual(now_playing_text(playing("Station ID", role="secondary"), settings), "Live with Ty")
        settings["now_playing"]["idle_text"] = ""
        self.assertEqual(now_playing_text(playing(state="stopped"), settings), "")

    def test_source_settings_validate_types_ranges_and_preserve_defaults(self):
        for key, value in (("position", "middle"), ("alignment", []), ("show_artist", 1),
                           ("prefix", "line\nbreak"), ("idle_text", "x" * 513),
                           ("background", "red"), ("background_opacity", 2),
                           ("margin_percent", float("nan")), ("max_lines", True), ("max_chars", 0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_source("now_playing", {"now_playing": {key: value}})
        for invalid in ([], "text", None):
            with self.assertRaises(ValueError):
                validate_source("now_playing", {"now_playing": invalid})
        saved = validate_source("now_playing", {"now_playing": {"alignment": "right"}})
        self.assertEqual(saved["now_playing"]["position"], "top")
        self.assertEqual(saved["now_playing"]["alignment"], "right")


@unittest.skipUnless(QT_AVAILABLE, "Qt 6 required")
class NowPlayingDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        values = self.config.snapshot()
        values["video"].update(width=320, height=180, fps=10)
        values["recording"]["directory"] = self.temporary.name
        values["playlists"].update(local_output=False, repeat=False)
        self.config.save(values)
        self.store = Store(self.config.directory, values["database"])
        self.engine = Engine(values, self.config.directory)
        self.controller = Controller(self.config, self.store, self.engine)

    def tearDown(self):
        self.engine.shutdown()
        self.controller.collect_completions()
        self.controller.store.close()
        self.temporary.cleanup()

    def wait(self, predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.015)
        self.fail("Timed out: " + repr(self.engine.playlist.status()))

    def test_nine_one_click_placements_font_controls_accessibility_and_persistence(self):
        dialog = SourceDialog(self.controller.scene_id, self.config.values["video"], playlist_status=lambda: playing())
        dialog.kind.setCurrentIndex(dialog.kind.findData("now_playing"))
        picker = dialog.findChild(PlacementPicker)
        fields = dialog.form.fields
        for index in range(9):
            picker.group.button(index).click()
            settings = dialog.form.read()["settings"]
            self.assertEqual(settings["now_playing"]["position"], ("top", "center", "bottom")[index // 3])
            self.assertEqual(settings["now_playing"]["alignment"], ("left", "center", "right")[index % 3])
            rect, _, _, _ = overlay_layout("Artist — Title", settings, 1280, 720, style_key="now_playing")
            self.assertTrue(QtCore.QRectF(0, 0, 1280, 720).contains(rect))
            if index % 3 == 1: self.assertAlmostEqual(rect.center().x(), 640)
            if index // 3 == 1: self.assertAlmostEqual(rect.center().y(), 360)
        picker.group.button(2).click()
        fields["settings.font_size"][0].setValue(48)
        fields["settings.now_playing.italic"][0].setChecked(True)
        fields["settings.now_playing.prefix"][0].setText("On air:")
        for widget, _ in fields.values():
            self.assertTrue(widget.accessibleName())
            self.assertTrue(widget.accessibleDescription())
        dialog.show()
        dialog.tabs.setCurrentIndex(1)
        self.app.processEvents()
        self.assertTrue(any(preview.timer.isActive() for preview in dialog.findChildren(NowPlayingPreview)))
        dialog.save()
        self.assertEqual(dialog.error.text(), "")
        self.assertTrue(all(not preview.timer.isActive() for preview in dialog.findChildren(NowPlayingPreview)))
        identifier = self.store.save_source(dialog.result_source)
        self.controller.refresh_sources().result(timeout=3)
        saved = self.store.source(identifier)["settings"]
        self.assertEqual((saved["now_playing"]["position"], saved["now_playing"]["alignment"]), ("top", "right"))
        self.assertEqual(saved["font_size"], 48)
        self.assertTrue(saved["now_playing"]["italic"])
        self.assertEqual(saved["now_playing"]["prefix"], "On air:")
        self.assertEqual(overlay_layout("Size", saved, 1920, 1080, style_key="now_playing")[1].pixelSize(), 72)
        self.assertNotIn(identifier, self.engine.decoders)
        self.assertEqual(self.engine.captions.snapshot(), {})
        # Retired source-type pages must be safe in a later nested event loop.
        file_dialog = W.QFileDialog()
        file_dialog.setOption(W.QFileDialog.Option.DontUseNativeDialog)
        QtCore.QTimer.singleShot(30, file_dialog.reject)
        file_dialog.exec()

    def test_plain_text_pixels_and_source_opacity_use_the_shared_canvas(self):
        settings = source_defaults("now_playing")
        settings["now_playing"].update(position="top", alignment="right")
        image = QtGui.QImage(1280, 720, QtGui.QImage.Format.Format_RGB888)
        image.fill(QtGui.QColor("#000000"))
        painter = QtGui.QPainter(image)
        draw_overlay(painter, "Artist — Song", settings, 1280, 720, style_key="now_playing")
        painter.end()
        pixels = np.frombuffer(image.constBits(), np.uint8).reshape(720, image.bytesPerLine())[:, :3840].reshape(720, 1280, 3)
        self.assertGreater(np.count_nonzero(pixels[:150, 640:]), 10)
        self.assertEqual(np.count_nonzero(pixels[360:]), 0)
        settings["opacity"] = 0
        image.fill(QtGui.QColor("#000000"))
        painter = QtGui.QPainter(image)
        draw_overlay(painter, "Artist — Song", settings, 1280, 720, style_key="now_playing")
        painter.end()
        self.assertEqual(np.count_nonzero(np.frombuffer(image.constBits(), np.uint8)), 0)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_tracks_update_automatically_in_preview_and_real_recording_without_gui_ticks(self):
        music = self.controller.library.save("Show music")
        for title, frequency in (("First song", 440), ("Second song", 880)):
            path = self.config.directory / (title + ".wav")
            samples = (np.sin(np.arange(96000) * 2 * np.pi * frequency / 48000) * 4000).astype("<i2")
            with wave.open(str(path), "wb") as stream:
                stream.setnchannels(1)
                stream.setsampwidth(2)
                stream.setframerate(48000)
                stream.writeframes(samples.tobytes())
            self.controller.library.add(music, path, {"title": title, "artist": "Test artist", "duration": 2})
        values = self.config.snapshot()
        values["playlists"]["primary"] = music
        self.controller.apply_settings(values)
        self.controller.playlists_changed()
        settings = source_defaults("now_playing")
        settings["now_playing"]["position"] = "bottom"
        identifier = self.store.save_source({"scene_id": self.controller.scene_id, "name": "Song title",
                                             "kind": "now_playing", "settings": settings})
        self.controller.refresh_sources().result(timeout=3)
        observed = deque(maxlen=200)
        def render(painter, text, source_settings, width, height, **kwargs):
            observed.append(text)
            return draw_overlay(painter, text, source_settings, width, height, **kwargs)
        with patch("ubuncast.media.engine.draw_overlay", side_effect=render):
            self.engine.start()
            self.engine.playlist.command("play")
            self.wait(lambda: "Now playing: Test artist — First song" in observed)
            self.engine.start_output("record")
            self.wait(lambda: "Now playing: Test artist — Second song" in observed)
            # Pausing keeps the current title by default; an appearance edit is live.
            self.engine.playlist.command("pause")
            source = self.store.source(identifier)
            source["settings"]["now_playing"].update(prefix="Playing:", position="top", alignment="right")
            self.store.save_source(source)
            self.controller.refresh_sources().result(timeout=3)
            self.wait(lambda: observed and observed[-1] == "Playing: Test artist — Second song")
            self.engine.playlist.command("stop")
            self.wait(lambda: observed and observed[-1] == "")
            self.controller.perform("source.visible", {"id": identifier, "value": False})
            time.sleep(.15)
            count = len(observed)
            time.sleep(.15)
            self.assertEqual(len(observed), count)
            self.engine.stop_output("record")
            self.wait(lambda: not self.engine.finalizing)
        recording = self.engine.outputs["record"]
        self.assertEqual(recording.state, "stopped", recording.error)
        decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(recording.destination), "-frames:v", "1",
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, timeout=10, check=True)
        frame = np.frombuffer(decoded.stdout, np.uint8).reshape(180, 320, 3)
        self.assertGreater(np.count_nonzero(frame[120:] > 100), 20)
        self.assertEqual(np.count_nonzero(frame[:80] > 100), 0)


if __name__ == "__main__":
    unittest.main()
