"""Real sample playback, scene cleanup, persisted assignments and native pad controls."""

import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from ubuncast.config import DEFAULTS, Config, has_audio, source_defaults, validate, validate_source
from ubuncast.media.isolation import isolation_plan
from ubuncast.media.sample_pad import SamplePad
from ubuncast.media.output import build_output_command
from tests import test_media as media_tests, test_desktop as desktop_tests

QT_AVAILABLE, FFMPEG_AVAILABLE = media_tests.QT_AVAILABLE, media_tests.FFMPEG_AVAILABLE
if QT_AVAILABLE:
    from ubuncast.qt import Qt, QtCore, QtWidgets as W, BINDING
    if BINDING == "PySide6":
        from PySide6.QtTest import QTest
    else:
        from PyQt6.QtTest import QTest
    from ubuncast.ui.settings import SettingsDialog
    from ubuncast.ui.source_dialog import SourceDialog
    from ubuncast.ui.window import Window


def write_wav(path, seconds=.3, frequency=440):
    samples = np.sin(np.arange(round(48000 * seconds)) * frequency * 2 * np.pi / 48000) * .15
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        output.writeframes((samples * 32767).astype("<i2").tobytes())


def source(path, identifier="pad"):
    settings = source_defaults("sample_pad")
    settings["pads"]["1"].update(path=str(path), label="First sound")
    return {"id": identifier, "scene_id": "scene", "kind": "sample_pad", "name": "Sound effects",
            "settings": settings, "gain_db": 0, "muted": False, "visible": True}


class PadConfigurationTests(unittest.TestCase):
    def test_defaults_are_ten_independent_slots_and_optional_shortcuts(self):
        settings = source_defaults("sample_pad")
        self.assertEqual(len(settings["pads"]), 10)
        settings["pads"]["1"]["label"] = "Changed"
        self.assertEqual(settings["pads"]["2"]["label"], "")
        self.assertEqual(source_defaults("sample_pad")["pads"]["1"]["label"], "")
        self.assertFalse(settings["processing"]["enabled"])
        self.assertTrue(has_audio({"kind": "sample_pad"}))
        self.assertNotIn("pads", source_defaults("microphone"))
        self.assertTrue(all(value == "" for value in validate({})["sample_pad_shortcuts"].values()))

    def test_slots_validate_formats_types_and_limit_without_losing_positions(self):
        for pads in ({"11": {"path": "clip.wav"}}, [], {"1": None}, {"1": {"path": "clip.ogg"}},
                     {"1": {"label": False}}, {"1": {"path": "clip.wav\n"}}):
            with self.subTest(pads=pads), self.assertRaises(ValueError):
                validate_source("sample_pad", {"pads": pads})
        settings = validate_source("sample_pad", {"pads": {"10": {"path": "/media/LOUD.MP3"}}})
        self.assertEqual(settings["pads"]["10"]["path"], "/media/LOUD.MP3")
        self.assertEqual(settings["pads"]["1"]["path"], "")
        self.assertEqual(settings, validate_source("sample_pad", json.loads(json.dumps(settings))))


