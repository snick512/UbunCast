"""Secure stream profiles must not rely on native TLS verification defaults."""

import copy
import unittest

from ubuncast.config import DEFAULTS
from ubuncast.media.output import build_output_command


class OutputTransportTests(unittest.TestCase):
    def setUp(self):
        self.config = copy.deepcopy(DEFAULTS)

    def assert_verified(self, command, host):
        self.assertEqual(command.count("-tls_verify"), 1)
        self.assertEqual(command.count("-verifyhost"), 1)
        self.assertEqual(command[command.index("-tls_verify") + 1], "1")
        self.assertEqual(command[command.index("-verifyhost") + 1], host)
        self.assertLess(command.index("-tls_verify"), len(command) - 1)
        self.assertLess(command.index("-verifyhost"), len(command) - 1)
        self.assertGreater(command.index("-tls_verify"), max(i for i, item in enumerate(command) if item == "-i"))

    def test_rtmps_requires_peer_verification_and_the_destination_hostname(self):
        self.config["rtmp"].update(url="rtmps://broadcast.example:443/live", key="test-key")
        command = build_output_command("rtmp", self.config, 7)
        self.assert_verified(command, "broadcast.example")
        self.assertEqual(command[-1], "rtmps://broadcast.example:443/live/test-key")

    def test_tls_icecast_requires_peer_verification_and_the_destination_hostname(self):
        self.config["icecast"].update(host="radio.example", tls=True, password="test-password")
        command = build_output_command("icecast", self.config, 7)
        self.assert_verified(command, "radio.example")
        self.assertEqual(command[command.index("-tls") + 1], "1")

    def test_plain_protocols_remain_explicitly_plain(self):
        self.config["rtmp"]["url"] = "rtmp://127.0.0.1/live"
        self.config["icecast"].update(host="127.0.0.1", tls=False)
        for kind in ("rtmp", "icecast"):
            with self.subTest(kind=kind):
                self.assertNotIn("-tls_verify", build_output_command(kind, self.config, 7))

    def test_plain_recordings_do_not_inherit_network_tls_flags(self):
        self.config["rtmp"]["url"] = "rtmps://broadcast.example/live"
        self.config["icecast"]["tls"] = True
        command = build_output_command("record", self.config, 7, destination="fixture.flac")
        self.assertNotIn("-tls_verify", command)
        self.assertEqual(command[-1], "fixture.flac")


if __name__ == "__main__":
    unittest.main()
