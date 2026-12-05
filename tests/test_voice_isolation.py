import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np

from ubuncast.config import DEFAULTS, RADIO_READY, RADIO_VOICE, validate, validate_source
from ubuncast.media.dsp import radio_filter
from ubuncast.media.isolation import BUNDLED_MODEL, MODEL_SHA256, audio_filters, isolation_plan
from ubuncast.media.production import master_file, ProductionCancelled


FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def process(samples, settings):
    result = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-filter_threads", "1",
                             "-f", "f32le", "-ar", "48000", "-ac", "1", "-i", "pipe:0",
                             "-af", radio_filter(settings), "-ar", "48000", "-ac", "1",
                             "-f", "f32le", "pipe:1"], input=samples.astype("<f4").tobytes(),
                            capture_output=True, timeout=15, check=True)
    return np.frombuffer(result.stdout, dtype="<f4")


class ProcessingConfigTests(unittest.TestCase):
    def test_upgrade_preserves_legacy_sound_and_validates_new_controls(self):
        old_keys = ("preset", "enabled", "input_gain_db", "highpass_hz", "lowpass_hz", "gate_db",
                    "gate_ratio", "compressor_db", "ratio", "attack_ms", "release_ms", "makeup_db", "limiter_db", "denoise")
        old = {key: RADIO_VOICE[key] for key in old_keys}
        p = validate_source("microphone", {"processing": old})["processing"]
        self.assertEqual({key: p[key] for key in old}, old)
        self.assertFalse(p["compressor2_enabled"])
        self.assertFalse(p["eq_enabled"])
        self.assertFalse(p["mono"])
        self.assertFalse(p["denoise"])
        for key, value in (("noise_mix", 1.1), ("noise_mode", "cuda"), ("eq_enabled", "yes"),
                           ("noise_floor_db", float("nan")), ("noise_model", "bad\npath"), ("ratio2", 50)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_source("microphone", {"processing": {key: value}})
        for key, value in (("target_lufs", -4), ("true_peak_db", 1), ("normalize", "true"), ("audio_kbps", 999)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate({"production": {key: value}})


@unittest.skipUnless(FFMPEG, "FFmpeg / ffprobe required")
class VoiceIsolationTests(unittest.TestCase):
    def neural(self):
        if "arnndn" not in audio_filters():
            self.skipTest("FFmpeg's arnndn filter is unavailable")

    def test_model_integrity_and_noise_reduction_without_a_gate(self):
        self.neural()
        self.assertEqual(hashlib.sha256(BUNDLED_MODEL.read_bytes()).hexdigest(), MODEL_SHA256)
        # Disabling every other effect prevents a gate / low-pass / mute from
        # masquerading as speech suppression.
        settings = {**RADIO_READY, "gate_enabled": False, "highpass_enabled": False,
                    "lowpass_enabled": False, "eq_enabled": False, "compressor_enabled": False,
                    "compressor2_enabled": False, "limiter_enabled": False}
        noise = np.random.default_rng(18).normal(0, .015, 4 * 48000)
        for mode in ("economy", "balanced", "increased"):
            with self.subTest(mode=mode):
                output = process(noise, {**settings, "noise_mode": mode})
                self.assertTrue(np.isfinite(output).all())
                self.assertGreater(len(output), len(noise) - 2000)
                self.assertLess(float(np.sqrt(np.mean(output[48000:-48000] ** 2))), .015 * .4)

    def test_speech_is_preserved_while_noise_in_pauses_is_reduced(self):
        self.neural()
        if "flite" not in audio_filters():
            self.skipTest("FFmpeg flite speech fixture unavailable")
        speech = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                 "flite=text=This is a clear voice checking a radio broadcast:voice=slt",
                                 "-ar", "48000", "-ac", "1", "-f", "f32le", "pipe:1"],
                                capture_output=True, timeout=10, check=True)
        clean = np.frombuffer(speech.stdout, dtype="<f4")
        signal = np.pad(clean, (48000, 96000))
        noisy = signal + np.random.default_rng(42).normal(0, .015, len(signal))
        settings = {**RADIO_READY, "gate_enabled": False, "eq_enabled": False,
                    "highpass_enabled": False, "lowpass_enabled": False,
                    "compressor_enabled": False, "compressor2_enabled": False, "limiter_enabled": False}
        output = process(noisy, settings)
        voice_rms = np.sqrt(np.mean(output[48000:48000 + len(clean)] ** 2))
        self.assertGreater(float(voice_rms), float(np.sqrt(np.mean(clean ** 2))) * .3)
        self.assertLess(float(np.sqrt(np.mean(output[-72000:-24000] ** 2))), .003)

    def test_missing_filter_and_invalid_models_have_explicit_fft_fallback(self):
        with patch("ubuncast.media.isolation.audio_filters", return_value={"afftdn"}):
            plan = isolation_plan(RADIO_READY)
            self.assertEqual(plan["backend"], "fft")
            self.assertIn("unavailable", plan["warning"])
            self.assertIn("afftdn", radio_filter(RADIO_READY, plan=plan))
            self.assertNotIn("arnndn", radio_filter(RADIO_READY, plan=plan))
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "invalid.rnnn"
            model.write_text("invalid model")
            for path in (model, model.with_name("missing.rnnn")):
                plan = isolation_plan({**RADIO_READY, "noise_model": str(path)})
                self.assertEqual(plan["backend"], "fft")
                self.assertTrue(plan["warning"])
        with patch("ubuncast.media.isolation.audio_filters", return_value=set()), self.assertRaises(ValueError):
            isolation_plan(RADIO_READY)

    def test_model_path_escaping_and_complete_preset_peak_ceiling(self):
        self.neural()
        with tempfile.TemporaryDirectory(prefix="voice '[,:]; ") as directory:
            model = Path(directory) / "voice '[,:]; \\.rnnn"
            shutil.copyfile(BUNDLED_MODEL, model)
            plan = isolation_plan({**RADIO_READY, "noise_model": str(model)})
            self.assertEqual(plan["backend"], "rnnoise", plan["warning"])
        # Test the real chain's limiter with isolation bypassed so it is not
        # possible to pass the ceiling check by suppressing the test signal.
        signal = np.sin(np.arange(48000) * 2 * np.pi * 997 / 48000) * 1.4
        output = process(signal, {**RADIO_READY, "denoise": False})
        self.assertGreater(float(np.sqrt(np.mean(output ** 2))), .02)
        self.assertLess(float(np.max(np.abs(output))), 10 ** (-1.5 / 20) + .005)


