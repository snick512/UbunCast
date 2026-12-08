"""Bundled music, portable assignments and independent, non-duplicated local audio."""

import copy
from collections import deque
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from ubuncast.config import DEFAULTS, source_defaults, validate_source
from ubuncast.media.starter_sounds import add_starter_sounds, pad_media_path, sound_catalog
from tests import test_media as media_tests, test_desktop as desktop_tests

if media_tests.QT_AVAILABLE:
    from ubuncast.media.engine import Engine
    from ubuncast.qt import QtWidgets as W
    from ubuncast.ui.source_dialog import SourceDialog
    from ubuncast.ui.window import Window


def definition(kind="sample_pad", identifier="bank", **overrides):
    settings = source_defaults(kind)
    settings.update(overrides)
    return {"id": identifier, "scene_id": "scene", "kind": kind, "name": identifier,
            "settings": settings, "gain_db": 0, "muted": False, "visible": True}


class StarterSoundTests(unittest.TestCase):
    def test_add_only_to_empty_unlabelled_slots_and_keep_portable_references(self):
        pads = source_defaults("sample_pad")["pads"]
        pads["1"].update(path="/media/own.wav", label="My jingle")
        pads["2"]["label"] = "Reserved for my guest"
        self.assertEqual(add_starter_sounds(pads), 4)
        self.assertEqual(pads["1"], {"path": "/media/own.wav", "label": "My jingle", "loop": False})
        self.assertEqual(pads["2"], {"path": "", "label": "Reserved for my guest", "loop": False})
        self.assertEqual(pads["3"]["path"], "builtin:neon-boot.flac")
        before = copy.deepcopy(pads)
        self.assertEqual(add_starter_sounds(pads), 0)
        self.assertEqual(before, pads)
        saved = validate_source("sample_pad", {"pads": json.loads(json.dumps(pads))})
        self.assertEqual(saved["pads"], pads)
        for pad in list(pads.values())[2:6]:
            self.assertTrue(pad_media_path(pad["path"]).is_file())
        full = {str(i): {"path": f"custom{i}.wav", "label": ""} for i in range(1, 11)}
        self.assertEqual(add_starter_sounds(full), 0)

    def test_legacy_banks_stay_empty_and_local_output_is_validated(self):
        for kind in ("sample_pad", "video_pad"):
            with self.subTest(kind=kind):
                settings = validate_source(kind, {})
                self.assertFalse(settings["local_output"])
                self.assertTrue(all(not pad["path"] for pad in settings["pads"].values()))
                for value in (None, 1, "true", []):
                    with self.assertRaises(ValueError):
                        validate_source(kind, {"local_output": value})
        for reference in ("builtin:../neon-boot.flac", "builtin:/tmp/clip.flac", "builtin:missing.flac"):
            with self.subTest(reference=reference), self.assertRaisesRegex(ValueError, "built-in"):
                validate_source("sample_pad", {"pads": {"1": {"path": reference}}})

    @unittest.skipUnless(media_tests.FFMPEG_AVAILABLE, "FFmpeg / ffprobe required")
    def test_all_four_files_have_exact_duration_stereo_safe_levels_and_faded_edges(self):
        self.assertEqual([sound["seconds"] for sound in sound_catalog()], [60, 8, 16, 30])
        for sound in sound_catalog():
            with self.subTest(sound=sound["title"]):
                path = pad_media_path("builtin:" + sound["file"])
                info = media_tests.probe(path)
                stream = info["streams"][0]
                self.assertEqual((stream["codec_name"], stream["channels"], stream["sample_rate"]), ("flac", 2, "48000"))
                self.assertEqual(float(stream["duration"]), sound["seconds"])
                self.assertEqual(info["format"]["tags"]["license"], "MIT")
                result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-"], capture_output=True, check=True, timeout=10)
                audio = np.frombuffer(result.stdout, dtype="<f4").reshape(-1, 2)
                self.assertEqual(len(audio), sound["seconds"] * 48000)
                self.assertTrue(np.isfinite(audio).all())
                self.assertLessEqual(float(np.max(np.abs(audio))), 10 ** (-2.9 / 20))
                self.assertGreater(float(np.sqrt(np.mean(audio ** 2))), .025)
                self.assertGreater(float(np.mean(np.abs(audio[:, 0] - audio[:, 1]))), .002)
                self.assertLess(float(np.max(np.abs(audio[[0, -1]]))), .002)


