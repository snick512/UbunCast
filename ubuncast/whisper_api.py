"""Small OpenAI-compatible Whisper client, also shipped with the standalone relay.

Keep relay/whisper_api.py identical. No SDK, local model or NumPy is required.
"""

from array import array
import io
from http.client import HTTPException
import json
import math
import secrets
import socket
import sys
from types import SimpleNamespace as Item
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import wave


LOCAL_MODELS = ("tiny.en", "base.en", "small.en", "tiny", "base", "small", "medium", "large-v3", "turbo")
WHISPER_DEFAULTS = {"backend": "local", "local_model": "", "api_url": "http://127.0.0.1:8000/v1",
                    "api_key": "", "api_model": "whisper-1", "api_timeout": 10}
MAX_RESPONSE = 1024 * 1024
MAX_SAMPLES = 32 * 16000


def validate_whisper(options):
    if not isinstance(options, dict):
        raise ValueError("Whisper settings must be an object.")
    for key, default in WHISPER_DEFAULTS.items():
        value = options.get(key)
        if type(value) is not type(default):
            raise ValueError(f"Invalid Whisper {key}.")
        if isinstance(value, str) and (len(value) > 4096 or any(ord(c) < 32 or ord(c) == 127 for c in value)):
            raise ValueError(f"Invalid Whisper {key}.")
    if options["backend"] not in {"local", "server"}:
        raise ValueError("Choose local Whisper or a Whisper API server.")
    if options["local_model"] not in ("", *LOCAL_MODELS):
        raise ValueError("Choose a supported local Whisper model.")
    if not 2 <= options["api_timeout"] <= 120:
        raise ValueError("Whisper API timeout must be between 2 and 120 seconds.")
    if any(not 32 <= ord(c) <= 126 for c in options["api_key"]):
        raise ValueError("Whisper API key must contain printable ASCII characters.")
    if options["api_url"]:
        try:
            url = urlsplit(options["api_url"])
            port = url.port
            valid = (url.scheme in {"http", "https"} and url.hostname and url.username is None
                     and url.password is None and not url.query and not url.fragment
                     and not any(c.isspace() for c in options["api_url"])
                     and "\\" not in options["api_url"] and (port is None or 1 <= port <= 65535))
            options["api_url"].encode("ascii")
        except (ValueError, UnicodeError):
            valid = False
        if not valid:
            raise ValueError("Use a complete Whisper HTTP(S) URL without credentials, query or fragment.")
    if options["backend"] == "server" and not (options["api_url"] and options["api_model"].strip()):
        raise ValueError("Set the Whisper server URL and its model name.")


def api_endpoint(base_url, task):
    base = base_url.rstrip("/")
    for suffix in ("/audio/transcriptions", "/audio/translations"):
        if base.endswith(suffix):
            base = base[:-len(suffix)]
            break
    if not urlsplit(base).path:
        base += "/v1"
    return base + ("/audio/translations" if task == "translate" else "/audio/transcriptions")


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        # Never forward speech or bearer credentials to another destination.
        return None


