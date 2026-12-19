import json
import subprocess
import time
import unittest

from relay.rtmp import Connection, amf
from relay.security import hash_password
from tests.helpers import MemorySocket, until
from tests.test_recording import append_wire, media_tags
from tests.test_rtmp_media import FFMPEG, decode_playlist, flv_fixture, memory_publisher, memory_relay, packet


def enable(relay):
    settings = relay.config.snapshot()
    settings["mobile"].update(enabled=True, password_hash=hash_password("mobile-publish-password"),
                              height=240, fps=15, video_kbps=250)
    relay.config.save(settings)


def feed(sock, fixture, offset, marker):
    wire = b"".join(packet(kind, body, timestamp + offset, stream=1) for kind, timestamp, body in media_tags(fixture))
    append_wire(sock, wire, marker)


@unittest.skipUnless(FFMPEG, "FFmpeg / ffprobe are required")
class StackingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.video = flv_fixture()

    def test_mobile_preempts_only_when_ready_and_desktop_resumes_at_current_time(self):
        with memory_relay() as relay:
            enable(relay)
            mobile = relay.config.values["mobile"]
            with memory_publisher(relay, self.video) as (desktop_sock, desktop_connection):
                append_wire(desktop_sock, b"", b"desk")
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                desktop_source, first_job = desktop_connection.job, relay.job
                with memory_publisher(relay, key=mobile["stream_key"], app=mobile["application"]) as (mobile_sock, _):
                    until(lambda: relay.input_state()["mobile_pending"])
                    self.assertIs(relay.job, first_job, "A phone without media must not interrupt the desktop.")
                    feed(mobile_sock, self.video, 0, b"mobi")
                    until(lambda: relay.active_input.role == "mobile" and (relay.job.directory / "stream.m3u8").exists())
                    mobile_job = relay.job
                    self.assertTrue(relay.input_state()["desktop"])
                    self.assertIs(desktop_connection.job, desktop_source)
                    feed(desktop_sock, self.video, 20000, b"back")
                    self.assertIs(relay.job, mobile_job)
                    self.assertEqual(decode_playlist(mobile_job.directory / "stream.m3u8"), {"h264", "aac"})
                    with memory_publisher(relay, self.video, key=mobile["stream_key"], app=mobile["application"]) as (other, _):
                        until(lambda: b"already connected" in other.sent)
                        self.assertIs(relay.job, mobile_job)
                until(lambda: relay.input_state()["active"] == "desktop")
                self.assertIs(desktop_connection.job, desktop_source)
                self.assertNotEqual(relay.job.id, first_job.id)
                feed(desktop_sock, self.video, 40000, b"live")
                until(lambda: (relay.job.directory / "stream.m3u8").exists())
                self.assertEqual(decode_playlist(relay.job.directory / "stream.m3u8"), {"h264", "aac"})
                info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-of", "json",
                    str(relay.job.directory / "stream.m3u8")], capture_output=True, check=True, timeout=10).stdout)
                self.assertLess(float(info["format"]["start_time"]), 2, "Resume must reset the desktop's old timestamp.")
                self.assertEqual(len(relay.store.stats()["broadcasts"]), 3)

    def test_mobile_idle_timeout_returns_to_desktop_and_closes_mobile_slot(self):
        with memory_relay() as relay:
            enable(relay)
            mobile = relay.config.values["mobile"]
            with memory_publisher(relay, self.video):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                with memory_publisher(relay, self.video, key=mobile["stream_key"], app=mobile["application"]):
                    until(lambda: relay.input_state()["active"] == "mobile")
                    relay.inputs["mobile"].last_media = time.monotonic() - mobile["idle_seconds"] - 1
                    relay.maintain_once()
                    self.assertEqual(relay.input_state()["active"], "desktop")
                    self.assertFalse(relay.input_state()["mobile"])

    def test_direct_mobile_rtmp_checks_source_network_and_separate_key(self):
        with memory_relay() as relay:
            enable(relay)
            settings = relay.config.values
            connection = Connection(MemorySocket(), relay, address="8.8.8.8")
            connect = b"".join(amf(value) for value in ("connect", 1, {"app": settings["mobile"]["application"]}))
            with self.assertRaises(PermissionError):
                connection.invoke(connect)
            self.assertFalse(relay.inputs)
            connection = Connection(MemorySocket(), relay, address="10.66.0.2")
            connection.invoke(connect)
            self.assertEqual(connection.role, "mobile")
            self.assertFalse(connection.authenticate(settings["ingest"]["stream_key"]))
            self.assertTrue(connection.authenticate(settings["mobile"]["stream_key"]))

    def test_pending_mobile_cannot_override_a_later_desktop_when_priority_is_locked(self):
        with memory_relay() as relay:
            enable(relay)
            values = relay.config.snapshot()
            values["mobile"]["priority"] = False
            relay.config.save(values)
            pending = relay.begin("mobile")
            with memory_publisher(relay, self.video):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                for kind, timestamp, body in media_tags(self.video):
                    try:
                        from relay.inputs import tag
                        pending.write(tag(kind, timestamp, body))
                    except RuntimeError as exc:
                        self.assertIn("takeover is disabled", str(exc))
                        break
                else:
                    self.fail("A pending mobile input bypassed the priority lock.")
                self.assertEqual(relay.input_state()["active"], "desktop")
            relay.end(pending)

    def test_rtmp_publish_rechecks_a_changed_source_policy(self):
        with memory_relay() as relay:
            enable(relay)
            settings = relay.config.snapshot()
            connection = Connection(MemorySocket(), relay, address="10.66.0.2")
            connection.invoke(b"".join(amf(v) for v in ("connect", 1, {"app": settings["mobile"]["application"]})))
            settings["mobile"].update(network_mode="allowlist", allowed_networks="192.168.1.0/24")
            relay.config.save(settings)
            with self.assertRaises(PermissionError):
                connection.invoke(b"".join(amf(v) for v in ("publish", 2, None, settings["mobile"]["stream_key"], "live")))
            self.assertFalse(relay.inputs)
