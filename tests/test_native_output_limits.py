"""Native metadata replies and diagnostic lines have byte budgets before capture."""

import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ubuncast.config import DEFAULTS
from ubuncast.media.pad_timing import probe_pad_media
from ubuncast.media.sources import Decoder
from ubuncast.process import OutputLimitError, bounded_lines, run_bounded


@unittest.skipUnless(os.name == 'posix', 'Linux native commands use POSIX pipes')
class NativeOutputLimitTests(unittest.TestCase):
    def test_binary_text_cwd_stdin_and_checked_exit_status(self):
        with tempfile.TemporaryDirectory() as directory:
            result=run_bounded([sys.executable,'-c','import os,sys; print(os.getcwd()); print(len(sys.stdin.buffer.read())); print("diagnostic",file=sys.stderr)'],
                               cwd=directory,timeout=2,text=True,check=True)
            self.assertEqual(result.stdout.splitlines(),[directory,'0'])
            self.assertEqual(result.stderr.strip(),'diagnostic')
        with self.assertRaises(subprocess.CalledProcessError) as error:
            run_bounded([sys.executable,'-c','import sys; print("bounded"); sys.exit(4)'],timeout=2,check=True)
        self.assertEqual(error.exception.returncode,4)
        self.assertEqual(error.exception.stdout,b'bounded\n')

    def test_both_pipes_share_one_budget_and_overflow_reaps_the_child(self):
        children=[]
        actual=subprocess.Popen
        def start(*args,**kwargs):
            child=actual(*args,**kwargs);children.append(child);return child
        with patch('ubuncast.process.subprocess.Popen',side_effect=start),self.assertRaises(OutputLimitError):
            run_bounded([sys.executable,'-c','import os,time; os.write(1,b"x"*3000); os.write(2,b"y"*3000); time.sleep(5)'],
                        timeout=2,output_limit=4096)
        self.assertTrue(children)
        for child in children:
            self.assertIsNotNone(child.poll())
            self.assertTrue(child.stdout.closed and child.stderr.closed)

    def test_invalid_budgets_never_start_a_process(self):
        for options in ({'timeout':0},{'timeout':float('nan')},{'timeout':1,'output_limit':False},{'timeout':1,'output_limit':-1}):
            with self.subTest(options=options),patch('ubuncast.process.subprocess.Popen') as start,self.assertRaises(ValueError):
                run_bounded(['unused-fixture'],**options)
            start.assert_not_called()

    def test_metadata_probe_uses_the_bounded_reader(self):
        with patch('ubuncast.media.pad_timing.run_bounded',side_effect=OutputLimitError('fixture byte budget')) as run:
            with self.assertRaises(OutputLimitError):
                probe_pad_media('fixture.wav',DEFAULTS)
        self.assertEqual(run.call_args.kwargs['timeout'],5)

    def test_decoder_long_diagnostic_lines_are_split_before_retention(self):
        decoder=Decoder([],960*2*4,audio=True)
        decoder.process=SimpleNamespace(stderr=io.BytesIO(b'x'*200000+b'\n'))
        decoder._errors()
        self.assertTrue(decoder.errors)
        self.assertLessEqual(max(map(len,decoder.errors)),4096)
        self.assertLessEqual(len(decoder.errors),8)
        self.assertNotIn('xxxx',decoder.error)

    def test_oversized_lines_do_not_expose_a_secret_split_at_the_read_boundary(self):
        line=b'prefix-'+b'x'*4080+b'fixture-credential-that-must-not-be-retained'+b'\nnext line\n'
        result=list(bounded_lines(io.BytesIO(line)))
        self.assertEqual(result,[b'[oversized native diagnostic omitted]\n',b'next line\n'])
        self.assertEqual(list(bounded_lines(io.BytesIO(b'x'*4096))),[b'x'*4096])

    def test_standalone_relay_keeps_the_same_process_boundary(self):
        root=Path(__file__).parents[1]
        self.assertEqual((root/'ubuncast/process.py').read_bytes(),(root/'ubuncast-relay/relay/process.py').read_bytes())


if __name__=='__main__':
    unittest.main()
