"""Run the sync helper against disposable repositories, never the user checkout."""

from pathlib import Path
import shutil
import subprocess
import sys
import unittest


@unittest.skipUnless(shutil.which('git'),'Git required for isolated sync fixtures')
class GitHubSyncTests(unittest.TestCase):
    def test_backups_recovery_and_safe_failures_in_real_local_repositories(self):
        fixture=Path(__file__).parent/'fixtures/sync_ducking_integration.py'
        result=subprocess.run([sys.executable,str(fixture)],capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+'\n'+result.stderr)
        self.assertIn('All isolated synchronization scenarios passed.',result.stdout)


if __name__=='__main__':
    unittest.main()
