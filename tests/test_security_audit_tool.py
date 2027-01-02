"""Check that the audit gate detects deliberately unsafe fixture code."""

import unittest
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

from tools.security_audit import ROOT, bandit_check, dependency_check, installed_requirements, inspect_source, private_path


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
        for name in (".env", "nested/.env.production", ".aws/config", ".ssh/known_hosts", "ubuncast-relay/data/settings.json", "studio.sqlite3-wal", "my.pem", "config.json"):
            with self.subTest(path=name):
                self.assertTrue(private_path(name))
        self.assertFalse(private_path("ubuncast-relay/relay/viewer/viewer-config.json"))


class ExternalAuditEvidenceTests(unittest.TestCase):
    @staticmethod
    def bandit_run(report, stderr=""):
        def run(command, **kwargs):
            Path(command[command.index("--output")+1]).write_text(json.dumps(report))
            return subprocess.CompletedProcess(command, 0, "Working... progress is not JSON\n", stderr)
        return run

    def bandit_report(self, **changes):
        files = [p for directory in ("ubuncast", "ubuncast-relay/relay", "tools") for p in (ROOT / directory).rglob("*.py")]
        report = {"metrics": {str(p.relative_to(ROOT)): {"loc": 1} for p in files}, "results": [], "errors": []}
        report.update(changes)
        return report

    def test_zero_exit_with_scan_errors_or_missing_coverage_is_not_a_pass(self):
        for report in (self.bandit_report(errors=[{"reason": "scanner exception"}]),
                       self.bandit_report(metrics={"_totals": {"loc": 100}}), {},
                       self.bandit_report(results=[{"test_id": "fixture-finding"}])):
            with self.subTest(report_keys=list(report)), patch("tools.security_audit.subprocess.run",
                    side_effect=self.bandit_run(report)):
                self.assertEqual(bandit_check()["status"], "fail")

    def test_internal_plugin_error_is_rejected_even_without_json_errors(self):
        with patch("tools.security_audit.subprocess.run", side_effect=self.bandit_run(
                self.bandit_report(), "[tester]\tERROR\tinternal scanner exception\n")):
            self.assertEqual(bandit_check()["status"], "fail")

    def test_complete_bandit_json_can_pass_and_includes_tools(self):
        with patch("tools.security_audit.subprocess.run", side_effect=self.bandit_run(self.bandit_report())) as run:
            result = bandit_check()
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["files_analyzed"], result["files_expected"])
        self.assertIn("tools", run.call_args.args[0])

    @staticmethod
    def distribution(name, version="1.0", editable=False):
        return SimpleNamespace(metadata={"Name": name}, version=version,
                               read_text=lambda _: json.dumps({"dir_info": {"editable": editable}}))

    def test_only_known_first_party_applications_are_excluded(self):
        distributions = [self.distribution("ubuncast", editable=True), self.distribution("UbunCast_Relay", editable=True),
                         self.distribution("ubuncast", "0.0.2a0"), self.distribution("numpy", "2.0")]
        with patch("tools.security_audit.importlib.metadata.distributions", return_value=distributions):
            self.assertEqual(installed_requirements(), ({"numpy": "2.0"}, ["ubuncast", "ubuncast-relay"]))
        with patch("tools.security_audit.importlib.metadata.distributions", return_value=[self.distribution("other", editable=True)]):
            with self.assertRaises(ValueError):
                installed_requirements()

    def test_invalid_or_duplicate_distribution_metadata_is_rejected(self):
        for distributions in ([self.distribution("bad\npackage")], [self.distribution("numpy", "1\nother")],
                              [self.distribution("numpy"), self.distribution("NumPy")], []):
            with self.subTest(count=len(distributions)), patch(
                    "tools.security_audit.importlib.metadata.distributions", return_value=distributions):
                with self.assertRaises(ValueError):
                    installed_requirements()

    def test_pinned_inventory_is_audited_strictly_without_resolution_or_editable_skip(self):
        def run(command, **kwargs):
            path = Path(command[command.index("--requirement") + 1])
            self.assertEqual(path.read_text(), "numpy==2.0\n")
            self.assertIn("--strict", command)
            self.assertIn("--disable-pip", command)
            self.assertNotIn("--skip-editable", command)
            return subprocess.CompletedProcess(command, 0, json.dumps({"dependencies": [
                {"name": "numpy", "version": "2.0", "vulns": []}]}), "")
        with patch("tools.security_audit.installed_requirements", return_value=({"numpy": "2.0"}, ["ubuncast"])), \
                patch("tools.security_audit.subprocess.run", side_effect=run):
            self.assertEqual(dependency_check()["status"], "pass")

    def test_missing_skipped_vulnerable_or_malformed_advisories_fail_closed(self):
        cases = ({"dependencies": []}, {"dependencies": [{"name": "numpy", "skip_reason": "unavailable"}]},
                 {"dependencies": [{"name": "numpy", "version": "2.0", "vulns": [{"id": "fixture"}]}]}, {})
        for report in cases:
            with self.subTest(report=report), patch("tools.security_audit.installed_requirements", return_value=({"numpy": "2.0"}, [])), \
                    patch("tools.security_audit.subprocess.run", return_value=subprocess.CompletedProcess([], 0, json.dumps(report), "")):
                self.assertEqual(dependency_check()["status"], "fail")


if __name__ == "__main__":
    unittest.main()
