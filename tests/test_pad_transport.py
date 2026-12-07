"""Real accurate seeks, paused cueing, synchronized video/audio and native controls."""

import copy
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

from ubuncast.config import DEFAULTS, source_defaults
from ubuncast.media.isolation import isolation_plan
from ubuncast.media.sample_pad import SamplePad
from tests import test_media as media_tests, test_desktop as desktop_tests

if media_tests.QT_AVAILABLE:
    from ubuncast.qt import Qt, QtCore, BINDING
    if BINDING == "PySide6":
        from PySide6.QtTest import QTest
    else:
        from PyQt6.QtTest import QTest
    from ubuncast.ui.pad_transport import PadTransport, clock
    from ubuncast.ui.window import Window


def chapter_audio(path):
    t = np.arange(48000) / 48000
    audio = np.concatenate([np.sin(t * frequency * 2 * np.pi) * .15 for frequency in (440, 880, 1320)])
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        output.writeframes((audio * 32767).astype("<i2").tobytes())


def chapter_video(path):
    command = ["ffmpeg", "-v", "error"]
    for color in ("red", "yellow", "lime"):
        command += ["-f", "lavfi", "-i", f"color=c={color}:s=160x90:r=10:d=1"]
    command += ["-f", "lavfi", "-i", r"aevalsrc=0.15*sin(2*PI*if(lt(t\,1)\,440\,if(lt(t\,2)\,880\,1320))*t):s=48000:d=3",
                "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]", "-map", "3:a",
                "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-g", "30", "-sc_threshold", "0",
                "-c:a", "aac", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(command, capture_output=True, check=True, timeout=15)


def definition(path, kind="sample_pad", identifier="pad"):
    settings = source_defaults(kind)
    settings.update(width=160, height=90)
    settings["pads"]["1"].update(path=str(path), label="Chaptered clip")
    return {"id": identifier, "scene_id": "scene", "kind": kind, "name": kind, "settings": settings,
            "gain_db": 0, "muted": False, "visible": True}


def frequency(blocks):
    audio = np.concatenate(blocks)[:, 0]
    return np.fft.rfftfreq(len(audio), 1 / 48000)[np.argmax(np.abs(np.fft.rfft(audio)))]


@unittest.skipUnless(media_tests.FFMPEG_AVAILABLE, "FFmpeg / ffprobe required")
class PadSeekTests(unittest.TestCase):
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
        self.temporary.cleanup()

    def start(self, source):
        if self.bank:
            self.bank.stop()
        self.bank = SamplePad(source, self.config, isolation_plan(source["settings"]["processing"])).start()
        self.wait_for(lambda: self.bank.status()[0]["duration"] is not None)

    def wait_for(self, predicate, *, pulling=True, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if pulling:
                self.bank.pull()
            if predicate():
                return
            time.sleep(.02)
        self.fail(str(self.bank.status()))

    def audio(self, count=8):
        blocks = []
        deadline = time.monotonic() + 5
        while len(blocks) < count and time.monotonic() < deadline:
            block = self.bank.pull()
            if np.max(np.abs(block)) > .005:
                blocks.append(block)
            time.sleep(.02)
        self.assertEqual(len(blocks), count, str(self.bank.status()))
        return blocks

    def test_wav_flac_mp3_seek_forward_backward_paused_and_to_end(self):
        wav = self.root / "chapters.wav"
        chapter_audio(wav)
        for suffix in ("wav", "flac", "mp3"):
            with self.subTest(format=suffix):
                path = self.root / ("chapters." + suffix)
                if suffix != "wav":
                    subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), str(path)], capture_output=True, check=True, timeout=10)
                self.start(definition(path))
                self.assertFalse(self.bank.voices)
                self.assertEqual(self.bank.status()[0]["position"], 0)
                self.bank.trigger(1)
                self.assertAlmostEqual(frequency(self.audio()), 440, delta=7)
                old = self.bank.voices[1][1]
                self.bank.seek(1, 1.25)
                self.assertAlmostEqual(frequency(self.audio()), 880, delta=7)
                self.assertIsNot(self.bank.voices[1][1], old)
                self.assertIsNotNone(old.process.poll())
                self.bank.trigger(1)
                self.bank.seek(1, 2.15)
                self.wait_for(lambda: 1 in self.bank.voices and self.bank.voices[1][1].position == 2.15)
                for _ in range(5):
                    self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)
                    time.sleep(.02)
                self.assertEqual(self.bank.status()[0]["state"], "paused")
                self.assertEqual(self.bank.status()[0]["position"], 2.15)
                self.bank.trigger(1)
                self.assertAlmostEqual(frequency(self.audio()), 1320, delta=7)
                self.bank.seek(1, .2)
                self.assertAlmostEqual(frequency(self.audio()), 440, delta=7)
                duration = self.bank.status()[0]["duration"]
                self.bank.seek(1, duration + 99)
                self.wait_for(lambda: not self.bank.voices)
                status = self.bank.status()[0]
                self.assertEqual((status["state"], status["position"], status["remaining"]), ("ready", duration, 0))
                self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)
                self.bank.trigger(1)
                self.assertAlmostEqual(frequency(self.audio(4)), 440, delta=13)
                self.assertLess(self.bank.status()[0]["position"], .5)
                self.bank.stop_pad(1)
                self.assertEqual(self.bank.status()[0]["position"], 0)

    def test_seeking_one_overlapping_sound_keeps_the_other_voice_and_bounded_commands(self):
        path = self.root / "chapters.wav"
        chapter_audio(path)
        source = definition(path)
        source["settings"]["pads"]["2"]["path"] = str(path)
        self.start(source)
        self.bank.trigger(1)
        self.bank.trigger(2)
        self.wait_for(lambda: len(self.bank.voices) == 2)
        other = self.bank.voices[2][1]
        position = other.position
        self.bank.seek(1, 1.25)
        self.wait_for(lambda: self.bank.status()[0]["position"] > 1.3)
        self.assertIs(self.bank.voices[2][1], other)
        self.assertGreater(other.position, position)
        self.assertLessEqual(len(other.frames), 8)
        entered, release = threading.Event(), threading.Event()
        def hold(*_):
            entered.set()
            release.wait(2)
        with patch.object(self.bank, "_switch", side_effect=hold):
            self.bank.seek(1, .1)
            self.assertTrue(entered.wait(1))
            for step in range(200):
                self.bank.seek(1, step / 100)
            with self.bank.lock:
                self.assertLessEqual(len(self.bank.pending), 1)
                self.assertEqual(self.bank.pending[1][2], 1.99)
            self.bank.stop_pad(1)
            self.assertEqual(self.bank.status()[0]["position"], 0)
            release.set()

    def test_builtin_cue_and_invalid_or_unavailable_positions(self):
        self.start(definition("builtin:neon-boot.flac"))
        self.assertEqual(self.bank.status()[0]["duration"], 60)
        self.bank.seek(1, 30)
        self.wait_for(lambda: bool(self.bank.voices))
        self.assertEqual(self.bank.status()[0]["state"], "paused")
        self.assertEqual(self.bank.status()[0]["remaining"], 30)
        for value in (-1, float("nan"), float("inf"), 10 ** 400, None, True, "2"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.bank.seek(1, value)
        with self.assertRaisesRegex(ValueError, "duration"):
            self.bank.seek(2, 1)
        for number in (0, 11, True, "1"):
            with self.assertRaises(ValueError):
                self.bank.seek(number, 1)

    def test_audio_can_still_play_when_duration_inspection_is_unavailable(self):
        path = self.root / "chapters.wav"
        chapter_audio(path)
        source = definition(path)
        with patch("ubuncast.media.sample_pad.probe_pad_media", side_effect=OSError("Cannot run ffprobe")):
            self.bank = SamplePad(source, self.config, isolation_plan(source["settings"]["processing"])).start()
            self.bank.trigger(1)
            self.assertAlmostEqual(frequency(self.audio()), 440, delta=7)
            self.assertIsNone(self.bank.status()[0]["duration"])
            self.assertFalse(self.bank.status()[0]["seekable"])
            with self.assertRaisesRegex(ValueError, "duration"):
                self.bank.seek(1, 1)

    def test_video_seek_paused_preview_and_soundtrack_stay_at_the_same_chapter(self):
        path = self.root / "chapters.mp4"
        chapter_video(path)
        self.start(definition(path, "video_pad"))
        self.bank.seek(1, 1.25)
        self.wait_for(lambda: self.bank.video_frame() is not None)
        picture, width, height = self.bank.video_frame()
        rgb = np.frombuffer(picture, dtype=np.uint8).reshape(height, width, 3).mean(axis=(0, 1))
        self.assertGreater(rgb[0], 200)
        self.assertGreater(rgb[1], 200)
        self.assertLess(rgb[2], 50)
        self.assertEqual(self.bank.status()[0]["position"], 1.25)
        self.assertEqual(float(np.max(np.abs(self.bank.pull()))), 0)
        self.bank.trigger(1)
        self.assertAlmostEqual(frequency(self.audio()), 880, delta=7)
        self.bank.seek(1, 2.15)
        self.assertAlmostEqual(frequency(self.audio()), 1320, delta=7)
        picture, width, height = self.bank.video_frame()
        rgb = np.frombuffer(picture, dtype=np.uint8).reshape(height, width, 3).mean(axis=(0, 1))
        self.assertGreater(rgb[1], 200)
        self.assertLess(rgb[0], 50)
        self.bank.seek(1, .15)
        self.assertAlmostEqual(frequency(self.audio()), 440, delta=7)
        self.assertEqual(self.bank.voices[1][1].video.overruns, 0)
        self.bank.trigger(1)
        self.bank.seek(1, 2.999)
        self.wait_for(lambda: self.bank.status()[0]["state"] == "ready")
        self.assertIsNone(self.bank.video_frame())


@unittest.skipUnless(media_tests.QT_AVAILABLE, "Qt 6 required")
class TransportDesktopTests(unittest.TestCase):
    setUpClass = classmethod(desktop_tests.DesktopTests.setUpClass.__func__)
    setUp = desktop_tests.DesktopTests.setUp
    tearDown = desktop_tests.DesktopTests.tearDown

    def sources(self):
        audio = definition("builtin:neon-boot.flac", identifier="audio")
        audio["settings"]["pads"]["2"].update(path="builtin:packet-shift.flac", label="Segue")
        return [audio, definition("clip.mp4", "video_pad", "video")]

    def runtime(self, position=3, touched=0):
        return {"audio": [{"number": 1, "state": "playing", "position": position, "duration": 60, "seekable": True, "touched": touched},
                          {"number": 2, "state": "ready", "position": 0, "duration": 8, "seekable": True, "touched": 0}],
                "video": [{"number": 1, "state": "paused", "position": 2, "duration": 30, "seekable": True, "touched": 0}]}

    def test_controls_seek_only_on_release_keep_drag_position_and_have_native_keyboard_labels(self):
        commands = []
        transport = PadTransport(lambda action, args: commands.append((action, args)))
        transport.update_sources(self.sources())
        transport.update_runtime(self.runtime())
        transport.resize(650, 150)
        transport.show()
        self.app.processEvents()
        try:
            self.assertEqual(transport.play_pause.text(), "Pause")
            self.assertIn("1:00", transport.readout.text())
            self.assertIn("0:57", transport.readout.text())
            self.assertIn("Seek Audio", transport.slider.accessibleName())
            self.assertIn("milliseconds", transport.slider.accessibleDescription())
            self.assertIn("duration", transport.readout.accessibleName())
            transport.play_pause.click()
            self.assertEqual(commands.pop(), ("sample.trigger", {"id": "audio", "number": 1}))
            slider = transport.slider
            QTest.mousePress(slider, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(slider.width() // 2, slider.height() // 2))
            dragging = slider.sliderPosition()
            transport.update_runtime(self.runtime(position=4))
            self.assertEqual(slider.sliderPosition(), dragging)
            self.assertFalse(commands)
            QTest.mouseRelease(slider, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(slider.width() // 2, slider.height() // 2))
            self.assertEqual(len(commands), 1)
            self.assertEqual(commands[-1][0], "sample.seek")
            self.assertAlmostEqual(commands[-1][1]["seconds"], 30, delta=1)
            self.app.processEvents()
            self.assertEqual(len(commands), 1, "Mouse release must not also enqueue a keyboard seek")
            commands.clear()
            transport.update_runtime(self.runtime(position=10, touched=1))
            slider.setFocus()
            QTest.keyClick(slider, Qt.Key.Key_Right)
            self.app.processEvents()
            self.assertEqual(commands[-1], ("sample.seek", {"id": "audio", "number": 1, "seconds": 11}))
            QTest.keyClick(slider, Qt.Key.Key_End)
            self.app.processEvents()
            self.assertEqual(commands[-1][1]["seconds"], 60)
        finally:
            transport.close()

    def test_target_tracks_triggered_slots_preserves_manual_selection_and_cancels_stale_drag(self):
        commands = []
        transport = PadTransport(lambda *args: commands.append(args))
        transport.update_sources(self.sources())
        runtime = self.runtime(touched=1)
        transport.update_runtime(runtime)
        transport.selector.setCurrentIndex(transport.selector.findData("video/1"))
        transport.update_runtime(runtime)
        self.assertEqual(transport.selector.currentData(), "video/1")
        self.assertEqual(transport.play_pause.text(), "Resume")
        runtime["audio"][1]["touched"] = 2
        transport.update_runtime(runtime)
        self.assertEqual(transport.selector.currentData(), "audio/2")
        transport.slider.setSliderDown(True)
        transport.slider.setSliderPosition(4000)
        transport.update_sources([])
        transport.slider.setSliderDown(False)
        self.assertFalse(commands)
        self.assertTrue(transport.isHidden())
        self.assertFalse(transport.play_pause.isEnabled())
        transport.close()

    def test_transport_is_below_preview_and_available_with_audio_only_or_preview_hidden(self):
        source = definition("builtin:neon-boot.flac")
        source["scene_id"] = self.controller.scene_id
        self.store.save_source(source)
        self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
        window = Window(self.controller)
        window.resize(900, 600)
        window.show()
        self.app.processEvents()
        try:
            self.assertIs(window.pad_transport.parentWidget(), window.preview.parentWidget())
            self.assertGreaterEqual(window.pad_transport.y(), window.preview.y() + window.preview.height())
            self.assertFalse(window.pad_transport.isHidden())
            for mode in ("light", "dark"):
                values = self.config.snapshot()
                values["appearance"].update(mode=mode, font_size=13.5)
                self.controller.apply_settings(values)
                window.apply_appearance()
                for _ in range(4):
                    self.app.processEvents()
                self.assertGreaterEqual(window.pad_transport.y(), window.preview.y() + window.preview.height())
                lower = window.center_splitter.widget(1)
                self.assertGreaterEqual(lower.y(), window.preview_panel.y() + window.preview_panel.height())
                for control in (window.pad_transport.selector, window.pad_transport.play_pause):
                    self.assertGreaterEqual(control.height(), control.minimumSizeHint().height())
            values = self.config.snapshot()
            values["appearance"]["show_preview"] = False
            self.controller.apply_settings(values)
            window.apply_appearance()
            self.assertTrue(window.preview.isHidden())
            self.assertFalse(window.pad_transport.isHidden())
        finally:
            window.close()

    @unittest.skipUnless(media_tests.FFMPEG_AVAILABLE, "FFmpeg required")
    def test_controller_seek_validates_scene_types_and_status_exposes_timing_without_file_paths(self):
        source = definition("builtin:neon-boot.flac")
        source["scene_id"] = self.controller.scene_id
        identifier = self.store.save_source(source)
        self.engine.set_sources(self.store.sources(self.controller.scene_id)).result(timeout=5)
        bank = self.engine.decoders[identifier]
        deadline = time.monotonic() + 5
        while bank.status()[0]["duration"] is None and time.monotonic() < deadline:
            time.sleep(.02)
        self.controller.perform("sample.seek", {"id": identifier, "number": 1, "seconds": 30})
        self.assertEqual(bank.status()[0]["state"], "paused")
        self.assertEqual(bank.status()[0]["position"], 30)
        status = self.controller.status()["sample_pads"][identifier][0]
        self.assertEqual(status["remaining"], 30)
        self.assertNotIn("path", status)
        for value in (True, None, "2", -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                self.controller.perform("sample.seek", {"id": identifier, "number": 1, "seconds": value})
        scene = self.store.add_scene("Other")
        self.controller.perform("scene.select", {"id": scene})
        with self.assertRaisesRegex(ValueError, "active scene"):
            self.controller.perform("sample.seek", {"id": identifier, "number": 1, "seconds": 1})


@unittest.skipUnless(media_tests.QT_AVAILABLE and media_tests.FFMPEG_AVAILABLE, "Qt and FFmpeg required")
class SeekRecordingTests(unittest.TestCase):
    setUpClass = classmethod(media_tests.StudioIntegrationTests.setUpClass.__func__)
    setUp = media_tests.StudioIntegrationTests.setUp
    tearDown = media_tests.StudioIntegrationTests.tearDown
    add_source = media_tests.StudioIntegrationTests.add_source
    wait_for = media_tests.StudioIntegrationTests.wait_for
    run_for = media_tests.StudioIntegrationTests.run_for

    def test_seeks_reach_recording_in_order_with_pause_silence_and_an_unbroken_output_clock(self):
        path = self.directory / "chapters.mp4"
        chapter_video(path)
        for source in self.store.sources(self.scene_id):
            self.store.delete_source(source["id"])
        source = definition(path, "video_pad")
        source.update(scene_id=self.scene_id, sort_order=0)
        source["settings"].update(width=320, height=180)
        identifier = self.store.save_source(source)
        background = source_defaults("color")
        background.update(color="#0000ff", width=320, height=180)
        self.store.save_source({"scene_id": self.scene_id, "kind": "color", "name": "Background", "settings": background, "sort_order": 1})
        self.engine.set_sources(self.store.sources(self.scene_id)).result(timeout=5)
        bank = self.engine.decoders[identifier]
        self.wait_for(lambda: bank.status()[0]["duration"] is not None)
        self.controller.perform("record.start")
        self.wait_for(lambda: self.engine.outputs["record"].state == "active")
        self.controller.perform("sample.seek", {"id": identifier, "number": 1, "seconds": 1.25})
        def color():
            with self.engine.lock:
                return self.engine.preview.pixelColor(160, 90)
        self.wait_for(lambda: color().red() > 200 and color().green() > 200)
        self.run_for(.25)
        self.assertLessEqual(self.engine.master_levels["peak"], -89)
        self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
        self.wait_for(lambda: bank.status()[0]["position"] > 1.55)
        self.controller.perform("sample.seek", {"id": identifier, "number": 1, "seconds": 2.15})
        self.wait_for(lambda: color().green() > 200 and color().red() < 50)
        self.wait_for(lambda: bank.status()[0]["position"] > 2.45)
        self.controller.perform("sample.seek", {"id": identifier, "number": 1, "seconds": .15})
        self.wait_for(lambda: color().red() > 200 and color().green() < 50)
        self.wait_for(lambda: bank.status()[0]["position"] > .45)
        self.controller.perform("sample.stop", {"id": identifier, "number": 1})
        self.wait_for(lambda: color().blue() > 200)
        self.run_for(.2)
        self.controller.perform("record.stop")
        self.wait_for(lambda: not self.engine.finalizing)
        recorded = self.engine.outputs["record"].destination
        result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(recorded), "-an", "-vf", "scale=16:16", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                                capture_output=True, check=True, timeout=10)
        frames = np.frombuffer(result.stdout, dtype=np.uint8).reshape(-1, 16, 16, 3).mean(axis=(1, 2))
        yellow = np.flatnonzero((frames[:, 0] > 180) & (frames[:, 1] > 180) & (frames[:, 2] < 80))
        green = np.flatnonzero((frames[:, 1] > 180) & (frames[:, 0] < 80))
        red = np.flatnonzero((frames[:, 0] > 180) & (frames[:, 1] < 80))
        self.assertTrue(len(yellow) and len(green) and len(red))
        self.assertLess(yellow[0], green[0])
        self.assertLess(green[0], red[0])
        decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(recorded), "-vn", "-ar", "48000", "-ac", "1", "-f", "f32le", "-"],
                                 capture_output=True, check=True, timeout=10)
        audio = np.frombuffer(decoded.stdout, dtype="<f4")
        blocks = audio[:len(audio) // 4800 * 4800].reshape(-1, 4800)
        rms = np.sqrt(np.mean(blocks ** 2, axis=1))
        peaks = np.fft.rfftfreq(4800, 1 / 48000)[np.argmax(np.abs(np.fft.rfft(blocks, axis=1)), axis=1)]
        for expected in (440, 880, 1320):
            self.assertTrue(np.any((np.abs(peaks - expected) < 20) & (rms > .03)))
        self.assertGreater(np.count_nonzero(rms < .001), 1)


if __name__ == "__main__":
    unittest.main()
