"""Caption routing, process isolation, subtitle timing and real Qt / FFmpeg output.

The subprocess fixture emits known text from received PCM. It verifies the live
pipeline without downloading weights; recognition accuracy needs a real model.
"""

import importlib.util
import os
from pathlib import Path
import queue
import shutil
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ubuncast.config import Config, DEFAULTS, source_defaults, validate_source, validate_local_caption
from ubuncast.captions import CaptionHistory, subtitle_time
from ubuncast.media.captions import CaptionSource, SpeechChunks, word_cues
from ubuncast.media.caption_worker import recognize
from ubuncast.storage import Store

QT_AVAILABLE = bool(importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"))
if QT_AVAILABLE:
    from ubuncast.qt import Qt, QtCore, QtGui, QtWidgets as W
    from ubuncast.controller import Controller
    from ubuncast.media.engine import Engine
    from ubuncast.media.caption_render import caption_layout, draw_caption
    from ubuncast.ui.source_dialog import SourceDialog


FAKE_BACKEND = '''
import time
from pathlib import Path
from types import SimpleNamespace as S
class WhisperModel:
    def __init__(self, name, **options):
        if Path(name).name == "slow-loading": time.sleep(30)
        if Path(name).name == "failed-model": raise RuntimeError("Test model load failed")
        self.name = name
    def transcribe(self, audio, **options):
        assert audio.ndim == 1 and str(audio.dtype) == "float32"
        assert options["vad_filter"] and options["word_timestamps"]
        if Path(self.name).name == "slow-inference": time.sleep(.4)
        duration = len(audio) / 16000
        words = [S(start=.05, end=min(.35, duration), word="Live"),
                 S(start=min(.36, duration / 2), end=min(.7, duration), word="captions work.")]
        return iter([S(no_speech_prob=.01, avg_logprob=-.1, words=words)]), S(language="en")
'''


def caption_source(identifier="captions", **changes):
    settings = source_defaults("captions")
    settings["caption"].update(changes)
    return {"id": identifier, "name": "Live subtitles", "kind": "captions", "settings": settings,
            "visible": True, "muted": False, "gain_db": 0, "sort_order": -1}


class CaptionLogicTests(unittest.TestCase):
    def test_reject_invalid_recognition_and_appearance_settings(self):
        for key, value in (("position", "middle"), ("alignment", "justify"), ("device", []),
                           ("model", "untrusted/repository"), ("chunk_seconds", float("nan")),
                           ("max_lines", True), ("background_opacity", 1.1),
                           ("input", "source:../file"), ("language", "not-a-language")):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_source("captions", caption_source(**{key: value})["settings"])
        self.assertEqual(validate_source("captions", {"caption": {"position": "top"}})["caption"]["alignment"], "center")
        with self.assertRaises(ValueError):
            validate_source("captions", {"caption": []})

    def test_local_model_language_rules_are_checked_only_for_local_recognition(self):
        for changes in ({"translate": True}, {"language": "fr"}, {"model": "turbo", "translate": True}):
            settings = validate_source("captions", caption_source(**changes)["settings"])
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_local_caption(settings["caption"])

    def test_silence_is_ignored_and_last_short_phrase_is_flushed(self):
        chunks = SpeechChunks(source_defaults("captions")["caption"])
        for i in range(40):
            self.assertIsNone(chunks.push(i * .02, np.zeros((960, 2), np.float32)))
        samples = np.full((960, 2), .1, np.float32)
        for i in range(40, 50):
            self.assertIsNone(chunks.push(i * .02, samples))
        start, audio = chunks.flush()
        self.assertAlmostEqual(start, .52)
        self.assertEqual(audio.dtype, np.float32)
        self.assertEqual(len(audio), 24 * 320)
        self.assertIsNone(chunks.flush())

    def test_decimation_rejects_out_of_band_audio_and_gaps_keep_timestamps(self):
        powers = []
        for frequency in (1000, 12000):
            chunks = SpeechChunks(source_defaults("captions")["caption"])
            samples = .2 * np.sin(2 * np.pi * frequency * np.arange(960) / 48000)
            for i in range(20):
                chunks.push(i * .02, np.column_stack((samples, samples)).astype(np.float32))
            # Use the FIR output directly; rejected frequencies may not open VAD.
            data = np.concatenate([block for _, block in chunks.preroll]) if not chunks.blocks else np.concatenate(chunks.blocks)
            powers.append(float(np.sqrt(np.mean(data[100:] ** 2))))
        self.assertLess(powers[1], powers[0] / 50)
        chunks = SpeechChunks(source_defaults("captions")["caption"])
        chunks.push(0, np.full((960, 2), .1, np.float32))
        chunks.push(5, np.full((960, 2), .1, np.float32))
        self.assertEqual(chunks.flush()[0], 5)

    def test_overlap_does_not_repeat_committed_words_and_invalid_times_are_ignored(self):
        words = [(0, .2, "old"), (.4, .8, "new"), (float("nan"), 1, "bad"), (1, 2, "\ntext\x00")]
        cues = word_cues(words, 10, 10.3, 1.5)
        self.assertEqual(cues[0]["text"], "new text")
        self.assertEqual(cues[0]["start"], 10.4)
        self.assertEqual(cues[0]["end"], 11.5)

    def test_whisper_lazy_generator_is_consumed_and_noise_is_rejected(self):
        seen = []
        class Model:
            def transcribe(self, audio, **options):
                seen.append(options)
                def segments():
                    yield SimpleNamespace(no_speech_prob=.99, avg_logprob=-.1, words=[SimpleNamespace(start=0, end=1, word="hallucination")])
                    yield SimpleNamespace(no_speech_prob=.1, avg_logprob=-.2, words=[SimpleNamespace(start=.2, end=.7, word="Hello")])
                return segments(), SimpleNamespace(language="fr")
        settings = {**source_defaults("captions")["caption"], "language": "auto", "translate": True}
        words, language = recognize(Model(), np.zeros(16000, np.float32), settings)
        self.assertEqual(words, [(.2, .7, "Hello")])
        self.assertEqual(language, "fr")
        self.assertIsNone(seen[0]["language"])
        self.assertEqual(seen[0]["task"], "translate")
        self.assertFalse(seen[0]["condition_on_previous_text"])

    def test_subtitle_rounding_carries_into_next_minute(self):
        self.assertEqual(subtitle_time(59.9999), "00:01:00,000")
        self.assertEqual(subtitle_time(3600.001, True), "01:00:00.001")


class CaptionHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.store = Store(self.directory, DEFAULTS["database"])
        self.history = CaptionHistory(self.store)
        self.events = queue.Queue()
        self.events.put(("start", "session", {"source_id": "caption", "source_name": "Interview",
                                               "model": "base.en", "language": "en", "origin": 100}))
        for i in range(1005):
            self.events.put(("cue", "session", {"sequence": i, "start": 100 + i, "end": 100 + i + .5,
                                                 "text": "<b>Ty & company</b> --> hello" if i == 2 else f"Word {i}"}))
        self.events.put(("end", "session", {"error": ""}))
        self.history.collect(self.events)

    def tearDown(self):
        self.store.close()
        self.temporary.cleanup()

    def test_search_persistence_and_paged_export_with_recording_offset(self):
        self.assertEqual(self.history.sessions("company")[0]["id"], "session")
        self.assertEqual(len(self.history.cues("session", "company")), 1)
        path = self.directory / "captions.vtt"
        count = self.history.export("session", path, offset=2.25)
        self.assertEqual(count, 1003)
        text = path.read_text()
        self.assertTrue(text.startswith("WEBVTT\n\n1\n00:00:00.000 --> 00:00:00.250"))
        self.assertIn("&lt;b&gt;Ty &amp; company&lt;/b&gt; --&gt; hello", text)
        self.assertIn("Word 1004", text)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.store.close()
        self.store = Store(self.directory, DEFAULTS["database"])
        self.assertEqual(CaptionHistory(self.store).cues("session")[-1]["text"], "Word 1004")

    def test_unknown_session_and_invalid_offsets_preserve_existing_file(self):
        path = self.directory / "existing.srt"
        path.write_text("keep")
        for identifier, offset in (("unknown", 0), ("session", -1), ("session", float("inf"))):
            with self.assertRaises(ValueError):
                self.history.export(identifier, path, offset=offset)
        self.assertEqual(path.read_text(), "keep")
        self.history.export("session", path)
        self.assertIn("00:00:00,000 --> 00:00:00,500", path.read_text())


class CaptionProcessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = tempfile.TemporaryDirectory()
        Path(cls.backend.name, "faster_whisper.py").write_text(FAKE_BACKEND)
        sys.path.insert(0, cls.backend.name)

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(cls.backend.name)
        cls.backend.cleanup()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.events = queue.Queue(maxsize=256)
        self.runtime = None

    def tearDown(self):
        if self.runtime:
            self.runtime.stop()
            self.runtime.thread.join(timeout=15)
            self.assertFalse(self.runtime.thread.is_alive())
        self.temporary.cleanup()

    def model_folder(self, name):
        path = Path(self.temporary.name, name)
        path.mkdir()
        for filename in ("config.json", "model.bin", "tokenizer.json"):
            (path / filename).write_text("fixture")
        return str(path)

    def wait_for(self, predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.02)
        self.fail("Timed out: " + str(self.runtime.status() if self.runtime else "no runtime"))

    def test_process_transcribes_pcm_and_stop_flushes_the_last_partial_window(self):
        self.runtime = CaptionSource(caption_source(), self.temporary.name, self.events, 5)
        self.wait_for(lambda: self.runtime.state == "active")
        for i in range(20):
            self.runtime.offer(np.full((960, 2), .1, np.float32), 5 + i * .02)
            time.sleep(.001)
        self.runtime.stop()
        self.wait_for(lambda: not self.runtime.thread.is_alive())
        self.assertEqual(self.runtime.state, "stopped", self.runtime.error)
        events = []
        while not self.events.empty():
            events.append(self.events.get_nowait())
        self.assertEqual(events[0][0], "start")
        self.assertEqual(events[-1][0], "end")
        cues = [payload for kind, _, payload in events if kind == "cue"]
        self.assertEqual(cues[0]["text"], "Live captions work.")
        self.assertGreaterEqual(cues[0]["start"], 5)
        self.assertEqual(self.runtime.display(6), "")
        self.assertFalse(self.runtime.process.is_alive())

    def test_model_failure_is_reported_and_the_worker_is_reaped(self):
        self.runtime = CaptionSource(caption_source(model_path=self.model_folder("failed-model")), self.temporary.name, self.events, 0)
        self.wait_for(lambda: not self.runtime.thread.is_alive())
        self.assertEqual(self.runtime.state, "failed")
        self.assertIn("Test model load failed", self.runtime.error)
        self.assertFalse(self.runtime.process.is_alive())

    def test_loading_is_cancellable_without_waiting_for_download_or_model_init(self):
        self.runtime = CaptionSource(caption_source(model_path=self.model_folder("slow-loading")), self.temporary.name, self.events, 0)
        self.wait_for(lambda: self.runtime.process is not None and self.runtime.process.pid is not None)
        start = time.monotonic()
        self.runtime.stop()
        self.wait_for(lambda: not self.runtime.thread.is_alive(), timeout=3)
        self.assertLess(time.monotonic() - start, 3)

    def test_overload_is_bounded_and_broadcast_feeding_does_not_wait(self):
        self.runtime = CaptionSource(caption_source(model_path=self.model_folder("slow-inference"), chunk_seconds=2.0), self.temporary.name, self.events, 0)
        self.wait_for(lambda: self.runtime.state == "active")
        before = time.monotonic()
        samples = np.full((960, 2), .1, np.float32)
        for i in range(3000):
            self.runtime.offer(samples, i * .02)
        self.assertLess(time.monotonic() - before, 1)
        self.assertLessEqual(self.runtime.frames.qsize(), 50)
        self.assertGreater(self.runtime.dropped, 0)


@unittest.skipUnless(QT_AVAILABLE, "Qt required")
class CaptionDesktopTests(CaptionProcessTests):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        super().setUp()
        self.config = Config(self.temporary.name)
        values = self.config.snapshot()
        values["video"].update(width=320, height=180, fps=10)
        values["recording"].update(directory=self.temporary.name, audio_only=False)
        self.config.save(values)
        self.store = Store(self.config.directory, values["database"])
        self.engine = Engine(values, self.config.directory)
        self.controller = Controller(self.config, self.store, self.engine)

    def tearDown(self):
        self.engine.shutdown()
        self.controller.collect_completions()
        self.controller.store.close()
        super().tearDown()

    def test_all_nine_positions_font_size_and_safe_bounds_render(self):
        settings = source_defaults("captions")
        for vertical in ("top", "center", "bottom"):
            for horizontal in ("left", "center", "right"):
                settings["caption"].update(position=vertical, alignment=horizontal)
                rect, font, _, _ = caption_layout("Caption placement", settings, 1280, 720)
                self.assertGreaterEqual(rect.left(), 0)
                self.assertLessEqual(rect.right(), 1280)
                self.assertGreaterEqual(rect.top(), 0)
                self.assertLessEqual(rect.bottom(), 720)
                center = rect.center()
                if horizontal == "center": self.assertAlmostEqual(center.x(), 640)
                if vertical == "center": self.assertAlmostEqual(center.y(), 360)
                if horizontal == "left": self.assertLess(center.x(), 640)
                if horizontal == "right": self.assertGreater(center.x(), 640)
                image = QtGui.QImage(1280, 720, QtGui.QImage.Format.Format_RGB888)
                image.fill(QtGui.QColor("#ff0000"))
                painter = QtGui.QPainter(image)
                draw_caption(painter, "Caption placement", settings, 1280, 720)
                painter.end()
                colors = np.frombuffer(image.constBits(), np.uint8).reshape(720, image.bytesPerLine())[:, :3840].reshape(720, 1280, 3)
                self.assertGreater(np.count_nonzero(colors[:, :, 1]), 0)
        settings["font_size"] = 48
        self.assertEqual(caption_layout("Font", settings, 1920, 1080)[1].pixelSize(), 72)

    def test_add_source_editor_persists_position_alignment_and_fonts_and_has_accessible_controls(self):
        dialog = SourceDialog(self.controller.scene_id, self.config.values["video"])
        dialog.kind.setCurrentIndex(dialog.kind.findData("captions"))
        fields = dialog.form.fields
        fields["settings.caption.position"][0].setCurrentIndex(0)
        fields["settings.caption.alignment"][0].setCurrentIndex(2)
        fields["settings.font_size"][0].setValue(48)
        fields["settings.caption.italic"][0].setChecked(True)
        for widget, _ in fields.values():
            self.assertTrue(widget.accessibleName())
            self.assertTrue(widget.accessibleDescription())
        dialog.show()
        self.app.processEvents()
        dialog.save()
        self.assertEqual(dialog.error.text(), "")
        dialog.result_source["visible"] = False
        identifier = self.store.save_source(dialog.result_source)
        self.controller.refresh_sources().result(timeout=3)
        saved = self.store.source(identifier)
        self.assertEqual(saved["settings"]["caption"]["position"], "top")
        self.assertEqual(saved["settings"]["caption"]["alignment"], "right")
        self.assertEqual(saved["settings"]["font_size"], 48)
        self.assertTrue(saved["settings"]["caption"]["italic"])
        self.assertEqual(self.engine.captions.snapshot(), {})

    def test_caption_inputs_follow_routes_mute_and_post_fader_levels(self):
        self.controller.refresh_sources().result(timeout=3)
        def audio(identifier, kind, level, *, muted=False, program=True, radio=True):
            settings = source_defaults(kind)
            settings.update(program=program, radio=radio)
            source = {"id": identifier, "name": identifier, "kind": kind, "visible": True,
                      "muted": muted, "gain_db": 20 * np.log10(.5) if identifier == "voice" else 0,
                      "settings": settings}
            decoder = SimpleNamespace(pull=lambda: np.full((960, 2), level, np.float32),
                                      stop=lambda: None, state="active", primed=True)
            return source, decoder
        inputs = [audio("voice", "microphone", .1), audio("muted", "microphone", .9, muted=True),
                  audio("desktop", "desktop_audio", .2, program=False),
                  audio("music", "audio_file", .3, radio=False)]
        self.engine.sources = [source for source, _ in inputs]
        self.engine.decoders = {source["id"]: decoder for source, decoder in inputs}
        samples = {}
        for mode in ("microphones", "program", "radio", "source:desktop"):
            identifier = "caption-" + mode
            self.engine.sources.append(caption_source(identifier, input=mode))
            def offer(block, timestamp, key=mode):
                samples[key] = block.copy()
                self.engine.stop_event.set()
            self.engine.captions.sources[identifier] = SimpleNamespace(settings={"input": mode}, offer=offer)
        self.engine.config["audio"]["master_gain_db"] = float(20 * np.log10(.5))
        try:
            self.engine._mix()
            for key, expected in (("microphones", .025), ("program", .175), ("radio", .125), ("source:desktop", .1)):
                np.testing.assert_allclose(samples[key], expected, atol=1e-6, err_msg=key)
        finally:
            self.engine.captions.sources.clear()

    def test_changing_source_type_then_opening_a_picker_retires_old_pages_safely(self):
        def edit_source():
            dialog = SourceDialog(self.controller.scene_id, self.config.values["video"])
            dialog.kind.setCurrentIndex(dialog.kind.findData("captions"))
            dialog.show()
            self.app.processEvents()
            dialog.save()
            self.assertIsNotNone(dialog.result_source)
        edit_source()
        # A nested event loop processes deletion of the old microphone pages.
        # They must no longer refer to the closed source dialog's backing store.
        picker = W.QFileDialog(None, "Caption lifecycle regression")
        picker.setOption(W.QFileDialog.Option.DontUseNativeDialog)
        QtCore.QTimer.singleShot(30, picker.reject)
        self.assertEqual(picker.exec(), W.QDialog.DialogCode.Rejected)

    def test_migration_requires_hiding_a_caption_source_before_async_model_load(self):
        self.controller.refresh_sources().result(timeout=3)
        self.engine.sources = [caption_source()]
        values = self.config.snapshot()
        values["database"]["backend"] = "mysql"
        with self.assertRaisesRegex(ValueError, "Hide live caption sources"):
            self.controller.apply_settings(values)
        self.assertEqual(self.config.values["database"]["backend"], "sqlite")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_visible_source_receives_main_audio_and_caption_pixels_reach_real_recording(self):
        import subprocess
        source = caption_source(input="program", chunk_seconds=2.0)
        source["scene_id"] = self.controller.scene_id
        identifier = self.store.save_source(source)
        self.store.save_source({"scene_id": self.controller.scene_id, "name": "Signal", "kind": "tone",
                                "settings": source_defaults("tone"), "sort_order": 1, "gain_db": -15})
        self.controller.refresh_sources()
        self.engine.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            self.controller.tick()
            if self.controller.status()["captions"].get(identifier, {}).get("text"):
                break
            time.sleep(.03)
        else:
            self.fail(str(self.controller.status()["captions"]))
        runtime = self.engine.captions.snapshot()[identifier]
        self.assertEqual(runtime.status()["text"], "Live captions work.")
        session = runtime.session
        self.engine.start_output("record")
        time.sleep(.7)
        self.engine.stop_output("record")
        deadline = time.monotonic() + 8
        while self.engine.finalizing and time.monotonic() < deadline:
            self.controller.tick()
            time.sleep(.03)
        self.assertFalse(self.engine.finalizing)
        self.assertEqual(self.engine.outputs["record"].state, "stopped", self.engine.outputs["record"].error)
        recording = self.engine.outputs["record"].destination
        decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(recording), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, timeout=10, check=True)
        frame = np.frombuffer(decoded.stdout, np.uint8).reshape(180, 320, 3)
        self.assertGreater(np.count_nonzero(frame[130:, :, :] > 100), 20)
        self.assertEqual(np.count_nonzero(frame[:100, :, :] > 100), 0)
        # Appearance edits preserve the loaded worker and session.
        saved = self.store.source(identifier)
        saved["settings"]["caption"].update(position="top", alignment="right")
        self.store.save_source(saved)
        self.controller.refresh_sources()
        self.engine.source_pool.submit(lambda: None).result(timeout=3)
        self.assertEqual(self.engine.captions.snapshot()[identifier].session, session)
        self.controller.perform("source.visible", {"id": identifier, "value": False})
        self.engine.source_pool.submit(lambda: None).result(timeout=3)
        self.assertNotIn(identifier, self.engine.captions.snapshot())
        self.assertEqual(runtime.display(6), "")
        runtime.thread.join(timeout=14)
        self.controller.collect_completions()
        self.assertTrue(self.controller.caption_history.cues(session))
        output = self.config.directory / "show.srt"
        self.assertGreater(self.controller.caption_history.export(session, output), 0)


if __name__ == "__main__":
    unittest.main()
