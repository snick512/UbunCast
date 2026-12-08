"""Repeating beds, preloaded boundaries, live loop toggles and native state."""

import copy
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from ubuncast.config import DEFAULTS, source_defaults, validate_source
from ubuncast.media.isolation import isolation_plan
from ubuncast.media.sample_pad import SamplePad
from tests import test_media as media_tests, test_desktop as desktop_tests, test_sample_pad as pad_tests, test_video_pad as video_tests

if media_tests.QT_AVAILABLE:
    from ubuncast.qt import Qt
    from ubuncast.ui.window import Window
    from ubuncast.ui.source_dialog import SourceDialog


@unittest.skipUnless(media_tests.FFMPEG_AVAILABLE, "FFmpeg required")
class LoopPlaybackTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.bank = None
        self.config = copy.deepcopy(DEFAULTS)
        self.config["video"].update(width=160, height=90, fps=10)

    def tearDown(self):
        if self.bank:
            self.bank.stop()
            self.assertFalse(self.bank.thread.is_alive())
            self.assertFalse(self.bank.next_voices)
        self.temporary.cleanup()

    def start(self, video=False):
        path = self.root / ("bed.mp4" if video else "bed.wav")
        if video:
            video_tests.make_video(path, seconds=.8)
        else:
            # 0.63 s is deliberately not a multiple of the 20 ms mixer block.
            pad_tests.write_wav(path, seconds=.63, frequency=1000)
        source = pad_tests.source(path)
        source["kind"] = "video_pad" if video else "sample_pad"
        source["settings"].update(width=160, height=90)
        source["settings"]["pads"]["1"]["loop"] = True
        self.bank = SamplePad(source, self.config, isolation_plan(source["settings"]["processing"])).start()

    def wait_for(self, predicate, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.bank.pull()
            if predicate():
                return
            time.sleep(.02)
        self.fail(str(self.bank.status()))

    def test_audio_bed_repeats_without_zero_blocks_and_turning_loop_off_finishes_current_pass(self):
        self.start()
        self.assertFalse(self.bank.voices, "Checking Loop must not autoplay an idle slot")
        self.bank.trigger(1)
        self.wait_for(lambda: bool(self.bank.voices) and bool(self.bank.next_voices) and self.bank.voices[1][1].primed)
        first = self.bank.voices[1][1]
        started = self.bank.status()[0]["started"]
        chunks, voices = [], {first.process.pid}
        for _ in range(100):
            chunks.append(self.bank.pull())
            voices.add(self.bank.voices[1][1].process.pid)
            self.assertLessEqual(len(self.bank.next_voices), 1)
            time.sleep(.02)
        rms = np.sqrt(np.mean(np.concatenate(chunks).reshape(-1, 960, 2) ** 2, axis=(1, 2)))
        self.assertGreater(len(voices), 2)
        self.assertTrue(np.all(rms > .05), "A repeat boundary inserted silence")
        self.assertEqual(self.bank.status()[0]["started"], started, "Repeats must not steal automatic metadata focus")
        self.bank.set_loop(1, False)
        current = self.bank.voices[1][1]
        self.assertIs(self.bank.voices[1][1], current)
        self.wait_for(lambda: self.bank.status()[0]["state"] == "ready")
        self.assertFalse(self.bank.status()[0]["loop"])
        self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)
        self.assertIsNotNone(first.process.poll())

    def test_pause_seek_stop_and_live_loop_enable_preserve_controls_and_cleanup(self):
        self.start()
        self.bank.set_loop(1, False)
        self.bank.trigger(1)
        self.wait_for(lambda: bool(self.bank.voices))
        current = self.bank.voices[1][1]
        self.bank.set_loop(1, True)
        self.assertIs(self.bank.voices[1][1], current)
        self.bank.trigger(1)
        self.wait_for(lambda: bool(self.bank.next_voices))
        position = self.bank.status()[0]["position"]
        for _ in range(12):
            self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)
            time.sleep(.02)
        self.assertEqual(self.bank.status()[0]["position"], position)
        self.bank.seek(1, .3)
        self.wait_for(lambda: 1 in self.bank.voices and self.bank.voices[1][1].position == .3)
        self.assertEqual(self.bank.status()[0]["state"], "paused")
        self.bank.trigger(1)
        self.wait_for(lambda: self.bank.status()[0]["position"] > .4)
        self.bank.seek(1, self.bank.status()[0]["duration"])
        self.wait_for(lambda: not self.bank.voices and not self.bank.next_voices)
        self.assertEqual(self.bank.status()[0]["state"], "ready")
        self.assertTrue(self.bank.status()[0]["loop"])
        self.bank.trigger(1)
        self.wait_for(lambda: bool(self.bank.voices))
        self.bank.stop_all()
        self.wait_for(lambda: not self.bank.voices and not self.bank.next_voices)
        self.assertEqual(self.bank.status()[0]["position"], 0)

    def test_video_repeats_picture_and_soundtrack_then_stop_clears_layer(self):
        self.start(video=True)
        self.bank.trigger(1)
        self.wait_for(lambda: self.bank.video_frame() is not None and bool(self.bank.next_voices))
        voices, audible = set(), []
        for _ in range(100):
            audible.append(float(np.sqrt(np.mean(self.bank.pull() ** 2))))
            picture = self.bank.video_frame()
            self.assertIsNotNone(picture)
            voices.add(self.bank.voices[1][1].process.pid)
            time.sleep(.02)
        self.assertGreater(len(voices), 2)
        self.assertGreater(np.count_nonzero(np.array(audible) > .03), 90)
        self.bank.stop_pad(1)
        self.assertIsNone(self.bank.video_frame())
        self.wait_for(lambda: not self.bank.voices and not self.bank.next_voices)


