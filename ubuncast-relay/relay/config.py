"""Private, atomic administrator settings, independent of UbunCast."""

import copy
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
from urllib.parse import quote, quote_plus, urlsplit

from .whisper_api import WHISPER_DEFAULTS, validate_whisper

DEFAULTS = {
    "server": {"host": "127.0.0.1", "port": 8788, "public_url": "http://127.0.0.1:8788", "viewer_origin": ""},
    "ingest": {"enabled": True, "host": "0.0.0.0", "port": 1935, "application": "live", "stream_key": "",
               "advertised_host": "YOUR-SERVER", "idle_timeout": 30},
    "transcode": {"mode": "video", "height": 720, "fps": 30, "video_kbps": 2500, "audio_kbps": 128,
                  "preset": "veryfast", "threads": 2, "segment_seconds": 2, "window_segments": 8,
                  "retention_seconds": 120, "max_cache_mb": 512},
    "audience_captions": {"enabled": False, "source": "mobile", "model": "base.en", "language": "en",
                          "device": "cpu", "threads": 2, "speech_window": 4, "delay_seconds": 5,
                          "download_model": False, "vad_filter": False},
    "whisper": copy.deepcopy(WHISPER_DEFAULTS),
    "recording": {"mode": "manual", "tracks": "source", "segment_minutes": 15, "max_total_mb": 10240,
                  "min_free_mb": 256, "retention_days": 0, "delete_oldest": False},
    "mobile": {"enabled": False, "application": "mobile", "stream_key": "", "password_hash": "",
               "network_mode": "private", "allowed_networks": "", "trusted_proxies": "",
               "desktop_recording_key": "", "priority": True, "idle_seconds": 15, "max_minutes": 120, "max_upload_mbps": 8,
               "height": 720, "fps": 24, "video_kbps": 1400, "audio_kbps": 96},
    "s3": {"enabled": False, "endpoint": "", "region": "us-east-1", "bucket": "", "prefix": "ubuncast-live",
           "access_key": "", "secret_key": "", "session_token": "", "public_base_url": "",
           "addressing": "path", "public_read": False, "delete_expired": True, "retention_seconds": 120},
    "viewer": {"title": "Live on UbunCast", "description": "Welcome to the broadcast.", "theme": "dark",
               "accent": "pink", "analytics": False},
    "database": {"engine": "sqlite", "host": "127.0.0.1", "port": 3306, "name": "ubuncast_relay",
                 "user": "", "password": ""},
    "security": {"password_hash": ""},
}
SECRETS = {("ingest", "stream_key"), ("s3", "access_key"), ("s3", "secret_key"),
           ("s3", "session_token"), ("database", "password"), ("security", "password_hash"),
           ("mobile", "stream_key"), ("mobile", "password_hash"), ("mobile", "desktop_recording_key"), ("whisper", "api_key")}


def atomic_write(path, content, private=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".relay-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content.encode() if isinstance(content, str) else content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600 if private else 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def web_url(value, name, optional=False, origin=False):
    if optional and not value:
        return
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or any(c.isspace() for c in value)):
        raise ValueError(f"{name}: enter a complete HTTP(S) URL without credentials, query or fragment.")
    if origin and parsed.path not in {"", "/"}:
        raise ValueError(f"{name}: use just the origin, such as https://watch.example.com.")


