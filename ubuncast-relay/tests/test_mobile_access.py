from email.message import Message
import tempfile
import unittest

from relay.config import Config
from relay.mobile_access import check_address, client_address
from relay.security import hash_password


class MobileAccessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        values = self.config.snapshot()
        values["mobile"].update(enabled=True, password_hash=hash_password("mobile-publish-password"))
        self.config.save(values)
        self.settings = self.config.snapshot()["mobile"]

    def tearDown(self):
        self.temporary.cleanup()

    def test_default_accepts_lan_vpn_and_ipv6_but_rejects_public_sources(self):
        for value in ("192.168.1.5", "10.66.0.2", "100.64.1.2", "fd12::5", "::ffff:192.168.1.3", "::1"):
            with self.subTest(value=value):
                self.assertTrue(check_address(self.settings, value))
        for value in ("8.8.8.8", "2606:4700::1111", "0.0.0.0", "224.1.1.1", "not-an-ip"):
            with self.subTest(value=value), self.assertRaises(PermissionError):
                check_address(self.settings, value)

    def test_allowlist_public_mode_and_disabled_input_fail_closed(self):
        listed = dict(self.settings, network_mode="allowlist", allowed_networks="10.66.0.0/24\n8.8.8.8/32\nfd12::/64")
        for value in ("10.66.0.2", "8.8.8.8", "fd12::5"):
            self.assertTrue(check_address(listed, value))
        with self.assertRaises(PermissionError):
            check_address(listed, "10.67.0.2")
        public = dict(self.settings, network_mode="public")
        self.assertTrue(check_address(public, "8.8.8.8"))
        with self.assertRaises(PermissionError):
            check_address(public, "192.168.0.2")
        with self.assertRaises(PermissionError):
            check_address(dict(self.settings, enabled=False), "127.0.0.1")

    def test_untrusted_forwarding_and_missing_proxy_client_are_refused(self):
        headers = Message()
        headers["X-Forwarded-For"] = "192.168.1.2"
        with self.assertRaises(PermissionError):
            client_address(self.settings, "8.8.8.8", headers)
        trusted = dict(self.settings, trusted_proxies="127.0.0.1/32")
        self.assertEqual(client_address(trusted, "127.0.0.1", headers), "192.168.1.2")
        with self.assertRaises(PermissionError):
            client_address(trusted, "127.0.0.1", Message())
        headers["X-Forwarded-For"] = "10.66.0.3"
        with self.assertRaises(PermissionError):
            client_address(trusted, "127.0.0.1", headers)
        with self.assertRaises(PermissionError):
            client_address(self.settings, "192.168.1.2", Message(), public_url="https://relay.example.com")

    def test_rightmost_untrusted_hop_cannot_claim_to_be_on_the_lan(self):
        settings = dict(self.settings, trusted_proxies="127.0.0.1/32, 10.0.0.1/32")
        headers = Message()
        headers["X-Forwarded-For"] = "192.168.1.2, 8.8.8.8, 10.0.0.1"
        with self.assertRaises(PermissionError):
            client_address(settings, "127.0.0.1", headers)
        headers.replace_header("X-Forwarded-For", "10.66.0.2, 10.0.0.1")
        self.assertEqual(client_address(settings, "127.0.0.1", headers), "10.66.0.2")

    def test_configuration_requires_password_https_and_specific_proxy_trust(self):
        for changes in ({"password_hash": ""}, {"network_mode": "allowlist", "allowed_networks": ""},
                        {"trusted_proxies": "0.0.0.0/0"}, {"allowed_networks": "example.com"},
                        {"application": "live"}, {"idle_seconds": 1}, {"max_upload_mbps": 0}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                settings = self.config.snapshot()
                settings["mobile"].update(changes)
                self.config.save(settings)
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            self.config.patched({"server": {"public_url": "http://192.168.1.1:8788"}})
        public = self.config.public()["mobile"]
        self.assertEqual(public["stream_key"], "")
        self.assertEqual(public["password_hash"], "")
        self.assertTrue(public["password_hash_configured"])
