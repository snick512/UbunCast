"""Validated, private JSON preferences; searchable application data lives in SQL."""

from __future__ import annotations

import copy
import base64
import binascii
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit


ACCENTS = {"Pink": "#ff4da6", "Green": "#65f59b", "Purple": "#ae83ff",
           "Blue": "#51b8ff", "Red": "#ff596d", "Orange": "#ffa454"}
LIGHT_ACCENTS = {"Pink": "#a83278", "Green": "#157541", "Purple": "#7540bf",
                 "Blue": "#245cba", "Red": "#ba3443", "Orange": "#a45515"}

DEFAULTS = {
    "version": 1,
    "studio": {"active_scene": ""},
    "appearance": {"mode": "dark", "accent": "Pink", "background_color": "",
                   "surface_color": "", "text_color": "", "muted_text_color": "",
                   "accent_color": "", "font_family": "", "font_size": 10.5,
                   "compact": False, "show_preview": True},
    "video": {"width": 1280, "height": 720, "fps": 30, "background": "#09090d"},
    "audio": {"sample_rate": 48000, "block_ms": 20, "master_gain_db": 0.0,
              "limiter_db": -1.0, "monitor": False, "monitor_gain_db": -12.0},
    "encoder": {"ffmpeg": "ffmpeg", "ffprobe": "ffprobe", "ffplay": "ffplay",
                "preset": "veryfast", "video_kbps": 4500, "audio_kbps": 192,
                "crf": 20, "keyframe_seconds": 2},
    "modules": {"rtmp": True, "icecast": True, "record": True, "replay": True,
                "console": True, "stats": True},
    "rtmp": {"url": "", "key": "", "audio_only": False},
    "icecast": {"host": "", "port": 8000, "mount": "/live.mp3", "username": "source",
                "password": "", "tls": False, "codec": "mp3", "bitrate_kbps": 192,
                "name": "UbunCast Radio", "description": "", "genre": "",
                "website": "", "public": False},
    "recording": {"directory": "", "audio_only": False, "format": "mkv",
                  "audio_format": "flac"},
    "replay": {"mode": "both", "seconds": 120, "megabytes": 256,
               "segment_seconds": 2, "audio_only": False},
    "console": {"enabled": False, "host": "127.0.0.1", "port": 8787,
                "password_hash": "", "session_hours": 12},
    "database": {"backend": "sqlite", "host": "127.0.0.1", "port": 3306,
                 "name": "ubuncast", "username": "", "password": ""},
    "shortcuts": {"record": "Ctrl+R", "rtmp": "Ctrl+Shift+S", "icecast": "Ctrl+I",
                  "replay": "Ctrl+B", "save_replay": "F9", "mute_all": "Ctrl+M"},
}

RADIO_VOICE = {"preset": "Radio voice", "enabled": True, "input_gain_db": 3.0,
               "highpass_hz": 80, "lowpass_hz": 16000, "gate_db": -48.0,
               "gate_ratio": 2.0, "compressor_db": -18.0, "ratio": 3.0,
               "attack_ms": 5.0, "release_ms": 120.0, "makeup_db": 4.0,
               "limiter_db": -1.0, "denoise": False}
CLEAN_AUDIO = {**RADIO_VOICE, "preset": "Clean", "enabled": False, "input_gain_db": 0.0}
GENTLE_VOICE = {**RADIO_VOICE, "preset": "Gentle voice", "ratio": 2.0, "makeup_db": 2.0,
                "compressor_db": -14.0, "input_gain_db": 1.0}
PRESETS = {"Radio voice": RADIO_VOICE, "Gentle voice": GENTLE_VOICE, "Clean": CLEAN_AUDIO}
AUDIO_KINDS = {"microphone", "desktop_audio", "audio_file", "tone"}
VIDEO_KINDS = {"camera", "screen", "video_file", "image", "text", "color", "test_pattern"}


def has_audio(source):
    return source["kind"] in AUDIO_KINDS or (source["kind"] == "video_file" and source["settings"].get("media_audio", True))


def data_directory() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ubuncast"


def merged(default: dict, values: dict) -> dict:
    result = copy.deepcopy(default)
    for key, value in values.items():
        if key in result:
            result[key] = merged(result[key], value) if isinstance(result[key], dict) and isinstance(value, dict) else value
    return result


