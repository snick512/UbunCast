from datetime import datetime, timezone
import hashlib
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib import request

from relay.config import DEFAULTS
from relay.s3 import Publisher, S3, S3Error, references, signed_headers
from relay.store import Store
from tests.helpers import FakeS3


PLAYLIST = '#EXTM3U\n#EXT-X-VERSION:7\n#EXT-X-MAP:URI="init.mp4"\n#EXTINF:1.0,\nsegment_000000001.m4s\n'


class S3Tests(unittest.TestCase):
    def test_signature_is_deterministic_and_signs_tokens(self):
        settings = {"access_key": "test", "secret_key": "secret", "region": "test-1", "session_token": "temporary-token"}
        when = datetime(2026, 12, 5, tzinfo=timezone.utc)
        first = signed_headers("PUT", "https://example.com/bucket/a%20b.m4s", b"test", settings, now=when)
        self.assertEqual(first, signed_headers("PUT", "https://example.com/bucket/a%20b.m4s", b"test", settings, now=when))
        self.assertEqual(first["x-amz-content-sha256"], hashlib.sha256(b"test").hexdigest())
        self.assertIn("x-amz-security-token", first["authorization"])
        self.assertNotEqual(first["authorization"], signed_headers("PUT", "https://example.com/bucket/ab.m4s", b"test", settings, now=when)["authorization"])

    def test_real_http_signing_scoped_test_and_cors(self):
        with FakeS3() as service:
            client = S3(service.settings)
            client.put("live/a b+ç.m4s", b"fragment", "video/iso.segment")
            self.assertEqual(service.objects["/relay-tests/live/a b+ç.m4s"], b"fragment")
            client.test()
            self.assertFalse(any("connection-test-" in key for key in service.objects))
            client.cors("https://watch.example.com")
            self.assertIn(b"https://watch.example.com", service.objects["/relay-tests/"])
            self.assertEqual(service.auth_errors, [])
            invalid = S3({**service.settings, "secret_key": "wrong"})
            with self.assertRaisesRegex(S3Error, "403"):
                invalid.put("live/wrong.txt", b"no", "text/plain")

    def test_segments_commit_before_manifests_and_failures_retry(self):
        with FakeS3() as service, tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / ("a" * 32)
            directory.mkdir()
            (directory / "init.mp4").write_bytes(b"init")
            (directory / "segment_000000001.m4s").write_bytes(b"fragment")
            store = Store(root, DEFAULTS["database"])
            try:
                publisher = Publisher(service.settings, store)
                status = {"live": True, "updated_at": time.time()}
                service.fail_suffix = ".m4s"
                with self.assertRaises(S3Error):
                    publisher.sync(directory, PLAYLIST, status)
                self.assertFalse(any(path.endswith(".m3u8") for _, path in service.operations))
                service.fail_suffix = None
                publisher.sync(directory, PLAYLIST, status)
                successes = [path for operation, path in service.operations if operation == "PUT"]
                self.assertLess(successes.index(f"/relay-tests/live/{directory.name}/segment_000000001.m4s"), successes.index(f"/relay-tests/live/{directory.name}/stream.m3u8"))
                self.assertLess(successes.index(f"/relay-tests/live/{directory.name}/stream.m3u8"), successes.index("/relay-tests/live/live.m3u8"))
                self.assertLess(successes.index("/relay-tests/live/live.m3u8"), successes.index("/relay-tests/live/live.json"))
                self.assertIn("no-store", service.metadata["/relay-tests/live/live.m3u8"]["Cache-Control"])
                self.assertEqual(service.metadata[f"/relay-tests/live/{directory.name}/segment_000000001.m4s"]["Content-Type"], "video/iso.segment")
                before = len(service.operations)
                publisher.sync(directory, PLAYLIST, status)
                self.assertEqual(len(service.operations), before)
            finally:
                store.close()

    def test_cleanup_keeps_active_fragments_and_is_scoped_to_destination(self):
        with FakeS3() as service, tempfile.TemporaryDirectory() as temporary:
            store = Store(temporary, DEFAULTS["database"])
            try:
                publisher = Publisher(service.settings, store)
                old = "live/" + "a" * 32 + "/segment_000000001.m4s"
                current = "live/" + "b" * 32 + "/segment_000000002.m4s"
                foreign = "live/" + "c" * 32 + "/segment_000000001.m4s"
                for key, target in ((old, publisher.target), (current, publisher.target), (foreign, "other-bucket")):
                    store.uploaded(key, 4, target)
                store.query("UPDATE uploads SET at=?", (time.time() - 500,))
                publisher.protected.add(current)
                publisher.cleanup()
                self.assertEqual([path for method, path in service.operations if method == "DELETE"], ["/relay-tests/" + old])
                self.assertTrue(store.has_upload(current, publisher.target))
                self.assertTrue(store.has_upload(foreign, "other-bucket"))
            finally:
                store.close()

    def test_manifest_never_accepts_remote_or_parent_references(self):
        for path in ("../escape.m4s", "https://bad.example/test.m4s", "segment_1.m4s?token=x"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                references(PLAYLIST.replace("segment_000000001.m4s", path))
