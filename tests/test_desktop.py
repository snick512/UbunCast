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

    def test_expired_remote_commands_never_start_an_output(self):
        request = Request("record.start", {}, time.monotonic() - 1)
        self.controller.requests.put_nowait(request)
        self.controller.tick()
        self.assertIsInstance(request.error, TimeoutError)
        self.assertTrue(request.event.is_set())
        self.assertNotIn("record", self.engine.outputs)


if __name__ == "__main__":
    unittest.main()
