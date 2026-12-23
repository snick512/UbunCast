"""Caption publishing, bounded timing and real fMP4 timestamp checks."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from relay.audience_captions import AudienceCaptions, EMPTY, manifest, parse_playlist, pending_segments, probe_capture, recognize, vtt
from relay.config import Config, DEFAULTS, validate
from relay.s3 import Publisher, master_playlist
from relay.store import Store
from tests.helpers import FakeS3, until
from tests.test_mobile_stacking import enable
from tests.test_rtmp_media import FFMPEG, flv_fixture, memory_relay, memory_publisher

RAW = '''#EXTM3U
#EXT-X-VERSION:7
#EXT-X-TARGETDURATION:2
#EXT-X-MEDIA-SEQUENCE:7
#EXT-X-MAP:URI="init.mp4"
#EXTINF:2.0,
segment_000000007.m4s
#EXTINF:2.0,
segment_000000008.m4s
'''


class CaptionTests(unittest.TestCase):
    def test_validation_and_safe_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            settings = Config(d).snapshot()
            self.assertFalse(settings["audience_captions"]["enabled"])
            self.assertEqual(settings["audience_captions"]["source"], "mobile")
            self.assertFalse(settings["audience_captions"]["vad_filter"])
            settings["audience_captions"].pop("vad_filter")
            self.assertFalse(validate(settings)["audience_captions"]["vad_filter"])
            for key, value in [("delay_seconds", 16), ("speech_window", 0), ("device", "remote"),
                               ("model", "../bad"), ("language", "fr"), ("threads", True)]:
                settings = Config(d).snapshot()
                settings["audience_captions"][key] = value
                with self.subTest(key=key), self.assertRaises(ValueError):
                    validate(settings)

    def test_publication_deadline_and_immutable_cues(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "encoder.m3u8").write_text(RAW)
            (root / "init.mp4").write_bytes(b"init")
            target, segments = parse_playlist(RAW)
            for s in segments:
                (root / s.file).write_bytes(b"media")
            cap = AudienceCaptions(root, {**DEFAULTS["audience_captions"], "delay_seconds": 5, "speech_window": 2},
                                   DEFAULTS["transcode"], root, start_worker=False)
            self.assertFalse(cap.publish(10))
            self.assertFalse(cap.publish(14.99))
            self.assertFalse((root / "stream.m3u8").exists())
            text = vtt(14.0, [(0.5, 3.0, "<script> & hello -->")], 0, 2)
            (root / (segments[0].subtitle + ".draft")).write_text(text)
            self.assertTrue(cap.publish(15))
            self.assertIn("MPEGTS:1260000", text)
            self.assertIn("&lt;script&gt; &amp;", text)
            self.assertIn("00:00:03.000", text)  # a cross-boundary cue isn't clipped
            self.assertEqual((root / segments[0].subtitle).read_text(), text)
            self.assertEqual((root / segments[1].subtitle).read_text(), EMPTY)
            (root / (segments[1].subtitle + ".draft")).write_text("late")
            cap.publish(16)
            self.assertEqual((root / segments[1].subtitle).read_text(), EMPTY)
            self.assertIn("#EXT-X-MEDIA-SEQUENCE:7", (root / "captions.m3u8").read_text())
            self.assertIn("segment_000000008.vtt", (root / "captions.m3u8").read_text())
            self.assertIn("segment_000000008.m4s", (root / "stream.m3u8").read_text())
            self.assertEqual(cap.diagnostics(), {"with_cues": 1, "empty": 0, "missed_deadline": 1, "hold_seconds": 5})

    def test_delay_is_reserved_for_recognition_after_context(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "encoder.m3u8").write_text(RAW)
            (root / "init.mp4").write_bytes(b"init")
            _, segments = parse_playlist(RAW)
            for segment in segments:
                (root / segment.file).write_bytes(b"media")
            cap = AudienceCaptions(root, {**DEFAULTS["audience_captions"], "delay_seconds": 5, "speech_window": 4},
                                   DEFAULTS["transcode"], root, start_worker=False)
            self.assertFalse(cap.publish(10))
            self.assertFalse(cap.publish(15))  # old deadline missed this batch
            draft = root / (segments[0].subtitle + ".draft")
            draft.write_text(vtt(0, [(0.5, 1.5, "caption after context")], 0, 2))
            (root / (segments[1].subtitle + ".draft")).write_text(EMPTY)
            self.assertTrue(cap.publish(17))
            self.assertIn("caption after context", (root / segments[0].subtitle).read_text())
            self.assertEqual(cap.diagnostics(), {"with_cues": 1, "empty": 1, "missed_deadline": 0, "hold_seconds": 7})
            cap.publish(18)
            self.assertEqual(cap.diagnostics()["with_cues"], 1)

    def test_worker_ignores_finalized_fragments_after_slow_recognition(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _, segments = parse_playlist(RAW)
            self.assertEqual(pending_segments(root, segments, -1), segments)
            (root / segments[0].subtitle).write_text(EMPTY)
            self.assertEqual(pending_segments(root, segments, -1), segments[1:])
            (root / segments[1].subtitle).write_text(EMPTY)
            self.assertEqual(pending_segments(root, segments, -1), [])

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_quiet_pcm_is_conditioned_and_padded_whisper_cue_is_clipped(self):
        import subprocess
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy is optional")
        for silent in (False, True):
            with self.subTest(silent=silent), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                audio = "anullsrc=r=48000:cl=mono" if silent else "sine=frequency=440:sample_rate=48000,volume=0.1"
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", audio,
                                "-t", "4", "-c:a", "aac", "-f", "hls", "-hls_segment_type", "fmp4",
                                "-hls_time", "2", "-hls_list_size", "0", "-hls_segment_filename",
                                str(root / "segment_%09d.m4s"), str(root / "encoder.m3u8")],
                               capture_output=True, check=True, timeout=15)
                _, group = parse_playlist((root / "encoder.m3u8").read_text())
                class Model:
                    called = False
                    def transcribe(self, samples, **kwargs):
                        self.called = True
                        assert not kwargs["vad_filter"]
                        assert np.sqrt(np.mean(samples**2)) > .04
                        assert np.max(np.abs(samples)) <= .98
                        return iter([SimpleNamespace(start=.25, end=30., text="padded fixture"),
                                     SimpleNamespace(start=25., end=29., text="not in audio")]), None
                model, details = Model(), {}
                pts, cues = recognize(root, group, model, "en", details=details)
                if silent:
                    self.assertFalse(model.called)
                    self.assertEqual(cues, [])
                    self.assertEqual(details["stage"], "silent")
                else:
                    self.assertTrue(model.called)
                    self.assertEqual(len(cues), 1)
                    self.assertEqual(cues[0][2], "padded fixture")
                    self.assertGreater(cues[0][1], 3)
                    self.assertLess(cues[0][1], 4.2)
                    self.assertEqual(details["stage"], "recognized")
                    self.assertEqual(details["cues"], 1)
                    self.assertLess(details["audio_dbfs"], -35)
                    self.assertIn("padded fixture", vtt(pts, cues, 0, 2))

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_caption_probe_does_not_return_transcripts_or_download_models(self):
        import json
        try:
            import numpy
        except ImportError:
            self.skipTest("NumPy is optional")
        with memory_relay(audio=True) as relay:
            settings = relay.config.snapshot()
            settings["audience_captions"].update(enabled=True, source="all", speech_window=2, delay_seconds=0)
            relay.config.save(settings)
            with memory_publisher(relay, flv_fixture(audio=True)):
                until(lambda: relay.job and (relay.job.directory / "encoder.m3u8").exists())
                until(lambda: (relay.maintain_once() or relay.public_status()["live"]))
                class Model:
                    def __init__(self, *args, **kwargs):
                        assert kwargs["local_files_only"] is True
                    def transcribe(self, audio, **kwargs):
                        return iter([SimpleNamespace(start=.1,end=.5,text="private fixture text")]), None
                before = relay.config.path.read_bytes()
                result = probe_capture(relay.config.directory, model_factory=Model)
                self.assertEqual(result["cues"], 1)
                self.assertGreater(result["audio_seconds"], 0)
                self.assertNotIn("private fixture text", json.dumps(result))
                self.assertEqual(relay.config.path.read_bytes(), before)

    def test_master_and_bad_paths(self):
        self.assertNotIn("SUBTITLES", master_playlist("a" * 32))
        text = master_playlist("a" * 32, caption_language="en")
        self.assertIn('SUBTITLES="speech"', text)
        self.assertIn('LANGUAGE="en"', text)
        self.assertIn("captions.m3u8", text)
        relative = master_playlist("a"*32, caption_language="en", relative=True)
        self.assertIn('URI="captions.m3u8"', relative)
        self.assertNotIn("a"*32, relative)
        for name in ("../malicious.m4s", "https://evil.test/file.m4s"):
            with self.assertRaises(ValueError):
                parse_playlist(RAW.replace("segment_000000007.m4s", name))

    def test_s3_upload_order_and_mime(self):
        with FakeS3() as service, tempfile.TemporaryDirectory() as d:
            root = Path(d)
            session = root / ("a" * 32)
            session.mkdir()
            target, segments = parse_playlist(RAW)
            (session / "init.mp4").write_bytes(b"init")
            for s in segments:
                (session / s.file).write_bytes(b"media")
                (session / s.subtitle).write_text(EMPTY)
            (session / "captions.m3u8").write_text(manifest(target, segments, True))
            store = Store(root, DEFAULTS["database"])
            try:
                publisher = Publisher(service.settings, store)
                publisher.sync(session, manifest(target, segments), {"live": True}, "en")
                prefix = "/relay-tests/live/"
                paths = [path for method, path in service.operations if method == "PUT"]
                cue = prefix + session.name + "/" + segments[0].subtitle
                track = prefix + session.name + "/captions.m3u8"
                self.assertLess(paths.index(cue), paths.index(track))
                self.assertLess(paths.index(track), paths.index(prefix + "live.m3u8"))
                session_master = prefix + session.name + "/master.m3u8"
                self.assertLess(paths.index(track), paths.index(session_master))
                self.assertLess(paths.index(session_master), paths.index(prefix + "live.json"))
                self.assertIn('URI="captions.m3u8"', service.objects[session_master].decode())
                self.assertIn("text/vtt", service.metadata[cue]["Content-Type"])
                self.assertIn("captions.m3u8", service.objects[prefix + "live.m3u8"].decode())
                self.assertEqual(service.auth_errors, [])
            finally:
                store.close()

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_real_fragmented_audio_clock_and_live_publication(self):
        with memory_relay(audio=True) as relay:
            settings = relay.config.snapshot()
            settings["audience_captions"].update(enabled=True, source="all", delay_seconds=0, speech_window=2)
            relay.config.save(settings)
            with memory_publisher(relay, flv_fixture(audio=True)):
                until(lambda: relay.job and (relay.job.directory / "encoder.m3u8").exists())
                job = relay.job
                until(lambda: len(parse_playlist((job.directory / "encoder.m3u8").read_text())[1]) >= 2)
                until(lambda: (relay.maintain_once() or relay.public_status()["live"]))
                self.assertTrue(relay.public_status()["live"])
                self.assertTrue(relay.public_status()["captions"])
                self.assertIn("SUBTITLES", (relay.media / "live.m3u8").read_text())
                _, segments = parse_playlist((job.directory / "encoder.m3u8").read_text())
                self.assertTrue((job.directory / segments[0].subtitle).exists())
                # Fixture model is deliberately not speech recognition; verify real
                # FFmpeg audio and fMP4 timestamp mapping without model downloads.
                try:
                    import numpy
                except ImportError:
                    self.skipTest("NumPy is optional")
                class FakeModel:
                    def transcribe(self, audio, **kwargs):
                        assert len(audio) > 1000
                        return iter([SimpleNamespace(start=.1, end=.5, text="fixture")]), None
                earlier, _ = recognize(job.directory, segments[:1], FakeModel(), "en")
                later, cues = recognize(job.directory, segments[1:2], FakeModel(), "en")
                self.assertGreater(later, earlier)
                self.assertEqual(cues, [(.1, .5, "fixture")])

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_landscape_browser_hls_has_a_matching_captioned_session_master(self):
        from relay.mobile import Bridge
        from tests.test_mobile_browser_ingest import browser_fixture
        import json
        import subprocess
        try:
            import numpy
        except ImportError:
            self.skipTest("NumPy is optional")
        with tempfile.TemporaryDirectory() as d, memory_relay() as relay:
            Path(d, "faster_whisper.py").write_text(
                'from types import SimpleNamespace\n'
                'class WhisperModel:\n'
                ' def __init__(self, *args, **kwargs): pass\n'
                ' def transcribe(self, audio, **kwargs):\n'
                '  return iter([SimpleNamespace(start=.15,end=.85,text="landscape fixture")]), None\n')
            enable(relay)
            settings = relay.config.snapshot()
            settings["audience_captions"].update(enabled=True, source="mobile", speech_window=2, delay_seconds=3)
            relay.config.save(settings)
            env = d + os.pathsep + os.environ.get("PYTHONPATH", "")
            with patch.dict(os.environ, {"PYTHONPATH": env}):
                bridge = Bridge(relay, "video/mp4", False, lambda: None, orientation="landscape", video_height=480)
                try:
                    raw = browser_fixture(size="180x320")
                    for i in range(0,len(raw),32768):
                        bridge.offer(raw[i:i+32768])
                    until(lambda: relay.job and (relay.job.directory / "encoder.m3u8").exists())
                    job = relay.job
                    def published():
                        relay.maintain_once()
                        return (job.directory / "master.m3u8").exists() and any(
                            "landscape fixture" in path.read_text() for path in job.directory.glob("*.vtt"))
                    until(published, timeout=15)
                    status = json.loads((relay.media / "live.json").read_text())
                    self.assertEqual(status["session"],job.id)
                    self.assertEqual(status["video_orientation"],"landscape")
                    self.assertTrue(status["captions"])
                    worker = job.captions.diagnostics()["worker"]
                    self.assertGreater(worker["audio_seconds"], 0)
                    self.assertGreater(worker["cues"], 0)
                    self.assertEqual(status["manifest"],job.id+"/master.m3u8")
                    master=(job.directory/"master.m3u8").read_text()
                    self.assertIn('URI="captions.m3u8"',master)
                    _, segments = parse_playlist((job.directory / "stream.m3u8").read_text())
                    fragment = (job.directory/"init.mp4").read_bytes() + (job.directory/segments[0].file).read_bytes()
                    result=subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-show_streams","-of","json",
                        "-f","mp4","pipe:0"],input=fragment,capture_output=True,check=True,timeout=10)
                    video=json.loads(result.stdout)["streams"][0]
                    self.assertGreater(video["width"],video["height"])
                    self.assertEqual(video["display_aspect_ratio"],"16:9")
                finally:
                    bridge.close()

    @unittest.skipUnless(FFMPEG, "FFmpeg required")
    def test_worker_publishes_caption_for_mobile_video(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("NumPy is optional")
        with tempfile.TemporaryDirectory() as d, memory_relay() as relay:
            # Exercise the actual worker process and real mobile video pipeline
            # using deterministic inference rather than a model download.
            Path(d, "faster_whisper.py").write_text(
                'from types import SimpleNamespace\n'
                'class WhisperModel:\n'
                ' def __init__(self, *args, **kwargs): pass\n'
                ' def transcribe(self, audio, **kwargs):\n'
                '  return iter([SimpleNamespace(start=.15,end=.85,text="mobile fixture")]), None\n')
            enable(relay)
            settings = relay.config.snapshot()
            settings["audience_captions"].update(enabled=True, source="mobile", speech_window=2, delay_seconds=3)
            relay.config.save(settings)
            mobile = settings["mobile"]
            env = d + os.pathsep + os.environ.get("PYTHONPATH", "")
            with patch.dict(os.environ, {"PYTHONPATH": env}), memory_publisher(
                    relay, flv_fixture(), key=mobile["stream_key"], app=mobile["application"]):
                until(lambda: relay.job and (relay.job.directory / "encoder.m3u8").exists())
                job = relay.job
                self.assertEqual(relay.active_input.role, "mobile")
                self.assertIsNotNone(job.captions)
                def published():
                    relay.maintain_once()
                    return (job.directory / "captions.m3u8").exists() and any(
                        "mobile fixture" in path.read_text() for path in job.directory.glob("*.vtt"))
                until(published, timeout=12)
                self.assertTrue(relay.public_status()["captions"])
                self.assertIn("Auto-generated captions", (relay.media / "live.m3u8").read_text())


if __name__ == "__main__":
    unittest.main()