@unittest.skipUnless(FFMPEG_AVAILABLE, "FFmpeg required")
class PadPlaybackTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.wav = self.directory / "sound.wav"
        write_wav(self.wav)
        self.definition = source(self.wav)
        self.bank = None

    def tearDown(self):
        if self.bank:
            self.bank.stop()
            self.assertFalse(self.bank.thread.is_alive())
        self.temporary.cleanup()

    def start(self):
        plan = isolation_plan(self.definition["settings"]["processing"])
        self.bank = SamplePad(self.definition, DEFAULTS, plan).start()

    def collect(self, number, timeout=5):
        blocks = []
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            blocks.append(self.bank.pull())
            status = self.bank.status()[number - 1]
            if status["state"] in {"ready", "failed"}:
                return np.concatenate(blocks), status
            time.sleep(.02)
        self.fail(str(self.bank.status()))

    def test_wav_flac_and_mp3_play_once_and_idle_does_not_start_decoders(self):
        for number, suffix in ((2, "flac"), (3, "mp3")):
            path = self.directory / ("sound." + suffix)
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.wav), str(path)], capture_output=True, timeout=10, check=True)
            self.definition["settings"]["pads"][str(number)]["path"] = str(path)
        self.start()
        self.assertFalse(self.bank.voices)
        self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)
        for number in (1, 2, 3):
            with self.subTest(number=number):
                self.bank.trigger(number)
                audio, status = self.collect(number)
                self.assertEqual(status["state"], "ready", status)
                self.assertGreater(float(np.max(np.abs(audio))), .1)
                self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)

    def test_samples_shorter_than_one_mixer_block_keep_their_audio(self):
        write_wav(self.wav, seconds=.008)
        self.start()
        self.bank.trigger(1)
        audio, status = self.collect(1)
        self.assertEqual(status["state"], "ready")
        self.assertGreater(np.count_nonzero(np.abs(audio) > .01), 100)

    def test_bad_or_missing_file_does_not_break_other_slots(self):
        bad = self.directory / "broken.mp3"
        bad.write_bytes(b"not audio")
        self.definition["settings"]["pads"]["2"]["path"] = str(bad)
        self.start()
        for number in (0, 11, True, "1"):
            with self.subTest(number=number), self.assertRaises(ValueError):
                self.bank.trigger(number)
        with self.assertRaisesRegex(ValueError, "empty"):
            self.bank.trigger(10)
        self.bank.trigger(2)
        _, status = self.collect(2)
        self.assertEqual(status["state"], "failed")
        self.assertTrue(status["error"])
        self.bank.trigger(1)
        audio, status = self.collect(1)
        self.assertGreater(float(np.max(np.abs(audio))), .1)
        self.wav.unlink()
        self.bank.trigger(1)
        _, status = self.collect(1)
        self.assertIn("missing", status["error"])
        write_wav(self.wav)
        self.bank.trigger(1)
        _, status = self.collect(1)
        self.assertEqual(status["state"], "ready")

    def test_retrigger_requests_are_coalesced_and_stop_cancels_pending_sounds(self):
        self.start()
        entered, release = threading.Event(), threading.Event()
        def hold(*args):
            entered.set()
            release.wait(2)
        with patch.object(self.bank, "_switch", side_effect=hold):
            self.bank.trigger(1)
            self.assertTrue(entered.wait(1))
            for _ in range(200):
                self.bank.trigger(1)
            with self.bank.lock:
                self.assertLessEqual(len(self.bank.pending), 1)
            self.bank.stop_all()
            self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)
            self.assertEqual(self.bank.status()[0]["state"], "ready")
            release.set()

    def test_pause_resume_and_individual_stop_preserve_other_voices(self):
        write_wav(self.wav, seconds=3)
        self.definition["settings"]["pads"]["2"]["path"] = str(self.wav)
        self.start()
        def wait_for(predicate):
            end = time.monotonic() + 5
            while time.monotonic() < end:
                self.bank.pull()
                if predicate():
                    return
                time.sleep(.02)
            self.fail(str(self.bank.status()))
        self.bank.trigger(1)
        self.bank.trigger(2)
        wait_for(lambda: len(self.bank.voices) == 2)
        first = self.bank.voices[1][1]
        other = self.bank.voices[2][1]
        self.bank.trigger(1)
        self.assertEqual(self.bank.status()[0]["state"], "paused")
        for _ in range(15):
            self.bank.pull()
            time.sleep(.02)
        with first.lock:
            buffered = list(first.frames)
        self.assertLessEqual(len(buffered), 8)
        self.assertEqual(first.overruns, 0)
        self.bank.trigger(1)
        self.assertEqual(self.bank.status()[0]["state"], "playing")
        self.assertIs(self.bank.voices[1][1], first)
        self.assertIs(self.bank.voices[2][1], other)
        self.bank.stop_pad(1)
        wait_for(lambda: first.process.poll() is not None)
        self.assertEqual(self.bank.status()[0]["state"], "ready")
        self.assertIs(self.bank.voices[2][1], other)
        self.bank.stop_all()
        self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)
        wait_for(lambda: not self.bank.voices and other.process.poll() is not None)
        self.assertIsNotNone(other.process.poll())


