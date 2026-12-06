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
from urllib.parse import urlsplit


DEFAULTS = {
    "server": {"host": "127.0.0.1", "port": 8788, "public_url": "http://127.0.0.1:8788", "viewer_origin": ""},
    "ingest": {"enabled": True, "host": "0.0.0.0", "port": 1935, "application": "live", "stream_key": "",
               "advertised_host": "YOUR-SERVER", "idle_timeout": 30},
    "transcode": {"mode": "video", "height": 720, "fps": 30, "video_kbps": 2500, "audio_kbps": 128,
                  "preset": "veryfast", "threads": 2, "segment_seconds": 2, "window_segments": 8,
                  "retention_seconds": 120, "max_cache_mb": 512},
    "s3": {"enabled": False, "endpoint": "", "region": "us-east-1", "bucket": "", "prefix": "ubuncast-live",
           "access_key": "", "secret_key": "", "session_token": "", "public_base_url": "",
           "addressing": "path", "public_read": False, "delete_expired": True, "retention_seconds": 120},
    "r2": {"enabled": False, "account_id": "", "jurisdiction": "default", "bucket": "", "prefix": "ubuncast-live",
           "access_key_id": "", "secret_access_key": "", "public_url": "",
           "delete_expired": True, "retention_seconds": 120},
    "viewer": {"title": "Live on UbunCast", "description": "Welcome to the broadcast.", "theme": "dark",
               "accent": "pink", "analytics": False},
    "database": {"engine": "sqlite", "host": "127.0.0.1", "port": 3306, "name": "ubuncast_relay",
                 "user": "", "password": ""},
    "security": {"password_hash": ""},
}
SECRETS = {("ingest", "stream_key"), ("s3", "access_key"), ("s3", "secret_key"),
           ("s3", "session_token"), ("r2", "access_key_id"), ("r2", "secret_access_key"),
           ("database", "password"), ("security", "password_hash")}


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
                    (section == "viewer" and key == "description" and c in "\r\n\t") for c in value)):
                raise ValueError(f"Invalid text: {section}.{key}")
            result[section][key] = value
    bounds = {("server", "port"): (1024, 65535), ("ingest", "port"): (1024, 65535),
              ("ingest", "idle_timeout"): (10, 300), ("transcode", "height"): (144, 2160),
              ("transcode", "fps"): (10, 60), ("transcode", "video_kbps"): (128, 20000),
              ("transcode", "audio_kbps"): (48, 320), ("transcode", "threads"): (1, 16),
              ("transcode", "segment_seconds"): (1, 10), ("transcode", "window_segments"): (4, 30),
              ("transcode", "retention_seconds"): (30, 86400), ("transcode", "max_cache_mb"): (32, 65536),
              ("s3", "retention_seconds"): (30, 86400), ("r2", "retention_seconds"): (30, 86400),
              ("database", "port"): (1, 65535)}
    for (section, key), (low, high) in bounds.items():
        if not low <= result[section][key] <= high:
            raise ValueError(f"{section}.{key} must be between {low} and {high}.")
    for section, key, choices in (("transcode", "mode", {"video", "audio"}),
            ("transcode", "preset", {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium"}),
            ("s3", "addressing", {"path", "virtual"}), ("viewer", "theme", {"dark", "light"}),
            ("r2", "jurisdiction", {"default", "eu", "us", "fedramp"}),
            ("viewer", "accent", {"pink", "green", "purple", "blue", "red", "orange"}),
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
    web_url(result["r2"]["public_url"], "R2 public domain URL", optional=not result["r2"]["enabled"], origin=True)
    if result["r2"]["public_url"]:
        public = urlsplit(result["r2"]["public_url"])
        if public.scheme != "https":
            raise ValueError("Use an HTTPS custom domain or Public Development URL for R2 playback.")
        if public.hostname == "r2.cloudflarestorage.com" or public.hostname.endswith(".r2.cloudflarestorage.com"):
            raise ValueError("R2 playback needs the bucket's public custom domain or r2.dev URL. The S3 API endpoint is for authenticated uploads.")
    if result["r2"]["account_id"] and not re.fullmatch(r"[A-Fa-f0-9]{32}", result["r2"]["account_id"]):
        raise ValueError("R2 Account ID must be the 32-character account ID shown in Cloudflare.")
    result["r2"]["account_id"] = result["r2"]["account_id"].lower()
    if result["s3"]["endpoint"]:
        url = urlsplit(result["s3"]["endpoint"])
        if url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("Use HTTPS for S3 credentials. HTTP is allowed only for a local test endpoint.")
    patterns = {("ingest", "application"): r"[A-Za-z0-9_-]{1,64}",
                ("ingest", "stream_key"): r"[A-Za-z0-9_-]{24,128}",
                ("ingest", "advertised_host"): r"[A-Za-z0-9.-]{1,253}",
                ("s3", "prefix"): r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*",
                ("r2", "prefix"): r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*",
                ("s3", "region"): r"[A-Za-z0-9_-]{1,64}",
                ("database", "name"): r"[A-Za-z0-9_]{1,64}"}
    for (section, key), pattern in patterns.items():
        if not re.fullmatch(pattern, result[section][key]):
            raise ValueError(f"Invalid {section}.{key}.")
    for provider in ("s3", "r2"):
        if len(result[provider]["prefix"]) > 256:
            raise ValueError(f"Keep the {provider} broadcast prefix within 256 characters.")
    if result["s3"]["bucket"] and not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", result["s3"]["bucket"]):
        raise ValueError("Use a valid lowercase S3 bucket name.")
    if result["s3"]["enabled"] and not all(result["s3"][k] for k in ("bucket", "access_key", "secret_key")):
        raise ValueError("S3 delivery needs a bucket, access key and secret key.")
    if result["r2"]["bucket"] and not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", result["r2"]["bucket"]):
        raise ValueError("R2 Bucket name must be 3–63 lowercase letters, numbers or hyphens, starting and ending with a letter or number.")
    if result["r2"]["enabled"] and not all(result["r2"][k] for k in ("account_id", "bucket", "access_key_id", "secret_access_key")):
        raise ValueError("Cloudflare R2 needs Account ID, Bucket name, Access Key ID and Secret Access Key.")
    if result["s3"]["enabled"] and result["r2"]["enabled"]:
        raise ValueError("Choose one active delivery provider: S3 compatible storage or Cloudflare R2.")
    minimum = result["transcode"]["segment_seconds"] * result["transcode"]["window_segments"] * 2
    for section in ("transcode", "s3", "r2"):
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
        self.lock = threading.RLock()
        values = json.loads(self.path.read_text()) if self.path.exists() else copy.deepcopy(DEFAULTS)
        if not values.get("ingest", {}).get("stream_key"):
            values.setdefault("ingest", {})["stream_key"] = secrets.token_urlsafe(32)
        self.values = validate(values)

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
        result = self.snapshot()
        for section, fields in changes.items():
            if section == "security" or section not in result or not isinstance(fields, dict):
                raise ValueError("Invalid settings section.")
            for key, value in fields.items():
                if key.endswith("_configured"):
                    continue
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
        for section, key in SECRETS:
            secret = self.values[section][key]
            if secret:
                text = text.replace(secret, "[private]")
        return text[-600:]
