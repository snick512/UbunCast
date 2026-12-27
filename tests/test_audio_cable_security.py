"""Adversarial local audio-control replies and bounded native child output."""

import os
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from ubuncast.media.audio_cable import AudioCable, _run_control
from tests import test_security_console as console_fixtures


class CableOwnershipSecurityTests(unittest.TestCase):
    def setUp(self):
        self.cable = AudioCable()

    def tearDown(self):
        self.cable.close()

    def cleanup(self, arguments, module="module-null-sink", marker="sink_name=ubuncast_main"):
        calls = []
        def control(*args):
            calls.append(args)
            return "41\t" + module + "\t" + arguments + "\t0" if args == ("list", "short", "modules") else ""
        with patch.object(self.cable, "_pactl", side_effect=control):
            self.cable._cleanup(None, [("41", module, marker)])
        return ("unload-module", "41") in calls

    def test_exact_owned_sink_and_source_can_be_removed(self):
        owner = self.cable._owner
        self.assertTrue(self.cleanup('sink_name=ubuncast_main sink_properties="device.description=UbunCast-Main ' + owner + '"'))
        self.assertTrue(self.cleanup('source_name=ubuncast source_properties="device.description=UbunCast ' + owner + '"',
                                     "module-remap-source", "source_name=ubuncast"))

    def test_owner_prefix_or_suffix_does_not_authorize_cleanup(self):
        for owner in (self.cable._owner + "-foreign", "foreign." + self.cable._owner):
            with self.subTest(owner=owner):
                self.assertFalse(self.cleanup('sink_name=ubuncast_main sink_properties="' + owner + '"'))

    def test_owner_text_inside_another_property_does_not_authorize_cleanup(self):
        properties = "device.description=" + self.cable._owner + " ubuncast.owner=foreign"
        self.assertFalse(self.cleanup('sink_name=ubuncast_main sink_properties="' + properties + '"'))
        self.assertFalse(self.cleanup('sink_name=ubuncast_main other="' + self.cable._owner + '"'))

    def test_duplicate_owners_and_property_groups_are_refused(self):
        owner = self.cable._owner
        for properties in (owner + " ubuncast.owner=foreign", owner + " " + owner):
            with self.subTest(properties=properties):
                self.assertFalse(self.cleanup('sink_name=ubuncast_main sink_properties="' + properties + '"'))
        self.assertFalse(self.cleanup('sink_name=ubuncast_main sink_properties="' + owner + '" sink_properties="' + owner + '"'))

    def test_duplicate_or_embedded_device_names_are_refused(self):
        owner = self.cable._owner
        for names in ("sink_name=ubuncast_main sink_name=foreign", "sink_name=ubuncast_main sink_name=ubuncast_main"):
            self.assertFalse(self.cleanup(names + ' sink_properties="' + owner + '"'))
        self.assertFalse(self.cleanup('sink_properties="sink_name=ubuncast_main ' + owner + '"'))

    def test_malformed_quoting_and_wrong_property_kind_fail_closed(self):
        self.assertFalse(self.cleanup('sink_name=ubuncast_main sink_properties="' + self.cable._owner))
        self.assertFalse(self.cleanup('sink_name=ubuncast_main source_properties="' + self.cable._owner + '"'))

    def test_non_ascii_module_identifiers_are_refused(self):
        modules = []
        with patch.object(self.cable, "_pactl", return_value="٤١"), self.assertRaises(RuntimeError):
            self.cable._load(modules, "module-null-sink", "sink_name=ubuncast_main")
        self.assertEqual(modules, [])