@unittest.skipUnless(QT_AVAILABLE, "Qt 6 required")
class PadDesktopTests(unittest.TestCase):
    setUpClass = classmethod(desktop_tests.DesktopTests.setUpClass.__func__)
    setUp = desktop_tests.DesktopTests.setUp
    tearDown = desktop_tests.DesktopTests.tearDown

    def add_bank(self, name="Sound effects"):
        path = self.directory / "sample.wav"
        write_wav(path)
        definition = source(path)
        definition.pop("id")
        definition.update(name=name, scene_id=self.controller.scene_id)
        identifier = self.store.save_source(definition)
        self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
        self.controller.refresh_status()
        return identifier

    def test_source_editor_saves_ten_slots_and_accessible_picker_controls(self):
        path = self.directory / "jingle.wav"
        write_wav(path)
        dialog = SourceDialog(self.controller.scene_id, self.config.values["video"])
        try:
            dialog.kind.setCurrentIndex(dialog.kind.findData("sample_pad"))
            self.assertEqual(dialog.tabs.tabText(0), "Sounds")
            self.assertFalse(any(dialog.tabs.tabText(i) == "Position" for i in range(dialog.tabs.count())))
            dialog.form.fields["settings.pads.10.path"][0].setText(str(path))
            dialog.form.fields["settings.pads.10.label"][0].setText("Closing jingle")
            for number in range(1, 11):
                for key in ("path", "label"):
                    widget = dialog.form.fields[f"settings.pads.{number}.{key}"][0]
                    self.assertTrue(widget.accessibleName())
                    self.assertTrue(widget.accessibleDescription())
            dialog.save()
            self.assertEqual(dialog.error.text(), "")
            identifier = self.store.save_source(dialog.result_source)
            pads = self.store.source(identifier)["settings"]["pads"]
            self.assertEqual(len(pads), 10)
            self.assertEqual(pads["10"]["label"], "Closing jingle")
            self.assertEqual(pads["1"]["path"], "builtin:neon-boot.flac")
            self.assertEqual(sum(bool(pad["path"]) for pad in pads.values()), 5)
        finally:
            dialog.close()

    def test_shortcuts_have_their_own_section_and_reject_cross_section_conflicts(self):
        dialog = SettingsDialog(self.controller)
        try:
            self.assertEqual(dialog.shortcut_tabs.tabText(1), "Audio Pad")
            self.assertEqual(dialog.shortcut_tabs.tabText(2), "Video Pad")
            first = dialog.form.fields["sample_pad_shortcuts.1"][0]
            second = dialog.form.fields["sample_pad_shortcuts.2"][0]
            first.setText("Ctrl+R")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                dialog.read()
            first.setText("Ctrl+K")
            second.setText("Ctrl+K, Ctrl+1")
            with self.assertRaisesRegex(ValueError, "prefix"):
                dialog.read()
            first.setText("F8")
            second.clear()
            dialog.save(False)
            self.assertEqual(dialog.error.text(), "")
            self.assertEqual(Config(self.directory).values["sample_pad_shortcuts"]["1"], "F8")
            self.assertEqual(Config(self.directory).values["sample_pad_shortcuts"]["2"], "")
        finally:
            dialog.close()

    def test_source_split_buttons_and_optional_key_trigger_the_displayed_bank(self):
        first = self.add_bank()
        second = self.add_bank("Second bank")
        values = self.config.snapshot()
        values["sample_pad_shortcuts"].update({"1": "F8", "stop_all": "F7"})
        self.controller.apply_settings(values)
        window = Window(self.controller)
        window.show()
        window.activateWindow()
        self.app.processEvents()
        try:
            self.assertFalse(window.sample_pad.isHidden())
            self.assertEqual(window.sources_splitter.count(), 2)
            self.assertEqual(len(window.sample_pad.buttons), 10)
            pad = window.sample_pad.buttons[0]
            self.assertEqual(pad.width(), pad.height())
            self.assertIn("Audio Pad 1:", pad.accessibleName())
            self.assertFalse(window.sample_pad.buttons[9].isEnabled())
            window.sample_pad.select_source(second)
            with patch.object(self.engine, "sample_command") as command:
                pad.click()
                QTest.keyClick(window, Qt.Key.Key_F8)
                QTest.keyClick(window, Qt.Key.Key_F7)
                self.app.processEvents()
                self.assertEqual(command.call_args_list, [unittest.mock.call(second, 1), unittest.mock.call(second, 1), unittest.mock.call(second, None)])
            # Fader polling must preserve the visible bank and button objects.
            self.controller.perform("source.gain", {"id": first, "value": -3})
            window.tick()
            self.assertEqual(window.sample_pad.selector.currentData(), second)
            self.assertIs(window.sample_pad.buttons[0], pad)
            window.resize(900, 600)
            for _ in range(4):
                self.app.processEvents()
            self.assertGreaterEqual(window.sample_pad.scroll.viewport().height(), pad.height())
        finally:
            window.close()

    def test_bank_hides_in_other_scene_and_pad_is_not_a_visual_source(self):
        identifier = self.add_bank()
        window = Window(self.controller)
        try:
            item = window.source_list.topLevelItem(0)
            self.assertFalse(item.flags() & Qt.ItemFlag.ItemIsUserCheckable)
            window.source_list.setCurrentItem(item)
            QTest.keyClick(window.preview, Qt.Key.Key_Right)
            self.assertEqual(self.store.source(identifier)["settings"]["x"], 0)
            scene = self.store.add_scene("No pads")
            self.controller.perform("scene.select", {"id": scene})
            window.tick()
            self.assertTrue(window.sample_pad.isHidden())
            with self.assertRaisesRegex(ValueError, "active scene"):
                self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        finally:
            window.close()