class WhisperAPI:
    """Expose the transcribe interface used by both existing caption workers."""
    def __init__(self, options):
        self.options = {**WHISPER_DEFAULTS, **options}
        validate_whisper(self.options)
        # Local/LAN requests must not accidentally traverse an environment proxy.
        self.opener = build_opener(ProxyHandler({}), NoRedirects())

    def transcribe(self, audio, *, language=None, task="transcribe", word_timestamps=False, **unused):
        if not 0 < len(audio) <= MAX_SAMPLES:
            raise ValueError("Whisper API speech windows must be at most 32 seconds.")
        pcm = array("h", (int(max(-1.0, min(1.0, float(v))) * 32767) if math.isfinite(v) else 0 for v in audio))
        if sys.byteorder != "little":
            pcm.byteswap()
        with io.BytesIO() as buffer:
            with wave.open(buffer, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(pcm.tobytes())
            data = buffer.getvalue()
        fields = [("model", self.options["api_model"]), ("response_format", "verbose_json"), ("temperature", "0")]
        if task != "translate":
            if language and language != "auto":
                fields.append(("language", language))
            fields.append(("timestamp_granularities[]", "word" if word_timestamps else "segment"))
        boundary = "ubuncast-" + secrets.token_hex(16)
        parts = []
        for name, value in fields:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts.extend((f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="speech.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(),
                      data, f"\r\n--{boundary}--\r\n".encode()))
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}", "Accept": "application/json"}
        if self.options["api_key"]:
            headers["Authorization"] = "Bearer " + self.options["api_key"]
        request = Request(api_endpoint(self.options["api_url"], task), data=b"".join(parts), headers=headers, method="POST")
        try:
            with self.opener.open(request, timeout=self.options["api_timeout"]) as response:
                body = response.read(MAX_RESPONSE + 1)
        except HTTPError as exc:
            code = exc.code
            exc.close()
            hint = {401: "Check the API key.", 403: "Check the API key and server permissions.",
                    404: "Check the API URL and model name.", 400: "Check the model and verbose_json support.",
                    422: "Check the model and verbose_json support.", 429: "The server is busy or rate limited."}.get(code, "Check the Whisper server.")
            raise RuntimeError(f"Whisper API returned HTTP {code}. {hint}") from None
        except (TimeoutError, socket.timeout):
            raise RuntimeError("Whisper API timed out. Check the server or increase the timeout in Settings.") from None
        except (URLError, OSError, ValueError, HTTPException):
            raise RuntimeError("Cannot reach the Whisper API. Check the URL, connection and TLS certificate.") from None
        if len(body) > MAX_RESPONSE:
            raise RuntimeError("Whisper API response exceeded the size limit.")
        try:
            payload = json.loads(body)
            segments = self._segments(payload, len(audio) / 16000, word_timestamps)
        except (ValueError, TypeError, KeyError, RecursionError):
            raise RuntimeError("Whisper API returned invalid transcription JSON. Use a server supporting verbose_json.") from None
        detected = payload.get("language") or language or "auto"
        return iter(segments), Item(language=str(detected)[:80])

    @staticmethod
    def _segments(payload, duration, word_timestamps):
        if not isinstance(payload, dict) or not any(key in payload for key in ("text", "words", "segments")):
            raise ValueError("Invalid transcript")

        def span(value, field):
            if not isinstance(value, dict) or not isinstance(value.get(field), str):
                return None
            a, b = value.get("start"), value.get("end")
            if (type(a) not in (int, float) or type(b) not in (int, float)
                    or not math.isfinite(a) or not math.isfinite(b) or b <= a):
                return None
            a, b = max(0.0, a), min(duration, b)
            text = " ".join(value[field].replace("\x00", "").split())[:4000]
            return Item(start=a, end=b, word=text, text=text) if text and a < b else None

        words = payload.get("words")
        if word_timestamps and isinstance(words, list) and words:
            words = [item for raw in words[:500] if (item := span(raw, "word"))]
            return [Item(start=min(w.start for w in words), end=max(w.end for w in words),
                         words=words, text=" ".join(w.word for w in words), no_speech_prob=0, avg_logprob=0)] if words else []
        raw_segments = payload.get("segments")
        if isinstance(raw_segments, list) and raw_segments:
            result = []
            for raw in raw_segments[:500]:
                item = span(raw, "text")
                if item is None:
                    continue
                probability, score = raw.get("no_speech_prob", 0), raw.get("avg_logprob", 0)
                if (type(probability) not in (int, float) or type(score) not in (int, float)
                        or not math.isfinite(probability) or not math.isfinite(score) or probability > .6 or score < -1):
                    continue
                item.no_speech_prob, item.avg_logprob, item.words = probability, score, []
                if word_timestamps and isinstance(raw.get("words"), list):
                    item.words = [w for value in raw["words"][:500] if (w := span(value, "word"))]
                result.append(item)
            return result
        text = payload.get("text", "")
        if not isinstance(text, str):
            raise ValueError("Invalid transcript text")
        text = " ".join(text.replace("\x00", "").split())[:4000]
        return [Item(start=0.0, end=duration, text=text, words=[], no_speech_prob=0, avg_logprob=0)] if text else []