class CableConsoleSecurityTests(unittest.TestCase):
    def setUp(self):
        self.console = console_fixtures.ConsoleTests()
        self.console.setUp()
        self.action = {"action": "audio_cable.enable", "args": {"value": True}}

    def test_audio_cable_action_requires_authentication_and_csrf(self):
        self.assertEqual(self.console.send("/api/action", "POST", self.action)[0], 401)
        self.assertEqual(self.console.actions, [])
        headers = self.console.login()
        self.console.actions.clear()
        for supplied in ({"Cookie": headers["Cookie"]}, {**headers, "X-CSRF-Token": "forged"}):
            self.assertEqual(self.console.send("/api/action", "POST", self.action, supplied)[0], 403)
        self.assertEqual(self.console.actions, [])

    def test_cross_origin_requests_cannot_enable_the_virtual_microphone(self):
        headers = self.console.login()
        self.console.actions.clear()
        headers["Origin"] = "https://untrusted.example"
        self.assertEqual(self.console.send("/api/action", "POST", self.action, headers)[0], 403)
        self.assertEqual(self.console.actions, [])

    def test_authorized_control_works_and_revocation_blocks_subsequent_changes(self):
        headers = self.console.login()
        self.console.actions.clear()
        self.assertEqual(self.console.send("/api/action", "POST", self.action, headers)[0], 200)
        self.assertEqual(self.console.actions, [("audio_cable.enable", {"value": True})])
        self.assertEqual(self.console.send("/api/logout", "POST", {}, headers)[0], 200)
        self.console.actions.clear()
        self.assertEqual(self.console.send("/api/action", "POST", self.action, headers)[0], 401)
        self.assertEqual(self.console.actions, [])


@unittest.skipUnless(os.name == "posix", "Linux audio control uses POSIX pipes")
class CableControlSecurityTests(unittest.TestCase):
    def control(self, script, *arguments, **options):
        return _run_control([sys.executable, "-c", script, *arguments], timeout=options.pop("timeout", 2), **options)

    def test_stdout_stderr_and_literal_arguments_are_preserved(self):
        value = "literal argument; no shell expansion"
        result = self.control("import sys; print(sys.argv[1]); print('diagnostic', file=sys.stderr)", value)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), value)
        self.assertEqual(result.stderr.strip(), "diagnostic")

    def test_child_cannot_read_the_applications_stdin(self):
        result = self.control("import sys; print(len(sys.stdin.buffer.read()))")
        self.assertEqual(result.stdout.strip(), "0")

    def test_stdout_and_stderr_floods_are_rejected_and_children_reaped(self):
        actual_start = subprocess.Popen
        for descriptor in (1, 2):
            children = []
            def start(*args, **kwargs):
                process = actual_start(*args, **kwargs)
                children.append(process)
                return process
            with self.subTest(descriptor=descriptor), patch("ubuncast.media.audio_cable.subprocess.Popen", side_effect=start):
                with self.assertRaisesRegex(RuntimeError, "safety limit"):
                    self.control(f"import os,time; os.write({descriptor}, b'x' * 100000); time.sleep(5)", output_limit=4096)
            self.assertTrue(children)
            self.assertTrue(all(child.poll() is not None for child in children))
            self.assertTrue(all(child.stdout.closed and child.stderr.closed for child in children))

    def test_output_budget_is_combined_across_both_pipes(self):
        with self.assertRaisesRegex(RuntimeError, "safety limit"):
            self.control("import os; os.write(1,b'x'*3000); os.write(2,b'y'*3000)", output_limit=4096)

    def test_unterminated_or_silent_commands_time_out_and_are_reaped(self):
        actual_start = subprocess.Popen
        for script in ("import time; time.sleep(5)", "import os,time; os.close(1); os.close(2); time.sleep(5)"):
            children = []
            def start(*args, **kwargs):
                child = actual_start(*args, **kwargs)
                children.append(child)
                return child
            started = time.monotonic()
            with self.subTest(script=script), patch("ubuncast.media.audio_cable.subprocess.Popen", side_effect=start):
                with self.assertRaises(subprocess.TimeoutExpired):
                    self.control(script, timeout=.15)
            self.assertLess(time.monotonic() - started, 2)
            self.assertTrue(all(child.poll() is not None for child in children))

    def test_malformed_utf8_is_decoded_without_crashing_the_worker(self):
        result = self.control("import os; os.write(1,b'\\xff'); os.write(2,b'\\xfe')")
        self.assertEqual(result.stdout, "\ufffd")
        self.assertEqual(result.stderr, "\ufffd")
