import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from relay.config import Config, DEFAULTS, atomic_write, validate
from relay.delivery import active_provider, bucket_settings, r2_endpoint
from relay.http import viewer_archive
from relay.s3 import S3
from tests.helpers import FakeS3, until
from tests.test_rtmp_media import FFMPEG, flv_fixture, memory_publisher, memory_relay


R2_PROFILE = {**DEFAULTS["r2"], "enabled": True, "account_id": "0123456789abcdef0123456789abcdef",
              "bucket": "broadcast-r2", "access_key_id": "r2-access-id", "secret_access_key": "r2-secret-key",
              "public_url": "https://media.example.com"}


class R2ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def values(self):
        result = self.config.snapshot()
        result["r2"] = copy.deepcopy(R2_PROFILE)
        return result

    def test_existing_s3_settings_load_without_changing_the_destination(self):
        legacy = self.config.snapshot()
        legacy.pop("r2")
        legacy["s3"].update(enabled=True, endpoint="https://s3.example.com", bucket="existing-bucket",
                            access_key="existing-access", secret_key="existing-secret", public_base_url="https://old.example.com")
        atomic_write(self.config.path, json.dumps(legacy))
        upgraded = Config(self.temporary.name).snapshot()
        self.assertEqual(upgraded["s3"], legacy["s3"])
        self.assertFalse(upgraded["r2"]["enabled"])
        self.assertEqual(active_provider(upgraded), "s3")
        self.assertEqual(bucket_settings(upgraded)["endpoint"], "https://s3.example.com")

    def test_cloudflare_fields_set_endpoint_region_and_acl_automatically(self):
        values = validate(self.values())
        for jurisdiction in ("default", "eu", "us", "fedramp"):
            with self.subTest(jurisdiction=jurisdiction):
                values["r2"]["jurisdiction"] = jurisdiction
                normalized = bucket_settings(values)
                suffix = "" if jurisdiction == "default" else "." + jurisdiction
                self.assertEqual(normalized["endpoint"], f"https://{R2_PROFILE['account_id']}{suffix}.r2.cloudflarestorage.com")
                self.assertEqual(normalized["region"], "auto")
                self.assertEqual(normalized["addressing"], "path")
                self.assertFalse(normalized["public_read"])
                self.assertEqual(normalized["access_key"], R2_PROFILE["access_key_id"])
                self.assertEqual(normalized["secret_key"], R2_PROFILE["secret_access_key"])

    def test_r2_rejects_upload_endpoint_as_public_url_and_wrong_cloudflare_fields(self):
        invalid = {"account_id": ("short", "https://account.r2.cloudflarestorage.com"),
                   "bucket": ("bad.bucket", "UPPERCASE", "-bad", "a"),
                   "jurisdiction": ("us-east-1",),
                   "public_url": (r2_endpoint(R2_PROFILE["account_id"]), "http://media.example.com", "https://media.example.com/folder"),
                   "prefix": ("../escape", "x" * 257), "secret_access_key": ("",)}
        for key, candidates in invalid.items():
            for value in candidates:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    values = self.values()
                    values["r2"][key] = value
                    validate(values)
        values = self.values()
        values["r2"]["public_url"] = "https://pub-example.r2.dev"
        self.assertEqual(validate(values)["r2"]["public_url"], "https://pub-example.r2.dev")

    def test_only_one_provider_can_send_and_inactive_retention_does_not_block_it(self):
        values = self.values()
        values["s3"].update(enabled=True, endpoint="https://s3.example.com", bucket="example-bucket",
                            access_key="other-access", secret_key="other-secret", public_base_url="https://old.example.com")
        with self.assertRaisesRegex(ValueError, "one active delivery"):
            validate(values)
        values["s3"]["enabled"] = False
        values["transcode"].update(segment_seconds=10, window_segments=10, retention_seconds=250)
        values["r2"]["retention_seconds"] = 250
        self.assertEqual(active_provider(validate(values)), "r2")
        values["r2"]["enabled"] = False
        self.assertIsNone(bucket_settings(validate(values)))

    def test_r2_credentials_are_private_and_blank_fields_keep_saved_values(self):
        self.config.save(self.values())
        public = self.config.public()
        self.assertTrue(public["r2"]["access_key_id_configured"])
        self.assertEqual(public["r2"]["access_key_id"], "")
        self.assertEqual(public["r2"]["secret_access_key"], "")
        changed = self.config.patched({"r2": {"access_key_id": "", "secret_access_key": ""}})
        self.assertEqual(changed["r2"]["secret_access_key"], R2_PROFILE["secret_access_key"])
        for secret in (R2_PROFILE["access_key_id"], R2_PROFILE["secret_access_key"]):
            self.assertNotIn(secret, json.dumps(public))
            self.assertNotIn(secret, self.config.redact("An error containing " + secret))


class R2TransportTests(unittest.TestCase):
    def test_r2_signs_for_auto_and_uploads_without_s3_acl_headers(self):
        settings = copy.deepcopy(DEFAULTS)
        settings["r2"] = copy.deepcopy(R2_PROFILE)
        normalized = bucket_settings(settings)
        with FakeS3(network=False) as service:
            service.settings.update(normalized)
            with patch.object(service, "open", wraps=service.open) as wire:
                client = S3(normalized)
                client.put("ubuncast-live/fragment.m4s", b"media", "video/iso.segment")
                client.test()
                client.cors("https://watch.example.com")
            for call in wire.call_args_list:
                req = call.args[0]
                headers = {key.lower(): value for key, value in req.header_items()}
                self.assertIn("/auto/s3/aws4_request", headers["authorization"])
                self.assertNotIn("x-amz-acl", headers)
                self.assertTrue(req.full_url.startswith(normalized["endpoint"] + "/broadcast-r2/"))
            self.assertEqual(service.auth_errors, [])
            self.assertIn("/broadcast-r2/ubuncast-live/fragment.m4s", service.objects)
            self.assertIn(b"https://watch.example.com", service.objects["/broadcast-r2/"])


@unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe are required")
class R2MediaTests(unittest.TestCase):
    def test_encoder_delivery_and_export_use_selected_r2_profile(self):
        with FakeS3(network=False) as service, memory_relay() as relay:
            values = relay.config.snapshot()
            values["r2"] = copy.deepcopy(R2_PROFILE)
            relay.config.save(values)
            service.settings.update(bucket_settings(values))
            with memory_publisher(relay, flv_fixture()):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                relay.maintain_once()
                self.assertEqual(relay.delivery_state, "live", relay.delivery_error)
                self.assertEqual(relay.state()["delivery_provider"], "r2")
                self.assertIn("/broadcast-r2/ubuncast-live/live.m3u8", service.objects)
                with zipfile.ZipFile(io.BytesIO(viewer_archive(relay))) as archive:
                    config = json.loads(archive.read("viewer-config.json"))
                    self.assertEqual(config["source_url"], "https://media.example.com/ubuncast-live/live.m3u8")
                    self.assertEqual(config["status_url"], "https://media.example.com/ubuncast-live/live.json")
                    self.assertEqual(config["analytics_url"], "")
                    for name in archive.namelist():
                        body = archive.read(name)
                        self.assertNotIn(R2_PROFILE["access_key_id"].encode(), body)
                        self.assertNotIn(R2_PROFILE["secret_access_key"].encode(), body)
                        self.assertNotIn(b"r2.cloudflarestorage.com", body)
