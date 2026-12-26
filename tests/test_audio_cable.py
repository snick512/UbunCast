"""Virtual microphone lifecycle and actual PCM delivery, without user devices."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import numpy as np

from ubuncast.config import Config, source_defaults, validate
from ubuncast.media.audio_cable import AudioCable, BLOCK_BYTES, SINK_NAME, SOURCE_NAME

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QT_AVAILABLE = bool(importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"))
if QT_AVAILABLE:
    from ubuncast.qt import QtWidgets as W
    from ubuncast.controller import Controller
    from ubuncast.media.engine import Engine
    from ubuncast.storage import Store
    from ubuncast.ui.settings import SettingsDialog
    from ubuncast.ui.window import Window


class AudioServer:
    """Only emulate pactl; PCM travels through a real nonblocking child pipe."""

    def __init__(self):
        self.calls, self.modules = [], {}
        self.next_id = 41
        self.existing_source = self.fail_remap = False

    def run(self, command, **options):
        if command[0] != "pactl":
            raise AssertionError(command)
        self.calls.append(command[1:])
        args = command[1:]
        text, status = "", 0
        if args == ["list", "short", "sources"] and self.existing_source:
            text = "10\tubuncast\tother-owner\n"
        elif args == ["list", "short", "modules"]:
            text = "\n".join(f"{identifier}\t{name}\t{arguments}\t0" for identifier, (name, arguments) in self.modules.items())
        elif args[0] == "load-module":
            if self.fail_remap and args[1] == "module-remap-source":
                return subprocess.CompletedProcess(command, 1, "", "remap unavailable")
            text = str(self.next_id)
            self.modules[text] = (args[1], " ".join(args[2:]))
            self.next_id += 1
        elif args[0] == "unload-module":
            self.modules.pop(args[1], None)
        return subprocess.CompletedProcess(command, status, text, "")


class CableTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "main.pcm"
        self.server, self.cable, self.processes = AudioServer(), AudioCable(), []
        self.native = patch("ubuncast.media.audio_cable.subprocess.run", side_effect=self.server.run)
        self.which = patch("ubuncast.media.audio_cable.shutil.which", side_effect=lambda name: "/usr/bin/" + name)
        self.platform = patch("ubuncast.media.audio_cable.sys.platform", "linux")
        self.player = patch.object(self.cable, "_start_process", side_effect=self.start_receiver)
        for item in (self.native, self.which, self.platform, self.player):
            item.start()

    def tearDown(self):
        self.cable.close()
        for item in (self.player, self.platform, self.which, self.native):
            item.stop()
        for process in self.processes:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=3)
        self.temporary.cleanup()

    def start_receiver(self):
        script = ("import os,sys\n"
                  "with open(sys.argv[1], 'ab', buffering=0) as output:\n"
                  " while True:\n"
                  "  block = os.read(0, 7680)\n"
                  "  if not block: break\n"
                  "  output.write(block)\n")
        return self.child(script, str(self.path))

    def child(self, script, *arguments):
        process = subprocess.Popen([sys.executable, "-c", script, *arguments], stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, bufsize=0)
        self.processes.append(process)
        return process

    def wait_for(self, predicate, timeout=3):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.01)
        self.fail("Timed out: " + str(self.cable.status()))

    def enable(self):
        self.cable.configure(True)
        self.wait_for(lambda: self.cable.status()["state"] == "active")

    def test_disabled_cable_does_not_touch_audio_server(self):
        self.cable.configure(False)
        self.cable.offer_audio(bytes(BLOCK_BYTES))
        self.assertEqual(self.cable.status()["state"], "off")
        self.assertEqual(self.server.calls, [])
        self.assertEqual(self.processes, [])

    def test_named_source_receives_exact_main_pcm_and_disable_removes_owned_modules(self):
        self.server.modules["9"] = ("module-null-sink", "sink_name=unrelated")
        self.enable()
        data = np.linspace(-.2, .2, 960 * 2, dtype="<f4").tobytes()
        self.cable.offer_audio(data)
        self.wait_for(lambda: self.path.exists() and self.path.stat().st_size >= len(data))
        self.assertEqual(self.path.read_bytes(), data)
        source = next(call for call in self.server.calls if call[:2] == ["load-module", "module-remap-source"])
        self.assertIn("source_name=" + SOURCE_NAME, source)
        self.assertIn("master=" + SINK_NAME + ".monitor", source)
        self.assertIn("device.description=UbunCast ", " ".join(source))
        self.assertEqual(self.cable.status()["name"], "UbunCast")
        self.cable.configure(False)
        self.wait_for(lambda: self.cable.status()["state"] == "off")
        self.assertEqual(set(self.server.modules), {"9"})
        self.assertEqual([call for call in self.server.calls if call[0] == "unload-module"],
                         [["unload-module", "42"], ["unload-module", "41"]])
        self.assertTrue(all(process.poll() is not None for process in self.processes))
        self.assertFalse(any(call[0].startswith(("set-default", "move-")) for call in self.server.calls))

    def test_partial_startup_failure_cleans_sink_and_can_retry(self):
        self.server.fail_remap = True
        self.cable.configure(True)
        self.wait_for(lambda: self.cable.status()["state"] == "failed")
        self.assertIn("remap unavailable", self.cable.status()["error"])
        self.assertEqual(self.server.modules, {})
        self.server.fail_remap = False
        self.enable()
        self.assertEqual(len(self.server.modules), 2)

    def test_existing_source_is_never_reused_or_unloaded(self):
        self.server.existing_source = True
        self.cable.configure(True)
        self.wait_for(lambda: self.cable.status()["state"] == "failed")
        self.assertIn("already exists", self.cable.status()["error"])
        self.assertFalse(any(call[0] in {"load-module", "unload-module"} for call in self.server.calls))

    def test_missing_utilities_fail_only_cable_without_native_calls(self):
        with patch("ubuncast.media.audio_cable.shutil.which", return_value=None):
            self.cable.configure(True)
            self.wait_for(lambda: self.cable.status()["state"] == "failed")
        self.assertIn("pulseaudio-utils", self.cable.status()["error"])
        self.assertEqual(self.server.calls, [])

    def test_non_linux_has_actionable_error(self):
        with patch("ubuncast.media.audio_cable.sys.platform", "darwin"):
            self.cable.configure(True)
            self.wait_for(lambda: self.cable.status()["state"] == "failed")
        self.assertIn("Linux", self.cable.status()["error"])
        self.assertEqual(self.server.calls, [])

    def test_disable_during_startup_cancels_without_creating_source(self):
        loaded, release = threading.Event(), threading.Event()
        original = self.cable._load
        def slow_load(*args):
            original(*args)
            loaded.set()
            release.wait(timeout=2)
        with patch.object(self.cable, "_load", side_effect=slow_load):
            self.cable.configure(True)
            self.assertTrue(loaded.wait(timeout=2))
            self.cable.configure(False)
            release.set()
            self.wait_for(lambda: self.cable.status()["state"] == "off")
        self.assertEqual(self.server.modules, {})
        self.assertFalse(any(call[:2] == ["load-module", "module-remap-source"] for call in self.server.calls))

    def test_recycled_module_ids_and_other_instance_ownership_are_not_unloaded(self):
        self.server.modules["41"] = ("module-null-sink", "sink_name=" + SINK_NAME + ' sink_properties="ubuncast.owner=someone-else"')
        self.server.modules["42"] = ("module-remap-source", "source_name=other")
        self.assertEqual(self.cable._cleanup(None, [("41", "module-null-sink", "sink_name=" + SINK_NAME),
                                                  ("42", "module-remap-source", "source_name=" + SOURCE_NAME)]), "")
        self.assertEqual(set(self.server.modules), {"41", "42"})

    def test_queue_is_bounded_and_retains_latest_blocks(self):
        with self.cable._condition:
            self.cable._enabled, self.cable._state = True, "active"
        for number in range(30):
            self.cable.offer_audio(bytes([number]) * BLOCK_BYTES)
        self.assertEqual(len(self.cable._blocks), 5)
        self.assertEqual(self.cable._blocks[0][0], 25)
        self.assertEqual(self.cable.status()["dropped_blocks"], 25)
        self.cable.configure(False)
        self.wait_for(lambda: self.cable.status()["state"] == "off")

    def test_playback_disconnect_reports_error_and_removes_devices(self):
        with patch.object(self.cable, "_start_process", side_effect=lambda: self.child("import sys; sys.stderr.write('receiver disconnected'); sys.exit(1)")):
            self.cable.configure(True)
            self.wait_for(lambda: self.cable.status()["state"] == "failed")
        self.assertIn("receiver disconnected", self.cable.status()["error"])
        self.assertEqual(self.server.modules, {})

    def test_blocked_playback_cannot_hold_up_mixer_or_shutdown(self):
        with patch.object(self.cable, "_start_process", side_effect=lambda: self.child("import time; time.sleep(15)")):
            self.enable()
            deadline = time.monotonic() + 3
            while self.cable.status()["state"] == "active" and time.monotonic() < deadline:
                self.cable.offer_audio(bytes(BLOCK_BYTES))
                time.sleep(.005)
            self.wait_for(lambda: self.cable.status()["state"] == "failed")
        self.assertIn("stopped accepting", self.cable.status()["error"])
        self.assertEqual(self.server.modules, {})

    def test_native_control_timeout_has_actionable_failure(self):
        with patch("ubuncast.media.audio_cable.subprocess.run", side_effect=subprocess.TimeoutExpired("pactl", 3)):
            self.cable.configure(True)
            self.wait_for(lambda: self.cable.status()["state"] == "failed")
        self.assertIn("did not respond", self.cable.status()["error"])

    def test_reenable_during_shutdown_replaces_devices_and_close_removes_them(self):
        self.enable()
        self.cable.configure(False)
        self.cable.configure(True)
        self.wait_for(lambda: self.cable.status()["state"] == "active" and len(self.processes) == 2)
        self.assertEqual(len(self.server.modules), 2)
        self.assertIsNotNone(self.processes[0].poll())
        self.cable.close()
        self.assertEqual(self.server.modules, {})
        self.assertFalse(self.cable._thread.is_alive())

    def test_playback_command_targets_only_cable_with_shared_pcm_format(self):
        with patch("ubuncast.media.audio_cable.subprocess.Popen") as start:
            AudioCable._start_process()
        command = start.call_args.args[0]
        for argument in ("--device=" + SINK_NAME, "--client-name=UbunCast", "--raw", "--playback",
                         "--rate=48000", "--format=float32le", "--channels=2"):
            self.assertIn(argument, command)
        self.assertNotIn("--record", command)


class CableConfigTests(unittest.TestCase):
    def test_opt_in_preference_round_trip_and_strict_type(self):
        self.assertFalse(validate({})["audio_cable"]["enabled"])
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            values = config.snapshot()
            values["audio_cable"]["enabled"] = True
            config.save(values)
            self.assertTrue(Config(directory).values["audio_cable"]["enabled"])
            values["audio_cable"]["enabled"] = "yes"
            with self.assertRaises(ValueError):
                validate(values)


@unittest.skipUnless(QT_AVAILABLE, "Qt 6 is required")
class CableDesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        self.store = Store(self.temporary.name, self.config.values["database"])
        self.engine = Engine(self.config.values, self.temporary.name)
        self.controller = Controller(self.config, self.store, self.engine)

    def tearDown(self):
        self.engine.shutdown()
        self.controller.store.close()
        self.temporary.cleanup()

    def test_dashboard_and_settings_persist_preference_without_restart_of_outputs(self):
        window, dialog = Window(self.controller), SettingsDialog(self.controller)
        try:
            dialog.show()
            self.app.processEvents()
            self.assertTrue(dialog.audio_cable_timer.isActive())
            with patch.object(self.engine.audio_cable, "configure") as configure, patch.object(self.engine, "is_busy", return_value=True):
                field = dialog.form.fields["audio_cable.enabled"][0]
                self.assertTrue(field.accessibleDescription())
                field.setChecked(True)
                dialog.save(False)
                self.assertEqual(dialog.error.text(), "")
                self.assertTrue(Config(self.temporary.name).values["audio_cable"]["enabled"])
                configure.assert_called_once_with(True)
                self.controller.perform("audio_cable.enable", {"value": False})
                self.assertFalse(self.config.values["audio_cable"]["enabled"])
                self.assertEqual(configure.call_count, 2)
            window.audio_cable.update_state({"enabled": True, "state": "failed", "error": "Test disconnection", "dropped_blocks": 2})
            self.assertTrue(window.audio_cable.enable.isChecked())
            self.assertFalse(window.audio_cable.retry.isHidden())
            self.assertIn("Test disconnection", window.audio_cable.status.accessibleName())
            for value in (1, "yes", None):
                with self.assertRaises(ValueError):
                    self.controller.perform("audio_cable.enable", {"value": value})
        finally:
            dialog.close()
            window.close()
        self.assertFalse(dialog.audio_cable_timer.isActive())

    def test_engine_start_restores_enabled_cable_and_shutdown_closes_it(self):
        self.engine.config["audio_cable"]["enabled"] = True
        with patch.object(self.engine.audio_cable, "configure") as configure, patch.object(self.engine.audio_cable, "close") as close:
            self.engine.start()
            configure.assert_called_once_with(True)
            self.engine.shutdown()
            close.assert_called_once()
        # teardown may safely close the already finalized engine again.

    def test_finished_main_mix_obeys_routes_gain_mute_and_master_ceiling(self):
        class Constant:
            state, primed = "active", True
            def __init__(self, value): self.value = value
            def pull(self): return np.full((960, 2), self.value, dtype="<f4")
            def stop(self): pass
        self.engine.source_pool.shutdown(wait=True)
        sources = []
        for identifier, main, value in (("main", True, .4), ("other-buses", False, .7)):
            settings = source_defaults("microphone")
            settings.update(program=main, radio=True, monitor=True,
                            recording_tracks={str(n): True for n in range(2, 7)})
            sources.append({"id": identifier, "kind": "microphone", "settings": settings,
                            "gain_db": -6.0, "muted": False, "visible": True})
            self.engine.decoders[identifier] = Constant(value)
        self.engine.sources = sources
        self.engine.config["audio"].update(master_gain_db=-3, monitor=False)
        def tick():
            self.engine.stop_event.clear()
            with patch.object(self.engine.stop_event, "wait", side_effect=lambda _: self.engine.stop_event.set()), \
                    patch.object(self.engine.audio_cable, "offer_audio") as offer:
                self.engine._mix()
            return np.frombuffer(offer.call_args.args[0], dtype="<f4")
        np.testing.assert_allclose(tick(), .4 * 10 ** (-9 / 20), rtol=1e-6)
        self.assertEqual(self.engine.outputs, {})
        sources[0]["muted"] = True
        np.testing.assert_array_equal(tick(), 0)
        sources[0]["muted"], sources[0]["gain_db"] = False, 18
        self.engine.config["audio"]["master_gain_db"] = 18
        self.assertLessEqual(float(abs(tick()).max()), 10 ** (-1 / 20) + 1e-6)


if __name__ == "__main__":
    unittest.main()
