"""Synthetic sidechains, sample timing, real mixer routes and saved UI controls."""

import copy
import importlib.util
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np

from ubuncast.config import Config, DEFAULTS, DUCKING_DEFAULTS, DUCKING_RULE_DEFAULTS, source_defaults, validate
from ubuncast.media.ducking import Ducking, ROUTES, ducked

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QT_AVAILABLE = bool(importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"))


def source(identifier, kind, **settings):
    return {"id": identifier, "name": identifier, "kind": kind, "settings": {**source_defaults(kind), **settings},
            "muted": False, "visible": True, "gain_db": 0.0}


def audio(level=.2):
    return np.full((960, 2), level, dtype=np.float32)


def settings(**fields):
    return {"enabled": True, "rules": [{**DUCKING_RULE_DEFAULTS, **fields}]}


class DuckingConfigTests(unittest.TestCase):
    def test_old_profiles_start_bypassed_and_rules_round_trip(self):
        self.assertEqual(validate({})["ducking"], DUCKING_DEFAULTS)
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            values = config.snapshot()
            values["ducking"] = settings(trigger="track:2", target="source:__playlist__", scope="track:6", reduction_db=-23.5)
            config.save(values)
            self.assertEqual(Config(directory).values["ducking"], values["ducking"])

    def test_invalid_rules_leave_saved_profile_unchanged(self):
        bad_rules = [{"reduction_db": 1}, {"threshold_db": float("nan")}, {"attack_ms": 0},
                     {"release_ms": float("inf")}, {"hold_ms": -1}, {"hysteresis_db": True},
                     {"enabled": 1}, {"scope": "track:7"}, {"trigger": []}, {"target": "source:"},
                     {"trigger": "source:mic", "target": "source:mic"}]
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            before = config.path.read_bytes()
            for fields in bad_rules:
                values = config.snapshot()
                values["ducking"] = settings(**fields)
                with self.subTest(fields=fields), self.assertRaises(ValueError):
                    config.save(values)
                self.assertEqual(before, config.path.read_bytes())
            for rules in (False, [False], [DUCKING_RULE_DEFAULTS] * 2, [DUCKING_RULE_DEFAULTS] * 33):
                values = config.snapshot()
                values["ducking"]["rules"] = rules
                with self.subTest(rules=rules), self.assertRaises(ValueError):
                    config.save(values)


class DuckingDSPTests(unittest.TestCase):
    def setUp(self):
        self.mic = source("mic", "microphone", program=False, radio=False, recording_tracks={"2": True})
        self.pad = source("pad", "sample_pad", recording_tracks={"6": True})
        self.sources = [self.pad, self.mic]
        self.blocks = {"mic": audio(), "pad": audio(.1)}
        self.processor = Ducking()

    def curve(self, config, blocks=None, route="program", target="pad", count=1):
        result = []
        for _ in range(count):
            gains = self.processor.process(self.sources, self.blocks if blocks is None else blocks, config)
            result.append(gains.get((target, route), np.ones((960, 1), dtype=np.float32))[:, 0])
        return np.concatenate(result)

    def test_microphone_ducks_pad_on_every_route_independent_of_channels_and_order(self):
        gains = self.processor.process(self.sources, self.blocks, settings())
        for route in ROUTES:
            self.assertAlmostEqual(float(gains[("pad", route)][-1, 0]), 10 ** (-18 / 20), places=6)
            self.assertNotIn(("mic", route), gains)
        other = Ducking().process(list(reversed(self.sources)), self.blocks, settings())
        np.testing.assert_array_equal(other[("pad", "program")], gains[("pad", "program")])

    def test_selected_input_and_route_affect_only_that_pair(self):
        self.sources.append(source("pad2", "sample_pad"))
        self.blocks["pad2"] = audio(.1)
        gains = self.processor.process(self.sources, self.blocks, settings(trigger="source:mic", target="source:pad", scope="track:6", reduction_db=-24))
        self.assertEqual(set(gains), {("pad", "track:6")})
        self.assertAlmostEqual(float(gains[("pad", "track:6")][-1, 0]), 10 ** (-24 / 20), places=6)
        np.testing.assert_array_equal(ducked(self.blocks["pad"], gains, "pad", "program"), self.blocks["pad"])

    def test_video_playlist_and_other_audio_inputs_can_be_targets(self):
        for selector, kind, identifier in (("video_pads", "video_pad", "video"),
                                           ("playlist", "audio_file", "__playlist__"),
                                           ("others", "desktop_audio", "desktop")):
            with self.subTest(selector=selector):
                self.sources.append(source(identifier, kind))
                self.blocks[identifier] = audio(.1)
                gains = Ducking().process(self.sources, self.blocks, settings(target=selector))
                self.assertIn((identifier, "program"), gains)
                self.assertNotIn(("mic", "program"), gains)

    def test_attack_hold_and_release_are_smooth_and_sample_timed(self):
        config = settings(attack_ms=60, hold_ms=30, release_ms=80)
        attack = self.curve(config, count=4)
        db = 20 * np.log10(attack)
        self.assertAlmostEqual(float(db[2879]), -18, places=4)
        self.assertTrue(np.all(np.diff(db[:2880]) < 0))
        np.testing.assert_allclose(db[2880:], -18, atol=1e-4)
        release = self.curve(config, {"pad": audio(.1)}, count=6)
        db = 20 * np.log10(release)
        np.testing.assert_allclose(db[:1440], -18, atol=1e-4)
        self.assertGreater(float(db[1440]), -18)
        self.assertTrue(np.all(np.diff(db[1440:5280]) > 0))
        np.testing.assert_allclose(db[5280:], 0, atol=1e-4)
        self.assertLess(float(np.max(np.abs(np.diff(np.concatenate((attack, release)))))), .001)

    def test_hysteresis_ignores_noise_but_holds_quiet_words(self):
        config = settings(hold_ms=0, release_ms=20)
        quiet = {**self.blocks, "mic": audio(10 ** (-39 / 20))}
        np.testing.assert_array_equal(self.curve(config, quiet), np.ones(960))
        self.curve(config)
        np.testing.assert_allclose(self.curve(config, quiet), 10 ** (-18 / 20), atol=1e-6)
        below_margin = {**self.blocks, "mic": audio(10 ** (-45 / 20))}
        self.assertAlmostEqual(float(self.curve(config, below_margin)[-1]), 1, places=6)

    def test_stereo_detector_handles_opposite_polarity_and_single_channel(self):
        self.blocks["mic"][:, 1] *= -1
        self.assertLess(float(self.curve(settings())[-1]), .2)
        self.blocks["mic"][:, 1] = 0
        self.assertLess(float(self.curve(settings())[-1]), .2)

    def test_muted_or_missing_microphone_does_not_trigger(self):
        blocks = {"pad": self.blocks["pad"]}
        self.assertEqual(self.processor.process(self.sources, blocks, settings()), {})
        self.assertFalse(self.processor.status[0]["active"])
        self.assertEqual(Ducking().process([self.pad], blocks, settings()), {})

    def test_track_trigger_excludes_target_so_music_cannot_duck_itself(self):
        self.pad["settings"]["recording_tracks"]["2"] = True
        config = settings(trigger="track:2")
        self.assertEqual(self.processor.process(self.sources, {"pad": audio(.7)}, config), {})
        self.assertLess(float(self.curve(config)[-1]), .2)

    def test_main_trigger_respects_assignments_and_preduck_audio(self):
        config = settings(trigger="track:1")
        self.assertEqual(self.processor.process(self.sources, self.blocks, config), {})
        self.mic["settings"]["program"] = True
        self.assertLess(float(self.curve(config)[-1]), .2)

    def test_channel_can_duck_all_inputs_outside_its_own_assignments(self):
        gains = self.processor.process(self.sources, self.blocks, settings(trigger="track:2", target="others"))
        self.assertIn(("pad", "program"), gains)
        self.assertNotIn(("mic", "track:2"), gains)

    def test_zero_reduction_never_changes_the_audio(self):
        self.assertEqual(self.processor.process(self.sources, self.blocks, settings(reduction_db=0)), {})

    def test_overlapping_scopes_leave_other_routes_at_their_own_reduction(self):
        config = settings(reduction_db=-12)
        config["rules"].append({**DUCKING_RULE_DEFAULTS, "id": "record_only", "scope": "track:6", "reduction_db": -24})
        gains = self.processor.process(self.sources, self.blocks, config)
        self.assertAlmostEqual(float(gains[("pad", "program")][-1, 0]), 10 ** (-12 / 20), places=6)
        self.assertAlmostEqual(float(gains[("pad", "track:6")][-1, 0]), 10 ** (-24 / 20), places=6)

    def test_rules_use_deepest_reduction_without_stacking(self):
        config = settings(reduction_db=-12)
        config["rules"].append({**DUCKING_RULE_DEFAULTS, "id": "second", "reduction_db": -24})
        self.assertAlmostEqual(float(self.curve(config)[-1]), 10 ** (-24 / 20), places=6)

    def test_bypass_rule_disable_and_delete_fade_back_to_unity(self):
        for change in (lambda c: c.update(enabled=False), lambda c: c["rules"][0].update(enabled=False),
                       lambda c: c.update(rules=[])):
            with self.subTest(change=change):
                self.processor = Ducking()
                config = settings(release_ms=80)
                before = self.curve(config)[-1]
                change(config)
                recovery = self.curve(config, count=5)
                self.assertGreater(float(recovery[0]), float(before))
                self.assertLess(float(recovery[0]), float(before) + .01)
                self.assertEqual(float(recovery[-1]), 1)
                self.assertEqual(self.processor.envelopes, {})

    def test_live_route_change_fades_old_route_and_attacks_new_route(self):
        config = settings(scope="radio", release_ms=80)
        self.curve(config, route="radio")
        config["rules"][0]["scope"] = "program"
        gains = self.processor.process(self.sources, self.blocks, config)
        self.assertGreater(float(gains[("pad", "radio")][-1, 0]), 10 ** (-18 / 20))
        self.assertAlmostEqual(float(gains[("pad", "program")][-1, 0]), 10 ** (-18 / 20), places=6)


@unittest.skipUnless(QT_AVAILABLE, "Qt required for the mixer")
class DuckingMixerTests(unittest.TestCase):
    def run_mix(self, scope="all", muted=False):
        from ubuncast.media.engine import Engine

        class Clock(threading.Event):
            def __init__(self):
                super().__init__()
                self.blocks = 0

            def wait(self, timeout=None):
                self.blocks += 1
                if self.blocks == 4:
                    self.set()
                return self.is_set()

        class Decoder:
            state, primed = "active", True

            def __init__(self, value):
                self.value, self.pulls = value, 0

            def pull(self):
                self.pulls += 1
                return audio(self.value)

            def stop(self):
                pass

        class Output:
            def __init__(self, kind, multitrack=False):
                self.kind, self.multitrack, self.blocks = kind, multitrack, []

            def offer_audio(self, data):
                self.blocks.append(data)

        with tempfile.TemporaryDirectory() as directory:
            values = copy.deepcopy(DEFAULTS)
            values["ducking"] = settings(scope=scope)
            engine = Engine(values, directory)
            engine.stop_event = Clock()
            mic = source("mic", "microphone", program=False, radio=False, monitor=False, recording_tracks={"2": True})
            mic["muted"] = muted
            pad = source("pad", "sample_pad", local_output=True, recording_tracks={"3": True, "6": True})
            pad["gain_db"] = -6
            engine.sources = [pad, mic]
            engine.decoders = {"mic": Decoder(.2), "pad": Decoder(.1)}
            radio, record = Output("icecast"), Output("record", True)
            engine.outputs = {"icecast": radio, "record": record}
            cable = []
            try:
                with patch.object(engine.audio_cable, "offer_audio", side_effect=cable.append):
                    engine._mix()
                base = .1 * 10 ** (-6 / 20)
                lowered = base * 10 ** (-18 / 20)
                tracks = np.frombuffer(record.blocks[-1], dtype="<f4").reshape(960, 12)
                np.testing.assert_allclose(tracks[:, :2], base if scope == "track:3" or muted else lowered, atol=1e-7)
                np.testing.assert_allclose(tracks[:, 2:4], 0 if muted else .2, atol=1e-7)
                np.testing.assert_allclose(tracks[:, 4:6], base if muted else lowered, atol=1e-7)
                np.testing.assert_allclose(tracks[:, 10:12], base if scope == "track:3" or muted else lowered, atol=1e-7)
                expected = base if scope == "track:3" or muted else lowered
                np.testing.assert_allclose(np.frombuffer(radio.blocks[-1], dtype="<f4"), expected, atol=1e-7)
                np.testing.assert_allclose(np.frombuffer(cable[-1], dtype="<f4"), expected, atol=1e-7)
                local = []
                while not engine.monitor_queue.empty():
                    local.append(engine.monitor_queue.get_nowait())
                np.testing.assert_allclose(np.frombuffer(local[-1], dtype="<f4"), expected, atol=1e-7)
                self.assertEqual([decoder.pulls for decoder in engine.decoders.values()], [4, 4])
                self.assertEqual(pad["gain_db"], -6)
            finally:
                engine.outputs.clear()
                engine.shutdown()

    def test_all_routes_include_main_radio_local_cable_and_assigned_tracks(self):
        self.run_mix()

    def test_specific_track_preserves_every_other_mix(self):
        self.run_mix("track:3")

    def test_muted_trigger_leaves_target_at_its_normal_fader_level(self):
        self.run_mix(muted=True)


@unittest.skipUnless(QT_AVAILABLE, "Qt required")
class DuckingUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ubuncast.qt import QtWidgets as W
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        from tests.test_desktop import DesktopTests
        DesktopTests.setUp(self)

    def tearDown(self):
        from tests.test_desktop import DesktopTests
        DesktopTests.tearDown(self)

    def test_dialog_applies_live_without_reopening_sources_and_preserves_rules(self):
        from ubuncast.ui.ducking import DuckingDialog
        dialog = DuckingDialog(self.controller)
        try:
            panel = dialog.panel
            panel.enabled.setChecked(True)
            panel.rule_form.fields["reduction_db"][0].setValue(-23.5)
            panel.rule_form.fields["scope"][0].setCurrentIndex(6)  # Track 3.
            panel.add_rule()
            panel.rule_form.fields["target"][0].setCurrentIndex(2)  # Playlist.
            panel.list.setCurrentRow(0)
            self.assertEqual(panel.rule_form.read()["reduction_db"], -23.5)
            with patch.object(self.engine, "is_busy", return_value=True), patch.object(self.engine, "set_sources") as reopen:
                dialog.save(False)
                reopen.assert_not_called()
            self.assertEqual(dialog.error.text(), "")
            saved = self.config.values["ducking"]
            self.assertEqual(saved["rules"][0]["scope"], "track:3")
            self.assertEqual(saved["rules"][1]["target"], "playlist")
            self.assertEqual(saved, self.engine.config["ducking"])
            panel.reset_timing()
            self.assertEqual(panel.read()["rules"][0]["reduction_db"], -18)
            self.assertEqual(panel.read()["rules"][0]["scope"], "track:3")
            panel.remove_rule()
            panel.remove_rule()
            self.assertEqual(panel.read()["rules"], [])
        finally:
            dialog.close()

    def test_settings_tab_preserves_unavailable_inputs_and_cancel_does_not_save(self):
        from ubuncast.ui.settings import SettingsDialog
        values = self.config.snapshot()
        values["ducking"] = settings(trigger="source:missing", target="playlist")
        self.controller.apply_settings(values)
        dialog = SettingsDialog(self.controller)
        try:
            self.assertIn("Ducking", [dialog.tabs.tabText(n) for n in range(dialog.tabs.count())])
            field = dialog.ducking.rule_form.fields["trigger"][0]
            self.assertEqual(field.currentData(), "source:missing")
            self.assertEqual(dialog.read()["ducking"], values["ducking"])
            dialog.ducking.enabled.setChecked(False)
            dialog.reject()
            self.assertTrue(self.config.values["ducking"]["enabled"])
        finally:
            dialog.close()


if __name__ == "__main__":
    unittest.main()