@unittest.skipUnless(media_tests.QT_AVAILABLE, "Qt 6 required")
class LocalRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.engine = Engine(DEFAULTS, self.temporary.name)
        self.engine.config["audio"]["monitor_gain_db"] = -6

    def tearDown(self):
        self.engine.shutdown()
        self.temporary.cleanup()

    def tick(self):
        self.engine.stop_event.clear()
        while not self.engine.monitor_queue.empty():
            self.engine.monitor_queue.get_nowait()
        with patch.object(self.engine.stop_event, "wait", side_effect=lambda _: self.engine.stop_event.set()):
            self.engine._mix()
        try:
            return np.frombuffer(self.engine.monitor_queue.get_nowait(), dtype="<f4").reshape(-1, 2)
        except queue.Empty:
            return None

    def add(self, source, value):
        decoder = Mock(state="active", primed=True)
        decoder.pull.return_value = np.full((960, 2), value, dtype="<f4")
        self.engine.sources.append(source)
        self.engine.decoders[source["id"]] = decoder
        return decoder

    def test_both_pad_types_play_locally_with_monitor_off_without_changing_stream_routes(self):
        for kind in ("sample_pad", "video_pad"):
            with self.subTest(kind=kind):
                self.engine.sources.clear()
                self.engine.decoders.clear()
                source = definition(kind, local_output=True, monitor=False, program=False, radio=False)
                decoder = self.add(source, .1)
                encoded = Mock(kind="rtmp", multitrack=False)
                self.engine.outputs = {"rtmp": encoded}
                audio = self.tick()
                np.testing.assert_allclose(audio, .1)
                self.assertEqual(float(np.max(np.abs(np.frombuffer(encoded.offer_audio.call_args.args[0], dtype="<f4")))), 0)
                self.assertLessEqual(self.engine.master_levels["peak"], -89)
                decoder.pull.assert_called_once()
                source["muted"] = True
                np.testing.assert_array_equal(self.tick(), 0)
                source["muted"], source["gain_db"] = False, -6
                np.testing.assert_allclose(self.tick(), .1 * 10 ** (-6 / 20), rtol=1e-6)
                self.engine.outputs.clear()

    def test_monitor_and_direct_routes_share_one_copy_and_preserve_other_monitor_sources(self):
        pad = definition(local_output=True)
        decoder = self.add(pad, .1)
        microphone = definition("microphone", "mic")
        self.add(microphone, .05)
        np.testing.assert_allclose(self.tick(), .1)
        self.engine.config["audio"]["monitor"] = True
        np.testing.assert_allclose(self.tick(), .1 + .05 * 10 ** (-6 / 20), rtol=1e-6)
        self.assertEqual(decoder.pull.call_count, 2)
        pad["settings"]["local_output"] = False
        np.testing.assert_allclose(self.tick(), .15 * 10 ** (-6 / 20), rtol=1e-6)
        self.engine.config["audio"]["monitor"] = False
        self.assertIsNone(self.tick())

    def test_silent_video_and_disabled_other_banks_do_not_leak_into_local_output(self):
        self.add(definition(local_output=True), .1)
        self.add(definition("sample_pad", "other", local_output=False), .2)
        self.add(definition("video_pad", "silent", local_output=True, media_audio=False), .3)
        np.testing.assert_allclose(self.tick(), .1)
        self.engine.config["audio"]["master_gain_db"] = -6
        np.testing.assert_allclose(self.tick(), .1 * 10 ** (-6 / 20), rtol=1e-6)


