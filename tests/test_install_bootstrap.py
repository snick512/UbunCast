"""Execute installers against a fake venv to enforce secure bootstrap ordering."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT=Path(__file__).parents[1]
FAKE_PYTHON='''#!/usr/bin/python3
import json,os,sys
from pathlib import Path
args=sys.argv[1:]
with open(os.environ['UBUNCAST_INSTALL_FIXTURE_LOG'],'a') as log:
 log.write(json.dumps(args)+'\\n')
if args[:3]==['-m','pip','install'] and 'requirements-bootstrap.txt' in args:
 if os.environ.get('UBUNCAST_INSTALL_FIXTURE_FAIL'):
  sys.exit(27)
 if not all(flag in args for flag in ['--require-hashes','--only-binary=:all:','--no-deps','--upgrade']):
  sys.exit(28)
 Path('bootstrap-done').touch()
elif args[:3]==['-m','pip','install'] and not Path('bootstrap-done').exists():
 sys.exit(29)
'''


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'Installer media prerequisites required')
class InstallerBootstrapTests(unittest.TestCase):
    def run_installer(self, relay=False, fail=False):
        with tempfile.TemporaryDirectory(prefix='ubuncast installer ') as directory:
            root=Path(directory)
            source=ROOT/'ubuncast-relay' if relay else ROOT
            shutil.copyfile(source/'install.sh',root/'install.sh')
            shutil.copyfile(source/'requirements-bootstrap.txt',root/'requirements-bootstrap.txt')
            python=root/'.venv/bin/python'
            python.parent.mkdir(parents=True)
            python.write_text(FAKE_PYTHON)
            python.chmod(0o700)
            settings=root/'data/settings.json'
            settings.parent.mkdir()
            settings.write_text('{"fixture":"keep"}')
            log=root/'invocations.jsonl'
            options=['--mysql','--captions']+(['--no-vendor'] if relay else [])
            result=subprocess.run(['bash',str(root/'install.sh'),*options],cwd=root,
                env={**os.environ,'UBUNCAST_INSTALL_FIXTURE_LOG':str(log),'UBUNCAST_INSTALL_FIXTURE_FAIL':'1' if fail else ''},
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=10)
            calls=[json.loads(line) for line in log.read_text().splitlines()]
            self.assertEqual(settings.read_text(),'{"fixture":"keep"}')
            if fail:
                self.assertEqual(result.returncode,27)
                self.assertEqual(len(calls),1)
            else:
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertIn('requirements-bootstrap.txt',calls[0])
                self.assertEqual(calls[1],['-m','pip','install','-e','.[mysql,captions]'])

    def test_desktop_bootstraps_before_installing_selected_extras(self):
        self.run_installer()

    def test_relay_bootstraps_before_installing_and_keeps_settings(self):
        self.run_installer(relay=True)

    def test_bootstrap_failure_stops_both_installers_before_package_changes(self):
        for relay in (False,True):
            with self.subTest(relay=relay):
                self.run_installer(relay=relay,fail=True)

    def test_standalone_bootstrap_manifest_is_identical_and_hash_pinned(self):
        data=(ROOT/'requirements-bootstrap.txt').read_text()
        self.assertEqual(data,(ROOT/'ubuncast-relay/requirements-bootstrap.txt').read_text())
        lines=[line for line in data.splitlines() if line and not line.startswith('#')]
        self.assertEqual(len(lines),1)
        self.assertRegex(lines[0],r'^pip==[0-9.]+ --hash=sha256:[a-f0-9]{64}$')


if __name__=='__main__':
    unittest.main()