def validate(values):
    result = copy.deepcopy(DEFAULTS)
    if not isinstance(values, dict):
        raise ValueError("Settings must be a JSON object.")
    for section, fields in values.items():
        if section not in result or not isinstance(fields, dict):
            raise ValueError(f"Unknown settings section: {section}")
        for key, value in fields.items():
            if key not in result[section] or type(value) is not type(result[section][key]):
                raise ValueError(f"Invalid setting: {section}.{key}")
            if isinstance(value, str) and (len(value) > 4096 or any(ord(c) < 32 and not
                    (section == "viewer" and key == "description" and c in "\r\n\t" or
                     section == "mobile" and key in {"allowed_networks", "trusted_proxies"} and c in "\r\n\t") for c in value)):
                raise ValueError(f"Invalid text: {section}.{key}")
            result[section][key] = value
    bounds = {("server", "port"): (1024, 65535), ("ingest", "port"): (1024, 65535),
              ("ingest", "idle_timeout"): (10, 300), ("transcode", "height"): (144, 2160),
              ("transcode", "fps"): (10, 60), ("transcode", "video_kbps"): (128, 20000),
              ("transcode", "audio_kbps"): (48, 320), ("transcode", "threads"): (1, 16),
              ("transcode", "segment_seconds"): (1, 10), ("transcode", "window_segments"): (4, 30),
              ("transcode", "retention_seconds"): (30, 86400), ("transcode", "max_cache_mb"): (32, 65536),
              ("s3", "retention_seconds"): (30, 86400), ("database", "port"): (1, 65535),
              ("audience_captions", "threads"): (1, 8), ("audience_captions", "speech_window"): (2, 12),
              ("audience_captions", "delay_seconds"): (0, 15),
              ("recording", "segment_minutes"): (1, 240), ("recording", "max_total_mb"): (32, 1048576),
              ("recording", "min_free_mb"): (0, 1048576), ("recording", "retention_days"): (0, 3650),
              ("mobile", "idle_seconds"): (10, 60), ("mobile", "max_minutes"): (1, 1440),
              ("mobile", "max_upload_mbps"): (1, 50), ("mobile", "height"): (240, 1080),
              ("mobile", "fps"): (10, 30), ("mobile", "video_kbps"): (250, 6000),
              ("mobile", "audio_kbps"): (48, 192)}
    for (section, key), (low, high) in bounds.items():
        if not low <= result[section][key] <= high:
            raise ValueError(f"{section}.{key} must be between {low} and {high}.")
    for section, key, choices in (("transcode", "mode", {"video", "audio"}),
            ("transcode", "preset", {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium"}),
            ("s3", "addressing", {"path", "virtual"}), ("viewer", "theme", {"dark", "light"}),
            ("viewer", "accent", {"pink", "green", "purple", "blue", "red", "orange"}),
            ("recording", "mode", {"off", "manual", "auto"}),
            ("audience_captions", "source", {"mobile", "all"}),
            ("audience_captions", "device", {"cpu", "cuda"}),
            ("audience_captions", "model", {"tiny.en", "base.en", "small.en", "tiny", "base", "small", "medium", "large-v3", "turbo"}),
            ("recording", "tracks", {"source", "audio"}),
            ("mobile", "network_mode", {"private", "allowlist", "public", "any"}),
            ("database", "engine", {"sqlite", "mysql"})):
        if result[section][key] not in choices:
            raise ValueError(f"Invalid choice: {section}.{key}")
    for section in ("server", "ingest"):
        if result[section]["host"] != "localhost":
            try:
                ipaddress.IPv4Address(result[section]["host"])
            except ipaddress.AddressValueError as exc:
                raise ValueError(f"{section}.host must be an IPv4 bind address or localhost.") from exc
    if result["server"]["port"] == result["ingest"]["port"]:
        raise ValueError("The web dashboard and RTMP receiver need different ports.")
    web_url(result["server"]["public_url"], "Public relay URL", origin=True)
    web_url(result["server"]["viewer_origin"], "Viewer origin", optional=True, origin=True)
    web_url(result["s3"]["endpoint"], "S3 endpoint", optional=not result["s3"]["enabled"], origin=True)
    web_url(result["s3"]["public_base_url"], "Public bucket URL", optional=not result["s3"]["enabled"])
    if result["s3"]["endpoint"]:
        url = urlsplit(result["s3"]["endpoint"])
        if url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("Use HTTPS for S3 credentials. HTTP is allowed only for a local test endpoint.")
    patterns = {("ingest", "application"): r"[A-Za-z0-9_-]{1,64}",
                ("ingest", "stream_key"): r"[A-Za-z0-9_-]{24,128}",
                ("mobile", "application"): r"[A-Za-z0-9_-]{1,64}",
                ("mobile", "stream_key"): r"[A-Za-z0-9_-]{24,128}",
                ("ingest", "advertised_host"): r"[A-Za-z0-9.-]{1,253}",
                ("s3", "prefix"): r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*",
                ("s3", "region"): r"[A-Za-z0-9_-]{1,64}",
                ("database", "name"): r"[A-Za-z0-9_]{1,64}"}
    for (section, key), pattern in patterns.items():
        if not re.fullmatch(pattern, result[section][key]):
            raise ValueError(f"Invalid {section}.{key}.")
    key = result["mobile"]["desktop_recording_key"]
    if key and not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", key):
        raise ValueError("Desktop recording key must contain 32–128 URL-safe characters.")
    from .mobile_access import networks
    for key in ("allowed_networks", "trusted_proxies"):
        networks(result["mobile"][key])
    if any(network.prefixlen == 0 for network in networks(result["mobile"]["trusted_proxies"])):
        raise ValueError("Trust only your actual proxy addresses, not every address.")
    if result["mobile"]["application"] == result["ingest"]["application"]:
        raise ValueError("Desktop and mobile RTMP inputs need different application names.")
    if result["mobile"]["enabled"] and not result["mobile"]["password_hash"]:
        raise ValueError("Set a separate mobile publishing password before enabling mobile input.")
    public = urlsplit(result["server"]["public_url"])
    if result["mobile"]["enabled"] and public.scheme != "https" and public.hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("Mobile browser publishing needs an HTTPS public relay URL (localhost is allowed for testing).")
    if result["mobile"]["network_mode"] == "allowlist" and not networks(result["mobile"]["allowed_networks"]):
        raise ValueError("Add at least one allowed mobile IP / CIDR network.")
    if len(result["s3"]["prefix"]) > 256:
        raise ValueError("Keep the S3 broadcast prefix within 256 characters.")
    if result["s3"]["bucket"] and not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", result["s3"]["bucket"]):
        raise ValueError("Use a valid lowercase S3 bucket name.")
    if result["s3"]["enabled"] and not all(result["s3"][k] for k in ("bucket", "access_key", "secret_key")):
        raise ValueError("S3 delivery needs a bucket, access key and secret key.")
    validate_whisper(result["whisper"])
    captions = result["audience_captions"]
    if not re.fullmatch(r"auto|[a-z]{2,3}", captions["language"]):
        raise ValueError("Use auto or a Whisper language code.")
    if (result["whisper"]["backend"] == "local" and
            (result["whisper"]["local_model"] or captions["model"]).endswith(".en") and captions["language"] != "en"):
        raise ValueError("English-only caption models require language en.")
    minimum = result["transcode"]["segment_seconds"] * result["transcode"]["window_segments"] * 2
    if captions["enabled"]:
        minimum += captions["delay_seconds"] + captions["speech_window"]
    for section in ("transcode", "s3"):
        if section != "transcode" and not result[section]["enabled"]:
            continue
        if result[section]["retention_seconds"] < minimum:
            raise ValueError(f"{section} retention must be at least {minimum} seconds for this playback window.")
    if not 1 <= len(result["viewer"]["title"]) <= 120 or len(result["viewer"]["description"]) > 1000:
        raise ValueError("Use a title of 1–120 characters and a description of at most 1,000 characters.")
    return result


class Config:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.directory, 0o700)
        self.path = self.directory / "settings.json"
        if self.path.exists():
            os.chmod(self.path, 0o600)
        self.lock = threading.RLock()
        values = json.loads(self.path.read_text()) if self.path.exists() else copy.deepcopy(DEFAULTS)
        # Remove the retired provider when upgrading an existing private config.
        migrated = isinstance(values, dict) and "r2" in values
        if migrated:
            retired = values.pop("r2")
            if isinstance(retired, dict) and retired.get("enabled"):
                # Removing a provider must not activate a different saved destination.
                values.setdefault("s3", {})["enabled"] = False
        for section in ("ingest", "mobile"):
            if not values.get(section, {}).get("stream_key"):
                values.setdefault(section, {})["stream_key"] = secrets.token_urlsafe(32)
        self.values = validate(values)
        if migrated:
            atomic_write(self.path, json.dumps(self.values, indent=2) + "\n")

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.values)

    def save(self, values):
        candidate = validate(values)
        with self.lock:
            atomic_write(self.path, json.dumps(candidate, indent=2) + "\n")
            self.values = candidate

    def public(self):
        result = self.snapshot()
        result.pop("security")
        for section, key in SECRETS:
            if section in result:
                result[section][key + "_configured"] = bool(result[section][key])
                result[section][key] = ""
        return result

    def patched(self, changes):
        if not isinstance(changes, dict):
            raise ValueError("Use a settings object.")
        result = self.snapshot()
        for section, fields in changes.items():
            if section == "security" or section not in result or not isinstance(fields, dict):
                raise ValueError("Invalid settings section.")
            for key, value in fields.items():
                if (section, key) == ("whisper", "api_key") and value is None:
                    result[section][key] = ""  # Explicit removal, distinct from preserving a blank field.
                    continue
                if key.endswith("_configured"):
                    continue
                if (section, key) == ("mobile", "desktop_recording_key") and value != "":
                    raise ValueError("Use the dedicated desktop recording key rotation action.")
                if (section, key) in SECRETS and value == "":
                    continue  # Blank password fields preserve the saved secret.
                if key not in result[section]:
                    raise ValueError(f"Unknown setting: {section}.{key}")
                result[section][key] = value
        if result["database"]["engine"] != self.values["database"]["engine"]:
            raise ValueError("Use the database migration action to change database engines.")
        return validate(result)

    def redact(self, text):
        text = str(text)
        secrets = {self.values[section][key] for section, key in SECRETS} - {""}
        variants = {value for secret in secrets for value in (secret, quote(secret, safe=""), quote_plus(secret, safe=""))}
        for secret in sorted(variants, key=len, reverse=True):
            text = text.replace(secret, "[private]")
        return text[-600:]