@unittest.skipUnless(media_tests.QT_AVAILABLE, "Qt 6 required")
class StarterDesktopTests(unittest.TestCase):
    setUpClass = classmethod(desktop_tests.DesktopTests.setUpClass.__func__)
    setUp = desktop_tests.DesktopTests.setUp
    tearDown = desktop_tests.DesktopTests.tearDown

    def wait_for(self, predicate, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.processEvents()
            self.controller.tick()
            if predicate():
                return
            time.sleep(.02)
        self.fail(str(self.engine.sample_status()))

    def test_new_banks_load_originals_while_existing_banks_keep_assignments_and_switches(self):
        for kind in ("sample_pad", "video_pad"):
            dialog = SourceDialog(self.controller.scene_id, DEFAULTS["video"])
            try:
                dialog.kind.setCurrentIndex(dialog.kind.findData(kind))
                values = dialog.form.read()["settings"]
                self.assertTrue(values["local_output"])
                self.assertEqual(sum(bool(pad["path"]) for pad in values["pads"].values()), 4 if kind == "sample_pad" else 0)
                if kind == "sample_pad":
                    # Edits elsewhere in the form survive loading; repeated clicks are harmless.
                    dialog.form.fields["settings.radio"][0].setChecked(False)
                    dialog.load_starters.click()
                    self.assertFalse(dialog.form.read()["settings"]["radio"])
                dialog.save()
                self.assertIsNotNone(dialog.result_source, dialog.error.text())
            finally:
                dialog.close()
        settings = source_defaults("sample_pad")
        settings["pads"]["1"]["label"] = "Reserved slot"
        identifier = self.store.save_source({"kind": "sample_pad", "scene_id": self.controller.scene_id, "name": "Existing", "settings": settings})
        dialog = SourceDialog(self.controller.scene_id, DEFAULTS["video"], self.store.source(identifier))
        try:
            self.assertFalse(dialog.form.read()["settings"]["local_output"])
            self.assertFalse(any(pad["path"] for pad in dialog.form.read()["settings"]["pads"].values()))
            dialog.load_starters.click()
            dialog.save()
            self.store.save_source(dialog.result_source)
            saved = self.store.source(identifier)["settings"]
            self.assertEqual(saved["pads"]["1"]["label"], "Reserved slot")
            self.assertEqual(saved["pads"]["2"]["path"], "builtin:neon-boot.flac")
        finally:
            dialog.close()

    def test_dashboard_switches_are_independent_persisted_accessible_and_do_not_reopen_banks(self):
        identifiers = []
        for kind in ("sample_pad", "video_pad"):
            identifiers.append(self.store.save_source({"kind": kind, "scene_id": self.controller.scene_id, "name": kind, "settings": source_defaults(kind)}))
        self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
        decoders = dict(self.engine.decoders)
        window = Window(self.controller)
        try:
            with patch.object(self.engine, "_set_playback"):
                for panel, identifier in zip((window.sample_pad, window.video_pad), identifiers):
                    self.assertIn("system output", panel.local_output.accessibleName())
                    self.assertTrue(panel.local_output.accessibleDescription())
                    panel.local_output.click()
                    window.tick()
                    self.assertTrue(panel.local_output.isChecked())
                    self.assertTrue(self.store.source(identifier)["settings"]["local_output"])
                self.assertFalse(self.config.values["audio"]["monitor"])
                window.sample_pad.local_output.click()
                window.tick()
                self.assertFalse(window.sample_pad.local_output.isChecked())
                self.assertTrue(window.video_pad.local_output.isChecked())
                self.assertEqual(self.engine.decoders, decoders)
                with self.assertRaises(ValueError):
                    self.controller.perform("source.local_output", {"id": identifiers[0], "value": "true"})
                other = self.store.add_scene("Other scene")
                self.controller.perform("scene.select", {"id": other})
                with self.assertRaisesRegex(ValueError, "scene"):
                    self.controller.perform("source.local_output", {"id": identifiers[0], "value": True})
                self.engine.source_pool.submit(lambda: None).result(timeout=5)
        finally:
            window.close()

    @unittest.skipUnless(media_tests.FFMPEG_AVAILABLE and shutil.which("ffplay"), "FFmpeg and ffplay required")
    def test_bundled_clip_plays_pauses_resumes_and_stops_on_regular_output(self):
        source = definition(local_output=True, monitor=False, program=False, radio=False)
        source.update(scene_id=self.controller.scene_id)
        add_starter_sounds(source["settings"]["pads"])
        identifier = self.store.save_source(source)
        recent = deque(maxlen=5)
        offer = self.engine.monitor_queue.put_nowait
        def capture(data):
            recent.append(float(np.max(np.abs(np.frombuffer(data, dtype="<f4")))))
            offer(data)
        with patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy", "SDL_VIDEODRIVER": "dummy"}), patch.object(self.engine.monitor_queue, "put_nowait", side_effect=capture):
            self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
            self.engine.start()
            bank = self.engine.decoders[identifier]
            self.assertFalse(bank.voices)
            self.controller.perform("sample.trigger", {"id": identifier, "number": 2})
            self.wait_for(lambda: recent and max(recent) > .01)
            voice = bank.voices[2][1]
            self.assertLessEqual(self.engine.master_levels["peak"], -89)
            self.assertFalse(self.engine.config["audio"]["monitor"])
            self.controller.perform("sample.trigger", {"id": identifier, "number": 2})
            recent.clear()
            self.wait_for(lambda: len(recent) == 5 and max(recent) == 0)
            self.assertEqual(bank.status()[1]["state"], "paused")
            self.controller.perform("sample.trigger", {"id": identifier, "number": 2})
            self.wait_for(lambda: max(recent) > .01)
            self.assertIs(bank.voices[2][1], voice)
            self.controller.perform("sample.stop", {"id": identifier, "number": 2})
            recent.clear()
            self.wait_for(lambda: len(recent) == 5 and max(recent) == 0 and not bank.voices)
            self.assertEqual(bank.status()[1]["state"], "ready")
            self.assertIsNone(self.engine.monitor.poll(), self.engine.monitor_error)

    @unittest.skipUnless(media_tests.FFMPEG_AVAILABLE and shutil.which("ffplay"), "FFmpeg and ffplay required")
    def test_real_system_output_is_shared_with_monitor_and_closed_when_last_route_leaves(self):
        source = definition(local_output=True)
        source.update(scene_id=self.controller.scene_id)
        identifier = self.store.save_source(source)
        with patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy", "SDL_VIDEODRIVER": "dummy"}):
            self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
            self.engine.start()
            process = self.engine.monitor
            self.assertIsNotNone(process)
            self.assertFalse(self.config.values["audio"]["monitor"])
            self.engine.set_monitor(True)
            self.assertIs(self.engine.monitor, process)
            self.controller.perform("source.local_output", {"id": identifier, "value": False})
            self.engine.source_pool.submit(lambda: None).result(timeout=5)
            self.assertIs(self.engine.monitor, process)
            time.sleep(.15)
            self.assertIsNone(process.poll(), self.engine.monitor_error)
            self.engine.set_monitor(False)
            self.assertIsNotNone(process.poll())
            self.assertIsNone(self.engine.monitor)
            self.controller.perform("source.local_output", {"id": identifier, "value": True})
            self.engine.source_pool.submit(lambda: None).result(timeout=5)
            second = self.engine.monitor
            self.assertIsNotNone(second)
            self.engine.set_sources([]).result(timeout=5)
            self.assertIsNotNone(second.poll())
            self.assertIsNone(self.engine.monitor)


if __name__ == "__main__":
    unittest.main()
