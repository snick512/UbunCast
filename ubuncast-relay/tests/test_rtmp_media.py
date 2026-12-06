import contextlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest

from relay.config import Config
from relay.rtmp import Connection, MAX_MESSAGE, amf, decode_amf
from relay.runtime import Relay
from tests.helpers import FakeS3, MemorySocket, SOCKETS, finish, running_relay, sender, until


FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def packet(kind, body, timestamp=0, stream=0, channel=3, size=4096):
    extended = timestamp >= 0xffffff
    header = (bytes([channel]) + min(timestamp, 0xffffff).to_bytes(3, "big") + len(body).to_bytes(3, "big")
              + bytes([kind]) + stream.to_bytes(4, "little"))
    extra = timestamp.to_bytes(4, "big") if extended else b""
    result = bytearray(header + extra)
    for offset in range(0, len(body), size):
        if offset:
            result.extend(bytes([0xc0 | channel]) + extra)
        result.extend(body[offset:offset + size])
    return result


def publishing_bytes(config, flv=b"", *, key=None, app=None):
    ingest = config.values["ingest"]
    result = bytearray(b"\x03" + bytes(1536) + bytes(1536))
    result += packet(1, (4096).to_bytes(4, "big"), channel=2, size=128)
    commands = [("connect", 1, {"app": app or ingest["application"], "objectEncoding": 0}),
                ("releaseStream", 2, None, key or ingest["stream_key"]),
                ("FCPublish", 0, None, key or ingest["stream_key"]), ("createStream", 3, None),
                ("publish", 4, None, key or ingest["stream_key"], "live")]
    for values in commands:
        result += packet(20, b"".join(amf(value) for value in values), stream=1 if values[0] == "publish" else 0)
    offset = int.from_bytes(flv[5:9], "big") + 4 if flv else 0
    while flv and offset + 11 <= len(flv):
        kind = flv[offset]
        size = int.from_bytes(flv[offset + 1:offset + 4], "big")
        timestamp = int.from_bytes(flv[offset + 4:offset + 7], "big") | (flv[offset + 7] << 24)
        body = flv[offset + 11:offset + 11 + size]
        result += packet(kind, body, timestamp=timestamp, stream=1, channel={8:4, 9:6}.get(kind, 5))
        offset += 11 + size + 4
    return result


def flv_fixture(audio=False):
    args = ["ffmpeg", "-v", "error", "-nostdin"]
    if not audio:
        args += ["-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15"]
    args += ["-f", "lavfi", "-i", "sine=frequency=420:sample_rate=48000", "-t", "6"]
    if not audio:
        args += ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-g", "15"]
    args += ["-c:a", "aac", "-f", "flv", "pipe:1"]
    return subprocess.run(args, capture_output=True, check=True, timeout=15).stdout


@contextlib.contextmanager
def memory_relay(audio=False, s3=None):
    with tempfile.TemporaryDirectory() as directory:
        config = Config(directory)
        values = config.snapshot()
        values["transcode"].update(mode="audio" if audio else "video", height=180, fps=15, video_kbps=250,
            audio_kbps=64, segment_seconds=1, window_segments=4, retention_seconds=30, preset="ultrafast")
        if s3:
            values["s3"].update(s3.settings, enabled=True)
        config.save(values)
        relay = Relay(config)
        relay.receiver = object()  # A listening receiver, with the transport supplied in memory.
        try:
            yield relay
        finally:
            relay.receiver = None
            relay.close()


@contextlib.contextmanager
def memory_publisher(relay, flv=b"", **kwargs):
    sock = MemorySocket(publishing_bytes(relay.config, flv, **kwargs))
    connection = Connection(sock, relay)
    thread = threading.Thread(target=connection.run, daemon=True)
    thread.start()
    try:
        yield sock, connection
    finally:
        sock.close()
        thread.join(10)
        if thread.is_alive():
            raise AssertionError("RTMP receiver did not finish after disconnect.")


def decode_playlist(path):
    result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)], capture_output=True, timeout=10, check=True)
    return {item["codec_name"] for item in json.loads(result.stdout)["streams"]}


