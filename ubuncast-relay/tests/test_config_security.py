import json
from pathlib import Path
import tempfile
import unittest

from relay.config import Config, validate
from relay.security import Sessions, hash_password, verify_password
from relay.store import Store


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_atomic_validation_and_private_settings(self):
        self.config.save(self.config.snapshot())
        before = self.config.path.read_bytes()
        for changes in ({"ingest": {"port": True}}, {"transcode": {"segment_seconds": 0}},
                        {"ingest": {"stream_key": "short"}}, {"s3": {"prefix": "../bad"}},
                        {"server": {"public_url": "https://user:password@example.com"}},
                        {"server": {"viewer_origin": "https://watch.example.com/path"}},
                        {"s3": {"endpoint": "http://insecure.example.com"}}, {"viewer": {"unknown": "value"}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.config.save(self.config.patched(changes))
            self.assertEqual(self.config.path.read_bytes(), before)
        self.assertEqual(self.config.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.config.directory.stat().st_mode & 0o777, 0o700)

    def test_redaction_blank_secrets_and_multiline_welcome(self):
        values = self.config.snapshot()
        values["s3"].update(access_key="my-access-key", secret_key="my-private-key")
        values["viewer"]["description"] = "A live show.\nWelcome in."
        self.config.save(values)
        public = json.dumps(self.config.public())
        for secret in (values["ingest"]["stream_key"], "my-access-key", "my-private-key"):
            self.assertNotIn(secret, public)
            self.assertNotIn(secret, self.config.redact("failed " + secret))
        patched = self.config.patched({"s3": {"access_key": "", "secret_key": ""}})
        self.assertEqual(patched["s3"]["secret_key"], "my-private-key")
        self.assertEqual(Config(self.temporary.name).values["viewer"]["description"], values["viewer"]["description"])

    def test_retention_covers_window_and_mysql_never_required(self):
        values = self.config.snapshot()
        values["transcode"].update(segment_seconds=10, window_segments=30)
        with self.assertRaisesRegex(ValueError, "600"):
            validate(values)
        with self.assertRaisesRegex(ValueError, "migration"):
            self.config.patched({"database": {"engine": "mysql"}})
        store = Store(self.config.directory, self.config.values["database"])
        try:
            store.event("Receiver ready")
            store.visit("visit")
            store.visit("visit")
            store.visit("play")
            self.assertEqual(store.events("Receiver")[0]["message"], "Receiver ready")
            self.assertEqual(sorted(row["count"] for row in store.stats()["usage"]), [1, 2])
            self.assertFalse(store.events("does not exist"))
        finally:
            store.close()


class SecurityTests(unittest.TestCase):
    def test_passwords_and_expiring_sessions(self):
        password = "long-enough-test-password"
        encoded = hash_password(password)
        self.assertNotIn(password, encoded)
        self.assertNotEqual(hash_password(password), encoded)
        self.assertTrue(verify_password(password, encoded))
        self.assertFalse(verify_password("incorrect", encoded))
        sessions = Sessions()
        token, csrf = sessions.login(password, encoded, "test")
        self.assertEqual(sessions.get(token), csrf)
        sessions.items[token] = (csrf, 0)
        self.assertIsNone(sessions.get(token))
        sessions.revoke()

    def test_wrong_passwords_are_throttled(self):
        sessions, encoded = Sessions(), hash_password("long-enough-test-password")
        for _ in range(5):
            with self.assertRaises(PermissionError):
                sessions.login("wrong", encoded, "test")
        with self.assertRaisesRegex(PermissionError, "Too many"):
            sessions.login("long-enough-test-password", encoded, "test")
