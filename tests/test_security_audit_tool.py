"""Check that the audit gate detects deliberately unsafe fixture code."""

import unittest

from tools.security_audit import inspect_source, private_path


class AuditGateTests(unittest.TestCase):
    def test_aliased_shell_execution_and_disabled_tls_are_detected(self):
        samples = (
            ("import subprocess as proc\nproc.run(['echo'], shell=True)", "shell-execution"),
            ("from subprocess import Popen as start\nstart('command', shell=enabled)", "shell-execution"),
            ("from pickle import loads as decode\ndecode(payload)", "unsafe-python-call"),
            ("import ssl\nssl._create_unverified_context()", "unsafe-python-call"),
            ("session.get(url, verify=False)", "tls-verification"),
            ("command = ['-tls_verify', '0']", "native-tls-verification"),
        )
        for source, rule in samples:
            with self.subTest(rule=rule):
                self.assertIn(rule, [item["rule"] for item in inspect_source("fixture.py", source)])

    def test_safe_argument_vector_and_static_code_are_accepted(self):
        self.assertEqual(inspect_source("fixture.py", "import subprocess\nsubprocess.run(['ffmpeg', '-version'], shell=False)"), [])
        self.assertEqual(inspect_source("fixture.py", "config = {'enabled': True}"), [])
        self.assertEqual(inspect_source("fixture.py", "not valid Python !!!")[0]["rule"], "python-syntax")

    def test_private_state_is_rejected_but_public_viewer_configuration_is_allowed(self):
        for name in (".env", "nested/.env.production", "ubuncast-relay/data/settings.json", "studio.sqlite3-wal", "my.pem", "config.json"):
            with self.subTest(path=name):
                self.assertTrue(private_path(name))
        self.assertFalse(private_path("ubuncast-relay/relay/viewer/viewer-config.json"))


if __name__ == "__main__":
    unittest.main()