@unittest.skipUnless(media_tests.QT_AVAILABLE, "Qt required")
class LoopDesktopTests(unittest.TestCase):
    setUpClass = classmethod(desktop_tests.DesktopTests.setUpClass.__func__)
    setUp = desktop_tests.DesktopTests.setUp
    tearDown = desktop_tests.DesktopTests.tearDown

    def test_loop_buttons_transport_and_source_settings_save_live_without_reopening_bank(self):
        settings = source_defaults("sample_pad")
        settings["pads"]["1"].update(path="builtin:neon-boot.flac", label="Bed")
        identifier = self.store.save_source({"scene_id": self.controller.scene_id, "name": "Bed bank", "kind": "sample_pad", "settings": settings})
        self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
        bank = self.engine.decoders[identifier]
        window = Window(self.controller)
        try:
            loop = window.sample_pad.loop_buttons[0]
            self.assertIn("Loop Audio Pad 1", loop.accessibleName())
            self.assertTrue(loop.accessibleDescription())
            loop.click()
            window.tick()
            self.assertTrue(loop.isChecked())
            self.assertTrue(window.pad_transport.loop.isChecked())
            self.assertTrue(self.store.source(identifier)["settings"]["pads"]["1"]["loop"])
            self.assertTrue(bank.status()[0]["loop"])
            self.assertFalse(bank.voices)
            self.assertIs(self.engine.decoders[identifier], bank)
            window.pad_transport.loop.click()
            window.tick()
            self.assertFalse(loop.isChecked())
            self.assertFalse(bank.status()[0]["loop"])
            dialog = SourceDialog(self.controller.scene_id, self.config.values["video"], self.store.source(identifier))
            dialog.form.fields["settings.pads.1.loop"][0].setChecked(True)
            dialog.save()
            self.assertEqual(dialog.result_source["settings"]["processing"], self.store.source(identifier)["settings"]["processing"])
            self.store.save_source(dialog.result_source)
            self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
            self.assertIs(self.engine.decoders[identifier], bank)
            self.assertTrue(bank.status()[0]["loop"])
            dialog.close()
            for value in (1, "yes", None):
                with self.assertRaises(ValueError):
                    self.controller.perform("sample.loop", {"id": identifier, "number": 1, "value": value})
                with self.assertRaises(ValueError):
                    validate_source("sample_pad", {"pads": {"1": {"loop": value}}})
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
