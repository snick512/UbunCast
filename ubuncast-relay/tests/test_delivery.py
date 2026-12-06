"""Delivery selection and migration after removing the retired provider."""

import copy
import json
import tempfile
import unittest

from relay.config import Config, DEFAULTS, atomic_write
from relay.delivery import active_provider, bucket_settings


class DeliveryTests(unittest.TestCase):
    def test_local_and_s3_are_the_only_available_providers(self):
        values = copy.deepcopy(DEFAULTS)
        self.assertEqual(active_provider(values), "local")
        self.assertIsNone(bucket_settings(values))
        values["s3"]["enabled"] = True
        self.assertEqual(active_provider(values), "s3")
        profile = bucket_settings(values)
        self.assertEqual(profile["provider"], "s3")
        profile["secret_key"] = "different"
        self.assertEqual(values["s3"]["secret_key"], "")
        with self.assertRaises(ValueError):
            bucket_settings(values, "r2")

    def test_upgrade_removes_inactive_retired_keys_and_preserves_s3(self):
        with tempfile.TemporaryDirectory() as directory:
            original = Config(directory)
            values = original.snapshot()
            values["s3"].update(enabled=True, endpoint="https://s3.example.com", bucket="old-bucket",
                                access_key="saved-access", secret_key="saved-secret", public_base_url="https://media.example.com")
            expected = copy.deepcopy(values)
            values["r2"] = {"enabled": False, "access_key_id": "retired-access", "secret_access_key": "retired-secret"}
            atomic_write(original.path, json.dumps(values))
            migrated = Config(directory)
            self.assertEqual(migrated.snapshot(), expected)
            self.assertEqual(json.loads(migrated.path.read_text()), expected)
            self.assertNotIn("r2", migrated.public())
            self.assertNotIn("retired-secret", migrated.path.read_text())
            self.assertEqual(migrated.path.stat().st_mode & 0o777, 0o600)

    def test_removing_an_active_profile_does_not_activate_another_bucket(self):
        with tempfile.TemporaryDirectory() as directory:
            original = Config(directory)
            values = original.snapshot()
            values["s3"].update(enabled=True, endpoint="https://s3.example.com", bucket="saved-bucket",
                                access_key="saved-access", secret_key="saved-secret", public_base_url="https://media.example.com")
            values["r2"] = {"enabled": True, "account_id": "invalid-old-value", "secret_access_key": "retired-secret"}
            atomic_write(original.path, json.dumps(values))
            migrated = Config(directory)
            self.assertEqual(active_provider(migrated.values), "local")
            self.assertFalse(migrated.values["s3"]["enabled"])
            self.assertEqual(migrated.values["s3"]["secret_key"], "saved-secret")
            self.assertNotIn("r2", migrated.snapshot())
            self.assertNotIn("retired-secret", migrated.path.read_text())

    def test_new_settings_cannot_reenable_the_removed_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            with self.assertRaisesRegex(ValueError, "Invalid settings section"):
                config.patched({"r2": {"enabled": True}})
