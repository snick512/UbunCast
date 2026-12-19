import json
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from relay.config import Config
from relay.recording import Capture, MIB, Recordings
from relay.store import Store
from tests.helpers import until
from tests import test_http_viewer as http_fixtures
from tests.test_rtmp_media import FFMPEG, decode_playlist, flv_fixture, memory_publisher, memory_relay, packet


def configure(relay, **changes):
    settings = relay.config.snapshot()
    settings["recording"].update(min_free_mb=0, **changes)
    relay.config.save(settings)


def probe(path):
    result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                            capture_output=True, timeout=10, check=True)
    return json.loads(result.stdout)


def ready(relay, identity):
    row = until(lambda: (row if (row := relay.recordings.row(identity))["state"] not in {"recording", "finalizing"} else None))
    if row["state"] != "ready":
        raise AssertionError(row["error"])
    return row


def media_tags(flv):
    offset = int.from_bytes(flv[5:9], "big") + 4
    while offset + 11 <= len(flv):
        size = int.from_bytes(flv[offset + 1:offset + 4], "big")
        timestamp = int.from_bytes(flv[offset + 4:offset + 7], "big") | flv[offset + 7] << 24
        yield flv[offset], timestamp, flv[offset + 11:offset + 11 + size]
        offset += size + 15


def append_wire(sock, data, marker):
    with sock.condition:
        sock.data.extend(data + packet(4, b"\0\x06" + marker, channel=2))
        sock.condition.notify_all()
    until(lambda: b"\0\x07" + marker in sock.sent)


@unittest.skipUnless(FFMPEG, "FFmpeg and ffprobe are required")
class RecordingMediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.video, cls.audio = flv_fixture(), flv_fixture(audio=True)
        # Exercise two actual one-minute boundaries without waiting two minutes.
        cls.long_video = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
            "testsrc2=size=160x90:rate=10", "-f", "lavfi", "-i", "sine=sample_rate=48000", "-t", "125",
            "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-g", "10", "-bf", "2", "-c:a", "aac",
            "-f", "flv", "pipe:1"], capture_output=True, check=True, timeout=20).stdout

    def test_auto_records_mp4_parts_then_combines_full_source_and_removes_parts(self):
        with memory_relay(audio=True) as relay:
            configure(relay, mode="auto", segment_minutes=1)
            with memory_publisher(relay, self.long_video):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                identity = relay.recordings.current.row["id"]
                until(lambda: len(relay.recordings.parts(identity)) >= 3)
                self.assertEqual(decode_playlist(relay.job.directory / "stream.m3u8"), {"aac"})
                self.assertFalse((relay.recordings.path(identity) / relay.recordings.row(identity)["filename"]).exists())
            row = ready(relay, identity)
            path = relay.recordings.download(identity)
            details = probe(path)
            self.assertEqual({stream["codec_name"] for stream in details["streams"]}, {"h264", "aac"})
            self.assertGreater(float(details["format"]["duration"]), 124)
            self.assertLess(float(details["format"]["duration"]), 126)
            packets = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_packets", "-show_entries",
                "packet=stream_index,dts_time", "-of", "json", str(path)], capture_output=True,
                timeout=10, check=True).stdout)["packets"]
            for stream in details["streams"]:
                times = [float(item["dts_time"]) for item in packets if item["stream_index"] == stream["index"]]
                kind = 9 if stream["codec_type"] == "video" else 8
                expected = sum(k == kind and body[1] == 1 for k, _, body in media_tags(self.long_video))
                self.assertEqual(len(times), expected, "The combined download must keep every encoded packet.")
                deltas = [right - left for left, right in zip(times, times[1:])]
                self.assertGreater(min(deltas), 0)
                self.assertLess(max(deltas), .101 if kind == 9 else .024, "No extra gap at a part boundary.")
            result = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"], capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertFalse(relay.recordings.parts(identity))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(row["bytes"], path.stat().st_size)
            self.assertLess(path.read_bytes().find(b"moov"), path.read_bytes().find(b"mdat"))
            relay.cleanup_local()
            self.assertTrue(path.is_file())

    def test_manual_start_midstream_waits_for_keyframe_and_stop_keeps_live_encoder(self):
        with memory_relay() as relay:
            with memory_publisher(relay, self.video) as (sock, _):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                # The ping response proves all earlier media was consumed in order.
                append_wire(sock, b"", b"test")
                self.assertFalse(relay.recordings.state()["items"])
                relay.recordings.start()
                identity = relay.recordings.current.row["id"]
                wire = bytearray()
                for kind, timestamp, body in media_tags(self.video):
                    # Drop the initial keyframe; recording must wait for the next.
                    if kind == 9 and timestamp < 1000 and body[:2] == b"\x17\x01":
                        continue
                    wire.extend(packet(kind, body, timestamp + 10000, stream=1))
                append_wire(sock, wire, b"next")
                relay.recordings.stop()
                ready(relay, identity)
                details = probe(relay.recordings.download(identity))
                duration = float(details["format"]["duration"])
                self.assertGreater(duration, 4)
                self.assertLess(duration, 6)
                self.assertIsNone(relay.job.process.poll())
                first_video = next(stream for stream in details["streams"] if stream["codec_type"] == "video")
                self.assertLess(float(first_video["start_time"]), .2)

    def test_manual_audio_recording_from_video_source_ignores_cached_video_header(self):
        with memory_relay() as relay:
            configure(relay, tracks="audio")
            with memory_publisher(relay, self.video) as (sock, _):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                append_wire(sock, b"", b"test")
                relay.recordings.start()
                identity = relay.recordings.current.row["id"]
                wire = b"".join(packet(kind, body, timestamp + 10000, stream=1)
                                for kind, timestamp, body in media_tags(self.video))
                append_wire(sock, wire, b"next")
                relay.recordings.stop()
                ready(relay, identity)
                path = relay.recordings.download(identity)
                self.assertEqual(decode_playlist(path), {"aac"})
                self.assertGreater(float(probe(path)["format"]["duration"]), 5)
                self.assertIsNone(relay.job.process.poll())

    def test_audio_only_mp4_and_reconnections_have_independent_archives(self):
        with memory_relay() as relay:
            configure(relay, mode="auto", tracks="audio")
            identities = []
            for _ in range(2):
                with memory_publisher(relay, self.video):
                    until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                    identities.append(relay.recordings.current.row["id"])
                ready(relay, identities[-1])
                self.assertEqual(decode_playlist(relay.recordings.download(identities[-1])), {"aac"})
            self.assertNotEqual(*identities)

    def test_storage_failure_keeps_live_stream_and_saved_parts_can_be_recombined(self):
        with memory_relay() as relay:
            configure(relay, mode="auto")
            with memory_publisher(relay, self.video):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                identity = relay.recordings.current.row["id"]
                until(lambda: relay.recordings.parts(identity))
                with patch.object(relay.recordings, "check_space", side_effect=ValueError("Test storage reserve reached")):
                    until(lambda: relay.recordings.row(identity)["state"] == "interrupted")
                self.assertIsNone(relay.job.process.poll())
                self.assertTrue(relay.recordings.parts(identity))
                relay.recordings.retry(identity)
                ready(relay, identity)
                self.assertEqual(decode_playlist(relay.recordings.download(identity)), {"h264", "aac"})

    def test_restart_recovers_good_parts_and_reports_an_empty_trailing_part(self):
        with memory_relay() as relay:
            configure(relay, mode="auto")
            with memory_publisher(relay, self.video):
                until(lambda: relay.job and (relay.job.directory / "stream.m3u8").exists())
                identity = relay.recordings.current.row["id"]
            row = ready(relay, identity)
            relay.recordings.close()
            directory = relay.recordings.path(identity)
            (directory / row["filename"]).rename(directory / "part_000000.mp4")
            (directory / "part_000001.mp4").touch()
            relay.store.query("UPDATE recordings SET state='recording', ended=NULL WHERE id=?", (identity,))
            relay.recordings = Recordings(relay.config, relay.store, relay.event)
            self.assertEqual(relay.recordings.row(identity)["state"], "interrupted")
            relay.recordings.retry(identity)
            row = ready(relay, identity)
            self.assertIn("Incomplete MP4 parts", row["error"])
            self.assertEqual(decode_playlist(relay.recordings.download(identity)), {"h264", "aac"})


class RecordingStorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        self.store = Store(self.temporary.name, self.config.values["database"])
        self.recordings = Recordings(self.config, self.store, lambda *args: None)

    def tearDown(self):
        self.recordings.close()
        self.store.close()
        self.temporary.cleanup()

    def saved(self, identity="a" * 32, state="ready", size=32):
        directory = self.recordings.path(identity)
        directory.mkdir()
        name = identity + ".mp4"
        with (directory / name).open("wb") as handle:
            handle.truncate(size)
        self.store.query("INSERT INTO recordings VALUES (?, ?, ?, ?, ?, ?, 'source', ?, 1, '')",
            (identity, "b" * 32, name, time.time() - 500000, time.time() - 400000, state, size))
        return directory

    def test_defaults_validation_and_manual_controls_require_broadcaster(self):
        self.assertEqual(self.config.values["recording"]["mode"], "manual")
        with self.assertRaisesRegex(ValueError, "Connect a broadcaster"):
            self.recordings.start()
        self.config.save(self.config.patched({"recording": {"mode": "off"}}))
        self.recordings.connect("b" * 32)
        with self.assertRaisesRegex(ValueError, "Enable manual"):
            self.recordings.start()
        for name, value in (("segment_minutes", 0), ("segment_minutes", 241), ("max_total_mb", 0),
                            ("min_free_mb", -1), ("retention_days", -1), ("tracks", "bad"), ("mode", "bad")):
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                self.config.patched({"recording": {name: value}})

    def test_default_quota_preserves_files_and_opt_in_eviction_is_scoped(self):
        ready_dir = self.saved(size=33 * MIB)
        interrupted = self.saved("c" * 32, "interrupted")
        unrelated = self.recordings.directory / "other-files"
        unrelated.mkdir()
        settings = dict(self.config.values["recording"], max_total_mb=32, min_free_mb=0)
        with self.assertRaisesRegex(ValueError, "storage limit"):
            self.recordings.check_space(settings)
        self.assertTrue(ready_dir.exists())
        self.recordings.check_space(dict(settings, delete_oldest=True))
        self.assertFalse(ready_dir.exists())
        self.assertTrue(interrupted.exists())
        self.assertTrue(unrelated.exists())

    def test_age_retention_and_active_delete_protection(self):
        complete = self.saved()
        active = self.saved("d" * 32, "recording")
        interrupted = self.saved("e" * 32, "interrupted")
        self.recordings.cleanup()
        self.assertTrue(complete.exists())
        self.recordings.cleanup(dict(self.config.values["recording"], retention_days=1))
        self.assertFalse(complete.exists())
        self.assertTrue(active.exists())
        self.assertTrue(interrupted.exists())
        with self.assertRaisesRegex(ValueError, "Wait"):
            self.recordings.remove(active.name)

    def test_restart_marks_unfinished_recording_recoverable(self):
        directory = self.saved(state="recording")
        final = next(directory.iterdir())
        final.rename(directory / "part_000000.mp4")
        recovered = Recordings(self.config, self.store, lambda *args: None)
        try:
            row = recovered.row(directory.name)
            self.assertEqual(row["state"], "interrupted")
            self.assertTrue(recovered.parts(directory.name))
        finally:
            recovered.close()

    def test_slow_storage_queue_is_bounded_and_stops_only_recording(self):
        row = dict(id="a" * 32, session="b" * 32, filename="example.mp4")
        capture = Capture(self.recordings, row, self.config.values["recording"], {})
        capture.enqueue(bytes(16 * MIB))
        capture.enqueue(b"extra")
        self.assertTrue(capture.closing.is_set())
        self.assertEqual(capture.pending, 16 * MIB)
        self.assertIn("Live streaming continues", capture.error)