@unittest.skipUnless(QT_AVAILABLE and FFMPEG_AVAILABLE, "Qt and FFmpeg required")
class PadStudioIntegrationTests(unittest.TestCase):
    setUpClass = classmethod(media_tests.StudioIntegrationTests.setUpClass.__func__)
    setUp = media_tests.StudioIntegrationTests.setUp
    tearDown = media_tests.StudioIntegrationTests.tearDown
    add_source = media_tests.StudioIntegrationTests.add_source
    wait_for = media_tests.StudioIntegrationTests.wait_for
    run_for = media_tests.StudioIntegrationTests.run_for

    def add_bank(self):
        path = self.directory / "long-sample.wav"
        write_wav(path, seconds=2)
        definition = source(path)
        definition.pop("id")
        definition["scene_id"] = self.scene_id
        second = self.directory / "second-sample.wav"
        write_wav(second, seconds=2, frequency=660)
        definition["settings"]["pads"]["2"]["path"] = str(second)
        identifier = self.store.save_source(definition)
        self.engine.set_sources(self.store.sources(self.scene_id)).result(timeout=5)
        return identifier

    def test_samples_reach_recording_radio_and_replay_with_live_gain_and_mute(self):
        for item in self.store.sources(self.scene_id):
            self.store.delete_source(item["id"])
        identifier = self.add_bank()
        bank = self.engine.decoders[identifier]
        self.engine.config["recording"].update(audio_only=True, audio_format="flac")
        self.engine.config["replay"]["audio_only"] = True
        self.engine.config["icecast"].update(host="example.invalid", password="private-test")
        radio = self.directory / "sample-radio.mp3"
        def local_builder(*args, **kwargs):
            command = build_output_command(*args, **kwargs)
            if args[0] == "icecast":
                command[-1] = str(radio)
            return command
        with patch("ubuncast.media.output.build_output_command", side_effect=local_builder):
            for key in ("record", "icecast", "replay"):
                self.engine.start_output(key)
        self.wait_for(lambda: all(output.state == "active" for output in self.engine.outputs.values()))
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: self.engine.master_levels["peak"] > -20)
        self.run_for(.15)
        self.controller.perform("source.gain", {"id": identifier, "value": -18})
        self.wait_for(lambda: -40 < self.engine.master_levels["peak"] < -30)
        self.controller.perform("source.mute", {"id": identifier, "value": True})
        self.wait_for(lambda: self.engine.master_levels["peak"] <= -89)
        self.run_for(.15)
        self.controller.perform("source.mute", {"id": identifier, "value": False})
        self.controller.perform("source.gain", {"id": identifier, "value": 0})
        self.controller.perform("sample.trigger", {"id": identifier, "number": 2})
        self.wait_for(lambda: self.engine.master_levels["peak"] > -14)
        # Both voices can overlap, but all outputs share the one bank / mixer.
        self.assertIs(self.engine.decoders[identifier], bank)
        self.run_for(.4)
        self.controller.perform("sample.stop_all", {"id": identifier})
        self.wait_for(lambda: self.engine.master_levels["peak"] <= -89)
        self.run_for(1.4)
        self.wait_for(lambda: self.engine.replay.status()["segments"] > 0)
        self.engine.save_replay()
        for key in ("record", "icecast", "replay"):
            self.engine.stop_output(key)
        self.wait_for(lambda: not self.engine.finalizing and not self.engine.exporting)
        paths = [self.engine.outputs["record"].destination, radio, next((self.directory / "recordings").glob("Replay-*.mka"))]
        for path in paths:
            result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ar", "48000", "-ac", "1", "-f", "f32le", "pipe:1"], capture_output=True, timeout=10, check=True)
            samples = np.frombuffer(result.stdout, dtype="<f4")
            self.assertGreater(float(np.max(np.abs(samples))), .1)
        self.assertIn({"metric": "sample_pad_trigger", "total": 2}, self.store.stats())

    def test_scene_change_and_removal_stop_playback_without_reopening_other_inputs(self):
        pid = self.engine.decoders[self.audio_id].process.pid
        identifier = self.add_bank()
        bank = self.engine.decoders[identifier]
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: bool(bank.voices))
        voice = bank.voices[1][1]
        self.store.delete_source(identifier)
        self.engine.set_sources(self.store.sources(self.scene_id)).result(timeout=5)
        self.assertFalse(bank.thread.is_alive())
        self.assertIsNotNone(voice.process.poll())
        self.assertEqual(self.engine.decoders[self.audio_id].process.pid, pid)
        identifier = self.add_bank()
        bank = self.engine.decoders[identifier]
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: bool(bank.voices))
        scene = self.store.add_scene("Intermission")
        self.controller.perform("scene.select", {"id": scene})
        self.wait_for(lambda: not bank.thread.is_alive())
        self.assertEqual(self.engine.sample_status(), {})
        self.controller.perform("scene.select", {"id": self.scene_id})
        self.wait_for(lambda: identifier in self.engine.decoders)
        self.assertIsNot(self.engine.decoders[identifier], bank)
        self.assertFalse(self.engine.decoders[identifier].voices)


if __name__ == "__main__":
    unittest.main()