def number(value, low, high, label, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a number.")
    if not low <= value <= high or (integer and not isinstance(value, int)):
        raise ValueError(f"{label} must be between {low} and {high}.")


def single_line(value, label, maximum=4096):
    if not isinstance(value, str) or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(f"{label} must be a single line, up to {maximum} characters.")


def validate(config: dict) -> dict:
    c = merged(DEFAULTS, config)
    # Reject incorrect JSON types before accessing nested settings.
    def types(default, values, path=""):
        for key, value in default.items():
            current, label = values[key], f"{path}{key}"
            if isinstance(value, dict):
                if not isinstance(current, dict):
                    raise ValueError(f"{label} must be an object.")
                types(value, current, label + ".")
            elif isinstance(value, bool):
                if type(current) is not bool:
                    raise ValueError(f"{label} must be true or false.")
            elif isinstance(value, str):
                single_line(current, label)
            else:
                number(current, -1e9, 1e9, label, isinstance(value, int))
    types(DEFAULTS, c)
    def choice(section, field, options):
        if c[section][field] not in options:
            raise ValueError(f"Invalid {section} {field}.")
    choice("appearance", "mode", {"dark", "light"})
    choice("appearance", "accent", ACCENTS)
    for field in ("background_color", "surface_color", "text_color", "muted_text_color", "accent_color"):
        if c["appearance"][field] and not re.fullmatch(r"#[0-9a-fA-F]{6}", c["appearance"][field]):
            raise ValueError(f"{field} must be a #RRGGBB color or blank.")
    for section, field in (("video", "background"),):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", c[section][field]):
            raise ValueError("Video background must be a #RRGGBB color.")
    number(c["appearance"]["font_size"], 7, 28, "Font size")
    number(c["video"]["width"], 320, 3840, "Canvas width", True)
    number(c["video"]["height"], 180, 2160, "Canvas height", True)
    if c["video"]["width"] % 2 or c["video"]["height"] % 2:
        raise ValueError("Canvas dimensions must be even.")
    number(c["video"]["fps"], 5, 60, "Frame rate", True)
    # One clock and sample format across all inputs and outputs.
    if c["audio"]["sample_rate"] != 48000 or c["audio"]["block_ms"] != 20:
        raise ValueError("The mixer uses 48 kHz / 20 ms blocks.")
    number(c["audio"]["master_gain_db"], -60, 18, "Master gain")
    number(c["audio"]["monitor_gain_db"], -60, 6, "Monitor gain")
    number(c["audio"]["limiter_db"], -12, 0, "Master ceiling")
    for section in ("console", "database", "icecast"):
        number(c[section]["port"], 1024 if section == "console" else 1, 65535, f"{section} port", True)
    if c["console"]["host"] not in {"127.0.0.1", "0.0.0.0"}:
        raise ValueError("Console bind address must be 127.0.0.1 or 0.0.0.0.")
    if c["console"]["password_hash"]:
        try:
            algorithm, salt, digest = c["console"]["password_hash"].split("$")
            if algorithm != "scrypt" or len(base64.b64decode(salt, validate=True)) != 16 or len(base64.b64decode(digest, validate=True)) != 32:
                raise ValueError()
        except (ValueError, binascii.Error):
            raise ValueError("Invalid console password hash. Set a new password in the desktop settings.") from None
    if c["console"]["enabled"] and c["console"]["host"] == "0.0.0.0" and not c["console"]["password_hash"]:
        raise ValueError("Set a console password before enabling mobile / LAN access.")
    number(c["console"]["session_hours"], 1, 72, "Session lifetime", True)
    choice("database", "backend", {"sqlite", "mysql"})
    if not re.fullmatch(r"[a-zA-Z0-9_]{1,64}", c["database"]["name"]):
        raise ValueError("Database name may contain letters, numbers and underscores.")
    choice("encoder", "preset", {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium"})
    number(c["encoder"]["video_kbps"], 150, 50000, "Video bitrate", True)
    number(c["encoder"]["audio_kbps"], 32, 320, "Audio bitrate", True)
    number(c["encoder"]["crf"], 10, 35, "Recording CRF", True)
    number(c["encoder"]["keyframe_seconds"], 1, 4, "Keyframe interval", True)
    choice("icecast", "codec", {"mp3", "opus", "aac"})
    number(c["icecast"]["bitrate_kbps"], 32, 320, "Icecast bitrate", True)
    if c["icecast"]["host"] and (not re.fullmatch(r"[a-zA-Z0-9.\-]+", c["icecast"]["host"])):
        raise ValueError("Use an Icecast hostname or IPv4 address without a URL or port.")
    if not c["icecast"]["mount"].startswith("/") or any(x in c["icecast"]["mount"] for x in ("?", "#", "@")):
        raise ValueError("Icecast mount must start with / and have no query string.")
    if c["rtmp"]["url"]:
        parsed = urlsplit(c["rtmp"]["url"])
        if parsed.scheme not in {"rtmp", "rtmps"} or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
            raise ValueError("RTMP server must be an rtmp:// or rtmps:// URL without credentials or query parameters; put the key below.")
    choice("recording", "format", {"mkv", "mp4"})
    choice("recording", "audio_format", {"flac", "wav", "mp3"})
    choice("replay", "mode", {"seconds", "megabytes", "both"})
    number(c["replay"]["seconds"], 5, 7200, "Replay seconds", True)
    number(c["replay"]["megabytes"], 8, 8192, "Replay MB", True)
    number(c["replay"]["segment_seconds"], 1, 4, "Replay segment length", True)
    return c


def source_defaults(kind: str) -> dict:
    return {"device": "default" if kind in AUDIO_KINDS else "/dev/video0", "media_audio": True,
            "backend": "pulse", "path": "", "loop": True,
            "x": 0, "y": 0, "width": 1280, "height": 720, "opacity": 1.0,
            "capture_width": 1280, "capture_height": 720, "capture_fps": 30,
            "display": os.environ.get("DISPLAY", ":0.0"), "screen_backend": "portal",
            "capture_x": 0, "capture_y": 0, "frequency": 440,
            "text": "UbunCast", "font_family": "Sans Serif", "font_size": 60,
            "color": "#ff4da6", "program": True, "radio": True, "monitor": True,
            "processing": copy.deepcopy(RADIO_VOICE if kind == "microphone" else CLEAN_AUDIO)}


def validate_source(kind, settings):
    if kind not in AUDIO_KINDS | VIDEO_KINDS:
        raise ValueError("Unknown source type.")
    c = merged(source_defaults(kind), settings)
    for field in ("device", "path", "display", "font_family"):
        single_line(c[field], field)
    if not isinstance(c["text"], str) or len(c["text"]) > 10000:
        raise ValueError("Text must be no longer than 10000 characters.")
    for field in ("loop", "program", "radio", "monitor", "media_audio"):
        if type(c[field]) is not bool:
            raise ValueError(f"{field} must be true or false.")
    if c["backend"] not in {"pulse", "alsa"} or c["screen_backend"] not in {"portal", "x11"}:
        raise ValueError("Unknown capture backend.")
    for field in ("width", "height", "capture_width", "capture_height"):
        number(c[field], 2, 7680, field, True)
    for field in ("x", "y", "capture_x", "capture_y"):
        number(c[field], -7680, 7680, field, True)
    number(c["opacity"], 0, 1, "Opacity")
    number(c["capture_fps"], 5, 60, "Capture FPS", True)
    number(c["frequency"], 20, 20000, "Tone frequency")
    number(c["font_size"], 6, 400, "Text size")
    if not re.fullmatch(r"#[a-fA-F0-9]{6}", c["color"]):
        raise ValueError("Source color must be #RRGGBB.")
    p = c["processing"]
    if not isinstance(p, dict) or type(p.get("enabled")) is not bool or type(p.get("denoise")) is not bool:
        raise ValueError("Invalid processing settings.")
    for key, low, high in (("input_gain_db", -30, 30), ("highpass_hz", 20, 500),
                          ("lowpass_hz", 3000, 22000), ("gate_db", -80, -10),
                          ("gate_ratio", 1, 10), ("compressor_db", -60, 0),
                          ("ratio", 1, 20), ("attack_ms", 0.1, 100),
                          ("release_ms", 10, 2000), ("makeup_db", 0, 24), ("limiter_db", -12, 0)):
        number(p[key], low, high, key)
    return c


class Config:
    def __init__(self, directory: Path | str | None = None):
        self.directory = Path(directory) if directory else data_directory()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.directory / "config.json"
        self.values = validate(json.loads(self.path.read_text()) if self.path.exists() else {})
        if not self.values["recording"]["directory"]:
            self.values["recording"]["directory"] = str(Path.home() / "Videos" / "UbunCast")
        if not self.path.exists():
            self.save(self.values)

    def save(self, values):
        candidate = validate(values)
        fd, temporary = tempfile.mkstemp(prefix="config-", suffix=".json", dir=self.directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(candidate, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        self.values = candidate

    def snapshot(self):
        return copy.deepcopy(self.values)