class ProtocolTests(unittest.TestCase):
    def test_amf_nested_values_and_limits(self):
        values = ["connect", 1, {"app": "live", "nested": {"enabled": True}}, None]
        self.assertEqual(decode_amf(b"".join(amf(value) for value in values)), values)
        for malformed in (b"\x02\xff\xffbad", b"\x03\0\0", b"\x11"):
            with self.assertRaises(ValueError):
                decode_amf(malformed)

    def test_extended_timestamps_chunk_continuations_and_compressed_headers(self):
        body = b"a" * 300
        # First absolute timestamp uses an extended timestamp on every continuation chunk.
        data = packet(9, body, timestamp=0x1000000, stream=1, size=128)
        # Type 1 changes length / type and advances by a delta, preserving stream ID.
        data += bytes([0x40 | 3]) + (20).to_bytes(3, "big") + (3).to_bytes(3, "big") + b"\x08abc"
        # Type 3 starts a new message with the same delta.
        data += bytes([0xc0 | 3]) + b"def"
        connection = Connection(MemorySocket(data), None)
        self.assertEqual(connection.message(), (9, 1, 0x1000000, body))
        self.assertEqual(connection.message(), (8, 1, 0x1000000 + 20, b"abc"))
        self.assertEqual(connection.message(), (8, 1, 0x1000000 + 40, b"def"))

    def test_oversized_rtmp_message_is_rejected_without_allocation(self):
        header = b"\x03\0\0\0" + (MAX_MESSAGE + 1).to_bytes(3, "big") + b"\x09\x01\0\0\0"
        connection = Connection(MemorySocket(header), None)
        with self.assertRaisesRegex(ValueError, "8 MB"):
            connection.message()

    def test_incorrect_application_or_key_never_starts_ffmpeg(self):
        with memory_relay() as relay:
            for kwargs in ({"key": "wrong-private-key"}, {"app": "unknown"}):
                with self.subTest(kwargs=kwargs), memory_publisher(relay, **kwargs) as (sock, connection):
                    until(lambda: b"Rejected" in sock.sent or b"BadName" in sock.sent)
                    self.assertIsNone(relay.job)
                    self.assertIsNone(connection.job)
            self.assertFalse(relay.store.stats()["broadcasts"])


@unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe are required")
class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.video = flv_fixture()
        cls.audio = flv_fixture(audio=True)

    def test_rtmp_to_live_fragmented_hls_and_reconnect(self):
        with memory_relay() as relay:
            previous = None
            for _ in range(2):
                with memory_publisher(relay, self.video) as (_, connection):
                    until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                    relay.maintain_once()
                    self.assertTrue(relay.public_status()["live"])
                    self.assertEqual(decode_playlist(relay.media / "live.m3u8"), {"h264", "aac"})
                    current = relay.job.id
                    self.assertNotEqual(current, previous)
                    previous = current
                    result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(relay.media / "live.m3u8"), "-t", "1", "-f", "null", "-"], capture_output=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr.decode())
                self.assertIsNone(relay.job)
                relay.maintain_once()
                self.assertFalse(json.loads((relay.media / "live.json").read_text())["live"])
            self.assertEqual(len(relay.store.stats()["broadcasts"]), 2)

    def test_audio_only_rtmp_has_decodable_aac_and_no_video(self):
        with memory_relay(audio=True) as relay:
            with memory_publisher(relay, self.audio):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                relay.maintain_once()
                self.assertEqual(decode_playlist(relay.media / "live.m3u8"), {"aac"})
                self.assertTrue(relay.viewer_config()["audio_only"])

    def test_audio_only_input_is_also_accepted_by_default_video_profile(self):
        with memory_relay() as relay:
            with memory_publisher(relay, self.audio):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                relay.maintain_once()
                self.assertEqual(decode_playlist(relay.media / "live.m3u8"), {"aac"})

    def test_second_publisher_cannot_replace_the_live_encoder(self):
        with memory_relay() as relay:
            with memory_publisher(relay, self.video):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                job = relay.job
                with memory_publisher(relay, self.video) as (sock, connection):
                    until(lambda: b"already connected" in sock.sent)
                    self.assertIsNone(connection.job)
                    self.assertIs(relay.job, job)
                    self.assertIsNone(job.process.poll())

    def test_actual_encoded_media_is_uploaded_and_bucket_status_stops(self):
        with FakeS3() as service, memory_relay(s3=service) as relay:
            with memory_publisher(relay, self.video):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                relay.maintain_once()
                self.assertEqual(relay.delivery_state, "live", relay.delivery_error)
                master = service.objects["/relay-tests/live/live.m3u8"].decode()
                self.assertIn(relay.job.id + "/stream.m3u8", master)
                self.assertTrue(json.loads(service.objects["/relay-tests/live/live.json"])["live"])
                config = relay.viewer_config(absolute=True)
                self.assertTrue(config["source_url"].startswith(service.settings["public_base_url"]))
                self.assertEqual(config["analytics_url"], "")
            relay.next_delivery = 0
            relay.maintain_once()
            self.assertFalse(json.loads(service.objects["/relay-tests/live/live.json"])["live"])
            self.assertEqual(service.auth_errors, [])


@unittest.skipUnless(FFMPEG and SOCKETS, "Real TCP publishing requires local socket permission and FFmpeg")
class NetworkTests(unittest.TestCase):
    def test_real_ffmpeg_publisher_and_wrong_key(self):
        with running_relay() as relay:
            bad = sender(relay, key="not-the-key", seconds=1)
            self.assertNotEqual(finish(bad)[0], 0)
            self.assertIsNone(relay.job)
            valid = sender(relay, seconds=7)
            try:
                until(lambda: relay.public_status()["live"])
                until(lambda: (relay.media / "live.m3u8").exists())
                self.assertEqual(decode_playlist(relay.media / "live.m3u8"), {"h264", "aac"})
                code, errors = finish(valid)
                self.assertEqual(code, 0, errors)
            finally:
                if valid.poll() is None:
                    valid.kill()
                    valid.communicate(timeout=3)
