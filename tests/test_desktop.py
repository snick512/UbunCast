import copy
import importlib.util
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QT_AVAILABLE = bool(importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"))
if QT_AVAILABLE:
    from ubuncast.qt import QtGui, QtWidgets as W
    from ubuncast.config import Config, source_defaults
    from ubuncast.controller import Controller, Request
    from ubuncast.console import Console
    from ubuncast.media.engine import Engine
    from ubuncast.storage import Store
    from ubuncast.ui.settings import SettingsDialog
    from ubuncast.ui.source_dialog import SourceDialog
    from ubuncast.ui.production import ProductionDialog
    from ubuncast.ui.window import Window


@unittest.skipUnless(QT_AVAILABLE, "Qt 6 is required")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.config = Config(self.directory)
        self.store = Store(self.directory, self.config.values["database"])
        self.engine = Engine(self.config.values, self.directory)
        self.controller = Controller(self.config, self.store, self.engine)
        self.console = Console(self.controller)
        self.controller.console = self.console

    def tearDown(self):
        self.console.stop()
        self.engine.shutdown()
        self.controller.store.close()
        self.temporary.cleanup()

    def test_whisper_settings_choose_models_and_preserve_custom_server_model(self):
        dialog = SettingsDialog(self.controller)
        fields = dialog.form.fields
        backend = fields["whisper.backend"][0]
        local_model = fields["whisper.local_model"][0]
        server_model = fields["whisper.api_model"][0]
        self.assertFalse(server_model.isEnabled())
        local_model.setCurrentIndex(local_model.findData("small"))
        dialog.save(False)
        self.assertEqual(self.config.values["whisper"]["local_model"], "small")
        backend.setCurrentIndex(backend.findData("server"))
        self.assertFalse(local_model.isEnabled())
        self.assertTrue(server_model.isEnabled())
        server_model.setCurrentText("my/custom-whisper")
        fields["whisper.api_key"][0].setText("private-ui-token")
        self.assertEqual(fields["whisper.api_key"][0].echoMode(), W.QLineEdit.EchoMode.Password)
        dialog.save(False)
        self.assertEqual(dialog.error.text(), "")
        self.assertEqual(self.config.values["whisper"]["api_model"], "my/custom-whisper")
        reopened = SettingsDialog(self.controller)
        self.assertEqual(reopened.form.read()["whisper"]["api_model"], "my/custom-whisper")
        reopened.form.set_values(self.config.snapshot())
        source = SourceDialog(self.controller.scene_id, self.config.values["video"], whisper=self.config.values["whisper"])
        source.kind.setCurrentIndex(source.kind.findData("captions"))
        self.assertFalse(source.form.fields["settings.caption.model"][0].isEnabled())
        source.form.fields["settings.caption.language"][0].setText("fr")
        source.form.fields["settings.caption.translate"][0].setChecked(True)
        source.save()
        self.assertEqual(source.error.text(), "")
        identifier = self.store.save_source(source.result_source)
        self.assertEqual(self.store.source(identifier)["settings"]["caption"]["language"], "fr")

    def test_dashboard_appearance_and_source_settings_persist(self):
        window = Window(self.controller)
        try:
            dialog = SettingsDialog(self.controller, window)
            dialog.applied.connect(window.apply_appearance)
            dialog.form.fields["appearance.mode"][0].setCurrentIndex(1)
            dialog.form.fields["appearance.font_size"][0].setValue(13.5)
            dialog.form.fields["appearance.accent"][0].setCurrentIndex(1)
            dialog.save(False)
            self.assertEqual(dialog.error.text(), "")
            self.assertEqual(self.app.font().pointSizeF(), 13.5)
            self.assertEqual(Config(self.directory).values["appearance"]["mode"], "light")
            settings = source_defaults("microphone")
            settings["radio"] = False
            source_id = self.store.save_source({"scene_id": self.controller.scene_id, "name": "USB", "kind": "microphone", "settings": settings})
            source_dialog = SourceDialog(self.controller.scene_id, self.config.values["video"], self.store.source(source_id), window)
            source_dialog.form.fields["settings.processing.ratio"][0].setValue(4.5)
            source_dialog.save()
            self.store.save_source(source_dialog.result_source)
            saved = self.store.source(source_id)
            self.assertEqual(saved["settings"]["processing"]["ratio"], 4.5)
            self.assertFalse(saved["settings"]["radio"])
        finally:
            window.close()

    def test_failed_console_bind_preserves_saved_settings(self):
        original = self.config.snapshot()
        candidate = copy.deepcopy(original)
        candidate["console"]["enabled"] = True
        with patch("ubuncast.console.ConsoleServer", side_effect=OSError("Port in use")):
            with self.assertRaisesRegex(ValueError, "Cannot start web console"):
                self.controller.apply_settings(candidate)
        self.assertEqual(self.config.values, original)
        self.assertEqual(Config(self.directory).values, original)
        self.assertIsNone(self.console.server)

    def test_voice_presets_and_effect_toggles_round_trip(self):
        dialog = SourceDialog(self.controller.scene_id, self.config.values["video"])
        fields = dialog.form.fields
        preset = fields["settings.processing.preset"][0]
        preset.setCurrentIndex(preset.findData("Clean"))
        self.assertFalse(fields["settings.processing.noise_mode"][0].isEnabled())
        preset.setCurrentIndex(preset.findData("Radio Ready Production"))
        mode = fields["settings.processing.noise_mode"][0]
        self.assertTrue(mode.isEnabled())
        self.assertEqual(mode.currentData(), "balanced")
        self.assertTrue(fields["settings.processing.compressor2_enabled"][0].isChecked())
        self.assertFalse(fields["settings.processing.noise_floor_db"][0].isEnabled())
        mode.setCurrentIndex(mode.findData("increased"))
        self.assertTrue(fields["settings.processing.noise_floor_db"][0].isEnabled())
        fields["settings.processing.eq_enabled"][0].setChecked(False)
        self.assertFalse(fields["settings.processing.presence_db"][0].isEnabled())
        dialog.save()
        self.assertEqual(dialog.error.text(), "")
        identifier = self.store.save_source(dialog.result_source)
        reopened = SourceDialog(self.controller.scene_id, self.config.values["video"], self.store.source(identifier))
        self.assertEqual(reopened.form.read()["settings"]["processing"]["noise_mode"], "increased")
        self.assertFalse(reopened.form.read()["settings"]["processing"]["eq_enabled"])

    @unittest.skipUnless(__import__("shutil").which("ffmpeg"), "FFmpeg required")
    def test_production_dialog_saves_preferences_and_catalogs_completed_copy(self):
        import subprocess
        source = self.directory / "input.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=4:r=48000", str(source)],
                       capture_output=True, timeout=10, check=True)
        dialog = ProductionDialog(self.controller, str(source))
        dialog.form.fields["job.directory"][0].setText(str(self.directory))
        dialog.form.fields["production.target_lufs"][0].setValue(-18)
        dialog.start()
        self.assertIsNotNone(dialog.future, dialog.status.text())
        deadline = time.monotonic() + 10
        while dialog.future is not None and time.monotonic() < deadline:
            self.app.processEvents()
            dialog.poll()
            time.sleep(.025)
        self.assertIsNone(dialog.future, dialog.status.text())
        self.assertTrue(dialog.status.text().startswith("Saved:"), dialog.status.text())
        self.assertEqual(Config(self.directory).values["production"]["target_lufs"], -18)
        self.assertEqual(self.store.recordings()[0]["kind"], "production")

    def test_expired_remote_commands_never_start_an_output(self):
        request = Request("record.start", {}, time.monotonic() - 1)
        self.controller.requests.put_nowait(request)
        self.controller.tick()
        self.assertIsInstance(request.error, TimeoutError)
        self.assertTrue(request.event.is_set())
        self.assertNotIn("record", self.engine.outputs)


if __name__ == "__main__":
    unittest.main()
