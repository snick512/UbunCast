"""Whisper backend choice, real multipart requests, bounded responses and privacy."""
import copy
from email.parser import BytesParser
from email.policy import default
import io
import json
from pathlib import Path
import queue
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
import wave

import numpy as np

from ubuncast.config import Config, DEFAULTS, source_defaults, validate
from ubuncast.media.caption_worker import create_model, recognize, run
from ubuncast.media.captions import CaptionManager
from ubuncast.security import redact
from ubuncast.whisper_api import WHISPER_DEFAULTS, MAX_RESPONSE, WhisperAPI, api_endpoint, NoRedirects


class WhisperAPITests(unittest.TestCase):
    def client(self, payload, **settings):
        client = WhisperAPI({**WHISPER_DEFAULTS, "backend": "server", "api_key": "private-test-token", **settings})
        client.opener = Mock()
        client.opener.open.return_value = io.BytesIO(json.dumps(payload).encode())
        return client

    def test_both_distributions_ship_the_same_independent_client(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual((root / "ubuncast/whisper_api.py").read_bytes(),
                         (root / "ubuncast-relay/relay/whisper_api.py").read_bytes())

    def test_multipart_model_bearer_language_and_real_wav(self):
        client = self.client({"language": "fr", "words": [{"start": .1, "end": .8, "word": "Bonjour"}]},
                             api_url="http://192.168.1.20:8000", api_model="my/custom-model", api_timeout=7)
        settings = {**source_defaults("captions")["caption"], "language": "auto"}
        words, language = recognize(client, np.full(16000, .25, np.float32), settings)
        self.assertEqual(words, [(.1, .8, "Bonjour")])
        self.assertEqual(language, "fr")
        request = client.opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://192.168.1.20:8000/v1/audio/transcriptions")
        self.assertEqual(request.get_header("Authorization"), "Bearer private-test-token")
        self.assertEqual(client.opener.open.call_args.kwargs["timeout"], 7)
        message = BytesParser(policy=default).parsebytes(b"Content-Type: " + request.get_header("Content-type").encode() + b"\r\n\r\n" + request.data)
        parts = {part.get_param("name", header="content-disposition"): part.get_payload(decode=True) for part in message.iter_parts()}
        self.assertEqual(parts["model"], b"my/custom-model")
        self.assertEqual(parts["response_format"], b"verbose_json")
        self.assertEqual(parts["timestamp_granularities[]"], b"word")
        self.assertNotIn("language", parts)
        self.assertNotIn(b"private-test-token", request.data)
        with wave.open(io.BytesIO(parts["file"]), "rb") as wav:
            self.assertEqual((wav.getnchannels(), wav.getframerate(), wav.getsampwidth(), wav.getnframes()), (1, 16000, 2, 16000))
            self.assertGreater(np.frombuffer(wav.readframes(16000), dtype="<i2").mean(), 8000)

    def test_segments_text_fallback_noise_invalid_timestamps_and_translation(self):
        for payload, expected in [
            ({"segments": [{"start": -.2, "end": 2, "text": " Bonjour "}]}, [(0., 1., "Bonjour")]),
            ({"text": "whole phrase"}, [(0., 1., "whole phrase")]),
            ({"segments": [{"start": 0, "end": 1, "text": "noise", "no_speech_prob": .9}]}, []),
            ({"words": [{"start": float("nan"), "end": 1, "word": "bad"}]}, []),
            ({"text": ""}, [])]:
            with self.subTest(payload=payload):
                client = self.client(payload)
                self.assertEqual(recognize(client, np.zeros(16000), source_defaults("captions")["caption"])[0], expected)
        client = self.client({"text": "English"}, api_key="", api_url="http://localhost:8000/custom/v1/audio/transcriptions")
        recognize(client, np.zeros(16000), {**source_defaults("captions")["caption"], "translate": True, "language": "fr"})
        request = client.opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://localhost:8000/custom/v1/audio/translations")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertNotIn(b'name="language"', request.data)
        self.assertNotIn(b'name="timestamp_granularities[]"', request.data)

    def test_network_and_server_errors_never_echo_credentials_or_response_bodies(self):
        for error, message in [
            (HTTPError("http://secret", 401, "private-test-token", {}, io.BytesIO(b"private-test-token")), "HTTP 401"),
            (HTTPError("http://secret", 307, "redirect", {}, io.BytesIO()), "HTTP 307"),
            (URLError("private-test-token"), "Cannot reach"), (TimeoutError("private-test-token"), "timed out")]:
            with self.subTest(message=message):
                client = self.client({})
                client.opener.open.side_effect = error
                with self.assertRaisesRegex(RuntimeError, message) as raised:
                    client.transcribe(np.zeros(16000))
                self.assertNotIn("private-test-token", str(raised.exception))
        self.assertIsNone(NoRedirects().redirect_request(None, None, 307, "", {}, "http://other"))

    def test_response_and_audio_bounds_and_bad_json(self):
        for body in (b"not json", b"[]", b"{}", b"x" * (MAX_RESPONSE + 1)):
            client = self.client({})
            client.opener.open.return_value = io.BytesIO(body)
            with self.subTest(size=len(body)), self.assertRaises(RuntimeError):
                client.transcribe(np.zeros(16000))
        client = self.client({"text": "speech"})
        for count in (0, 32 * 16000 + 1):
            with self.assertRaises(ValueError):
                client.transcribe(np.zeros(count))
        client.opener.open.assert_not_called()

    def test_origin_base_and_full_endpoint_urls(self):
        for base in ("http://localhost:8000", "http://localhost:8000/", "http://localhost:8000/v1/", "http://localhost:8000/v1/audio/transcriptions"):
            self.assertEqual(api_endpoint(base, "transcribe"), "http://localhost:8000/v1/audio/transcriptions")

    def test_settings_upgrade_private_save_validation_and_redaction(self):
        self.assertEqual(validate({})["whisper"], WHISPER_DEFAULTS)
        for changes in ({"backend": "other"}, {"api_timeout": True}, {"api_timeout": 1}, {"api_url": "file:///tmp/model"},
                        {"api_url": "http://user:pass@localhost/v1"}, {"api_url": "http://localhost:65536/v1"},
                        {"api_url": "http://localhost/v1?key=secret"}, {"api_url": ""}, {"api_key": "key\nheader"},
                        {"api_key": "秘密"}, {"api_model": " "}, {"local_model": "unknown"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate({"whisper": {**WHISPER_DEFAULTS, "backend": "server", **changes}})
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            values = config.snapshot()
            values["whisper"].update(backend="server", api_model="custom/server-model", api_key="private-test-token")
            config.save(values)
            self.assertEqual(Config(directory).values["whisper"], values["whisper"])
            self.assertEqual(config.path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("private-test-token", redact("failed: private-test-token", values))

    def test_server_worker_needs_no_local_whisper_and_selects_server_model(self):
        settings = {**source_defaults("captions")["caption"], "model_path": "/missing/local/model", "translate": True,
                    "whisper": {**WHISPER_DEFAULTS, "backend": "server", "api_model": "custom/server-model"}}
        with patch.dict("sys.modules", {"faster_whisper": None}):
            self.assertIsInstance(create_model(settings, "/unused/cache"), WhisperAPI)
            requests, results = queue.Queue(), queue.Queue()
            requests.put((0, 3., np.zeros(16000)))
            requests.put(None)
            with patch.object(WhisperAPI, "transcribe", return_value=(iter([SimpleNamespace(start=.1, end=.5, text="server speech", words=[], no_speech_prob=0, avg_logprob=0)]), SimpleNamespace(language="fr"))):
                run(settings, "/unused/cache", requests, results)
            self.assertEqual(results.get_nowait(), ("ready", None))
            self.assertEqual(results.get_nowait(), ("result", (0, 3., 1., [(.1, .5, "server speech")], "fr")))
        fake = SimpleNamespace(WhisperModel=Mock())
        settings["whisper"] = {**WHISPER_DEFAULTS, "local_model": "small"}
        with patch.dict("sys.modules", {"faster_whisper": fake}):
            create_model(settings, "/unused/cache")
        self.assertEqual(fake.WhisperModel.call_args.args[0], "small")

    def test_backend_and_model_changes_restart_recognition_but_appearance_does_not(self):
        class Source:
            def __init__(self, source, directory, events, origin, whisper):
                self.settings = copy.deepcopy(source["settings"]["caption"])
                self.whisper = copy.deepcopy(whisper)
                self.stopped = False
                self.thread = SimpleNamespace(is_alive=lambda: False)
            def stop(self): self.stopped = True
        definition = {"id": "caption", "kind": "captions", "visible": True, "settings": source_defaults("captions")}
        manager = CaptionManager("/unused")
        options = copy.deepcopy(WHISPER_DEFAULTS)
        with patch("ubuncast.media.captions.CaptionSource", Source):
            manager.reconcile([definition], True, 0, options)
            initial = manager.sources["caption"]
            definition["settings"]["caption"]["position"] = "top"
            manager.reconcile([definition], True, 0, options)
            self.assertIs(manager.sources["caption"], initial)
            for changes in ({"backend": "server"}, {"api_model": "another-model"}, {"api_key": "rotated"}, {"backend": "local", "local_model": "small"}):
                previous = manager.sources["caption"]
                options.update(changes)
                manager.reconcile([definition], True, 0, options)
                self.assertTrue(previous.stopped)
                self.assertIsNot(manager.sources["caption"], previous)
