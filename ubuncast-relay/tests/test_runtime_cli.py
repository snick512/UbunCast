import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib import request

from relay.config import Config
from relay.http import WebServer
from relay.runtime import Relay
from tests.helpers import FakeS3, PASSWORD, SOCKETS
from tests.test_rtmp_media import flv_fixture, memory_publisher, memory_relay, until


PROJECT = Path(__file__).parents[1]


class CLITests(unittest.TestCase):
    def test_separate_setup_and_viewer_export(self):
        with tempfile.TemporaryDirectory() as directory:
            setup = subprocess.run([sys.executable, "-m", "relay", "init", "--data-dir", directory, "--password-stdin"],
                                   input=PASSWORD + "\n", capture_output=True, text=True, cwd=PROJECT, timeout=10)
            self.assertEqual(setup.returncode, 0, setup.stderr)
            self.assertNotIn(PASSWORD, setup.stdout + setup.stderr)
            saved = Config(directory)
            self.assertTrue(saved.values["security"]["password_hash"])
            output = Path(directory) / "viewer.zip"
            export = subprocess.run([sys.executable, "-m", "relay", "export-viewer", "--data-dir", directory,
                                     "--output", str(output)], capture_output=True, text=True, cwd=PROJECT, timeout=10)
            self.assertEqual(export.returncode, 0, export.stderr)
            self.assertTrue(output.is_file())

    def test_serve_refuses_uninitialized_administrator(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, "-m", "relay", "serve", "--data-dir", directory],
                                    capture_output=True, text=True, cwd=PROJECT, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Set an administrator password first", result.stderr)


class RetentionTests(unittest.TestCase):
    def test_old_session_cleanup_never_deletes_unrelated_paths(self):
        with memory_relay() as relay:
            old = relay.media / ("e" * 32)
            unrelated = relay.media / "keep-this-folder"
            old.mkdir()
            unrelated.mkdir()
            fragment = old / "segment_000000001.m4s"
            fragment.write_bytes(b"old")
            os.utime(fragment, (time.time() - 500, time.time() - 500))
            relay.cleanup_local()
            self.assertFalse(old.exists())
            self.assertTrue(unrelated.exists())

    def test_bucket_outage_does_not_stop_local_encoding_or_grow_pending_queue(self):
        with FakeS3() as service, memory_relay(s3=service) as relay:
            service.fail_suffix = ".m4s"
            with memory_publisher(relay, flv_fixture()):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                relay.maintain_once()
                self.assertEqual(relay.delivery_state, "error")
                self.assertTrue(relay.public_status()["live"])
                self.assertTrue((relay.media / "live.m3u8").exists())
                self.assertIsNone(relay.job.process.poll())
                self.assertGreater(relay.next_delivery, time.monotonic())
                service.fail_suffix = None
                relay.next_delivery = 0
                relay.maintain_once()
                self.assertEqual(relay.delivery_state, "live", relay.delivery_error)


@unittest.skipUnless(SOCKETS, "Real HTTP serving requires local socket permission")
class HTTPNetworkTests(unittest.TestCase):
    def test_real_http_listener_and_login(self):
        with memory_relay() as relay:
            values = relay.config.snapshot()
            from relay.security import hash_password
            values["security"]["password_hash"] = hash_password(PASSWORD)
            relay.config.save(values)
            server = WebServer(("127.0.0.1", 0), relay)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                with request.urlopen(base + "/health", timeout=3) as response:
                    self.assertTrue(json.load(response)["ok"])
                req = request.Request(base + "/api/login", data=json.dumps({"password": PASSWORD}).encode(),
                    headers={"Content-Type": "application/json", "Origin": base})
                with request.urlopen(req, timeout=3) as response:
                    self.assertTrue(json.load(response)["csrf"])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(3)