class RecordingHTTPTests(unittest.TestCase):
    setUp = http_fixtures.HTTPTests.setUp
    tearDown = http_fixtures.HTTPTests.tearDown
    call = http_fixtures.HTTPTests.call
    login = http_fixtures.HTTPTests.login
    def archive(self, state="ready"):
        identity = "f" * 32
        directory = self.relay.recordings.path(identity)
        directory.mkdir()
        (directory / "test.mp4").write_bytes(b"0123456789")
        self.relay.store.query("INSERT INTO recordings VALUES (?, ?, 'test.mp4', 1, 2, ?, 'source', 10, 1, '')",
                               (identity, "e" * 32, state))
        return identity, directory

    def test_recording_download_is_private_range_capable_and_never_public(self):
        identity, directory = self.archive()
        download = "/api/recordings/" + identity + "/download"
        self.assertEqual(self.call("GET", download)[0], 401)
        self.assertEqual(self.call("GET", "/recordings/" + identity + "/test.mp4")[0], 404)
        self.assertEqual(self.call("GET", "/media/" + identity + "/test.mp4")[0], 404)
        self.login()
        code, headers, body = self.call("GET", download, headers={"Range": "bytes=2-5"})
        self.assertEqual((code, body), (206, b"2345"))
        self.assertEqual(headers["Content-Type"], "video/mp4")
        self.assertIn('attachment; filename="test.mp4"', headers["Content-Disposition"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(self.call("HEAD", download)[2], b"")
        self.assertIn(identity.encode(), self.call("GET", "/api/recordings?q=test")[2])
        self.assertNotIn(identity.encode(), self.call("GET", "/api/recordings?q=missing")[2])

    def test_recording_actions_require_csrf_and_protect_live_files(self):
        identity, _ = self.archive(state="recording")
        self.login()
        for path in ("/api/recording/start", "/api/recording/stop", "/api/recordings/delete", "/api/recordings/combine"):
            self.assertEqual(self.call("POST", path, {"id": identity}, csrf=False)[0], 403)
        self.assertEqual(self.call("POST", "/api/recordings/delete", {"id": identity})[0], 400)
        self.assertEqual(self.call("GET", "/api/recordings/" + identity + "/download")[0], 400)
        self.assertEqual(self.call("POST", "/api/recording/start", {})[0], 400)

    def test_symlinks_and_path_traversal_cannot_expose_private_files(self):
        identity, directory = self.archive()
        (directory / "test.mp4").unlink()
        (directory / "test.mp4").symlink_to(self.config.path)
        self.login()
        self.assertEqual(self.call("GET", "/api/recordings/" + identity + "/download")[0], 404)
        for identity in ("../settings.json", "x" * 32, "a" * 31, None):
            self.assertEqual(self.call("POST", "/api/recordings/delete", {"id": identity})[0], 400)
