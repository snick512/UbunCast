import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QT_AVAILABLE = bool(importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"))
if QT_AVAILABLE:
    from ubuncast.qt import Qt, QtCore, QtWidgets as W, BINDING
    if BINDING == "PySide6":
        from PySide6.QtTest import QTest
    else:
        from PyQt6.QtTest import QTest
    from ubuncast.config import ACCENTS, Config, DEFAULTS, source_defaults
    from ubuncast.controller import Controller
    from ubuncast.media.engine import Engine
    from ubuncast.storage import Store
    from ubuncast.ui.accessibility import sync_tree
    from ubuncast.ui.source_dialog import SourceDialog
    from ubuncast.ui.settings import SettingsDialog
    from ubuncast.ui.production import ProductionDialog
    from ubuncast.ui.widgets import MixerStrip, Meter
    from ubuncast.ui.window import Window
    from ubuncast.ui.theme import apply_theme, contrast_ratio, palette
    from ubuncast.ui.audio_cable import AudioCablePanel


@unittest.skipUnless(QT_AVAILABLE, "Qt 6 required")
class AccessibilityTests(unittest.TestCase):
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
        self.controller.store.close()
        self.temporary.cleanup()

    def test_inputs_and_pickers_are_named_at_the_actual_focus_target(self):
        for dialog in (SourceDialog(self.controller.scene_id, DEFAULTS["video"]),
                       SettingsDialog(self.controller), ProductionDialog(self.controller)):
            try:
                for path, (widget, kind) in dialog.form.fields.items():
                    with self.subTest(path=path):
                        self.assertTrue(widget.accessibleName())
                        self.assertTrue(widget.accessibleDescription())
                for chooser in dialog.findChildren(W.QPushButton):
                    if chooser.text() == "Choose…":
                        self.assertTrue(chooser.accessibleName().startswith("Choose "))
                        self.assertNotEqual(chooser.accessibleName(), "Choose…")
            finally:
                dialog.close()

    def test_help_exposes_its_content_and_validation_error_takes_focus(self):
        dialog = SourceDialog(self.controller.scene_id, DEFAULTS["video"])
        dialog.show()
        self.app.processEvents()
        try:
            help_labels = dialog.findChildren(W.QLabel, "fieldHelpText")
            body = next(label for label in help_labels if "Body is the low-frequency" in label.text())
            self.assertIn(body.text(), body.accessibleName())
            dialog.name.clear()
            dialog.save()
            self.app.processEvents()
            self.assertTrue(dialog.error.hasFocus())
            self.assertIn("Enter a source name", dialog.error.accessibleName())
            dialog.error.clear()
            self.assertNotIn("Enter a source name", dialog.error.accessibleName())
        finally:
            dialog.close()

    def test_gain_values_use_real_decibels_and_both_keyboard_controls_work(self):
        strip = MixerStrip({"id": "mic", "name": "Broadcast microphone", "gain_db": -12.5, "muted": False})
        changes = []
        strip.gain_changed.connect(lambda identifier, value: changes.append((identifier, value)))
        strip.show()
        self.app.processEvents()
        try:
            self.assertEqual(strip.gain.value(), -12.5)
            self.assertEqual(strip.slider.minimum(), -60)
            self.assertIn("Broadcast microphone", strip.slider.accessibleName())
            strip.gain.stepUp()
            self.assertAlmostEqual(changes[-1][1], -12.4)
            strip.slider.setFocus()
            before = strip.slider.value()
            QTest.keyClick(strip.slider, Qt.Key.Key_Right)
            self.app.processEvents()
            self.assertEqual(changes[-1][1], before + 1)
            strip.mute.click()
            self.assertTrue(strip.mute.isChecked())
            self.assertEqual(strip.mute.accessibleName(), "Mute Broadcast microphone")
        finally:
            strip.close()

    def test_meter_has_readable_units_without_a_high_frequency_text_stream(self):
        meter = Meter()
        self.assertTrue(meter.isReadOnly())
        initial = meter.text()
        meter.set_level(-12.3, -21.7)
        self.assertEqual(meter.text(), initial)
        with patch("ubuncast.ui.widgets.time.monotonic", return_value=meter.last_readout + 1.1):
            meter.set_level(-12.3, -21.7)
        self.assertIn("-12.3 dBFS", meter.text())
        self.assertIn("-21.7 dBFS", meter.text())

    def test_default_theme_contrast_in_all_accents_and_modes(self):
        for mode in ("light", "dark"):
            for accent in ACCENTS:
                with self.subTest(mode=mode, accent=accent):
                    appearance = {**DEFAULTS["appearance"], "mode": mode, "accent": accent}
                    colors = palette(appearance)
                    for backdrop in ("bg", "surface"):
                        for foreground in ("text", "muted", "accent", "error"):
                            self.assertGreaterEqual(contrast_ratio(colors[foreground], colors[backdrop]), 4.5)
                        for foreground in ("focus", "control_border"):
                            self.assertGreaterEqual(contrast_ratio(colors[foreground], colors[backdrop]), 3)
                    self.assertGreaterEqual(contrast_ratio(colors["accent"], colors["button_text"]), 4.5)
        for custom in ("#ffffff", "#000000"):
            colors = palette({**DEFAULTS["appearance"], "accent_color": custom})
            self.assertGreaterEqual(contrast_ratio(custom, colors["button_text"]), 4.5)

    def test_focus_styles_cover_special_controls_and_lists(self):
        apply_theme(self.app, DEFAULTS["appearance"])
        sheet = self.app.styleSheet()
        for selector in ("QPushButton#primary:focus", "QPushButton#quiet:focus",
                         "QListWidget:focus", "QTabBar::tab:focus",
                         "QPushButton#samplePad:checked:focus"):
            self.assertIn(selector, sheet)

    def test_audio_cable_uses_app_neutral_accessible_description(self):
        panel = AudioCablePanel(lambda *_: None)
        try:
            self.assertIn("system microphone inputs", panel.enable.accessibleDescription())
            self.assertNotIn("Discord", panel.enable.accessibleDescription())
            panel.update_state({"enabled": True, "state": "active", "error": "", "dropped_blocks": 0})
            self.assertIn("Main mix", panel.status.accessibleName())
        finally:
            panel.close()

    def test_refresh_keeps_existing_table_items_and_selection(self):
        tree = W.QTreeWidget()
        sync_tree(tree, [("first", ["First"]), ("second", ["Second"])])
        selected = tree.topLevelItem(1)
        tree.setCurrentItem(selected)
        sync_tree(tree, [("first", ["First updated"]), ("second", ["Second"])])
        self.assertIs(tree.currentItem(), selected)
        sync_tree(tree, [("second", ["Second"]), ("first", ["First updated"])])
        self.assertIs(tree.currentItem(), selected)
        self.assertEqual(tree.indexOfTopLevelItem(selected), 0)

    def test_dashboard_icons_and_keyboard_preview_have_named_alternatives(self):
        identifier = self.store.save_source({"scene_id": self.controller.scene_id, "name": "Title layer", "kind": "color", "settings": source_defaults("color")})
        self.controller.refresh_sources()
        window = Window(self.controller)
        try:
            window.update_sources(self.store.sources(self.controller.scene_id))
            window.source_list.setCurrentItem(window.source_list.topLevelItem(0))
            window.selected_source()
            buttons = {button.accessibleName(): button for button in window.findChildren(W.QPushButton)}
            self.assertIn("Delete active scene", buttons)
            self.assertIn("Delete selected source", buttons)
            self.assertIn("Move selected source up", buttons)
            self.assertEqual(window.theme_toggle.accessibleName(), "Light mode")
            QTest.keyClick(window.preview, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
            self.assertEqual(self.store.source(identifier)["settings"]["x"], 10)
            self.assertIn("X 10", window.preview.accessibleName())
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