@unittest.skipUnless(FFMPEG, "FFmpeg / ffprobe required")
class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.config = copy.deepcopy(DEFAULTS)

    def tearDown(self):
        self.temporary.cleanup()

    def generate(self, name="input.wav", silence=False, video=False):
        path = self.directory / name
        command = ["ffmpeg", "-v", "error"]
        if video:
            command += ["-f", "lavfi", "-i", "testsrc2=s=320x180:r=10"]
        command += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo" if silence else "anoisesrc=r=48000:a=0.15:s=42", "-t", "4"]
        if video:
            command += ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-c:a", "aac"]
        subprocess.run(command + [str(path)], capture_output=True, timeout=10, check=True)
        return path

    def test_two_pass_loudness_targets_and_original_are_preserved(self):
        source = self.generate()
        original = source.read_bytes()
        target = self.directory / "finished.flac"
        result = master_file(source, target, self.config)
        self.assertEqual(source.read_bytes(), original)
        self.assertLess(abs(float(result["loudness"]["output_i"]) + 16), .5)
        self.assertLessEqual(float(result["loudness"]["output_tp"]), -1.4)
        self.assertEqual(list(self.directory.glob(".ubuncast-production-*")), [])
        with self.assertRaises(ValueError):
            master_file(source, target, self.config)
        with self.assertRaises(ValueError):
            master_file(source, source, self.config)

    def test_silent_input_and_cancelled_exports_do_not_leave_partial_files(self):
        source = self.generate(silence=True)
        target = self.directory / "silent.flac"
        result = master_file(source, target, self.config)
        self.assertIn("Silent", result["warning"])
        self.assertIsNone(result["loudness"])
        cancel = threading.Event()
        def progress(_):
            cancel.set()
        second = self.directory / "cancelled.flac"
        with self.assertRaises(ProductionCancelled):
            master_file(source, second, self.config, cancel=cancel, progress=progress)
        self.assertFalse(second.exists())
        self.assertEqual(list(self.directory.glob(".ubuncast-production-*")), [])

    def test_production_copy_keeps_video_packets_and_voice_chain_can_be_enabled(self):
        source = self.generate("input.mkv", video=True)
        target = self.directory / "finished.mkv"
        self.config["production"]["apply_voice_chain"] = True
        master_file(source, target, self.config)
        hashes = []
        for path in (source, target):
            result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
                                     "-c:v", "copy", "-f", "hash", "-hash", "sha256", "-"],
                                    capture_output=True, check=True, timeout=10)
            hashes.append(result.stdout)
        self.assertEqual(hashes[0], hashes[1])


if __name__ == "__main__":
    unittest.main()
