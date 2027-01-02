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

from .whisper_api import LOCAL_MODELS, WHISPER_DEFAULTS, validate_whisper


ACCENTS = {"Pink": "#ff4da6", "Green": "#65f59b", "Purple": "#ae83ff",
           "Blue": "#51b8ff", "Red": "#ff596d", "Orange": "#ffa454"}
LIGHT_ACCENTS = {"Pink": "#a83278", "Green": "#157541", "Purple": "#7540bf",
                 "Blue": "#245cba", "Red": "#ba3443", "Orange": "#a45515"}
SAMPLE_PAD_COUNT = 10
SAMPLE_FORMATS = {".wav", ".flac", ".mp3"}
VIDEO_PAD_FORMATS = {".mp4", ".m4v", ".mkv", ".mov", ".webm", ".avi", ".mpeg", ".mpg", ".ts"}
PAD_KINDS = {"sample_pad", "video_pad"}  # Retain the saved Audio Pad kind for compatibility.
RECORDING_TRACKS = {1: "Main", **{number: f"Track {number}" for number in range(2, 7)}}
PLAYLIST_SOURCE_ID = "__playlist__"
PLAYLIST_FORMATS = SAMPLE_FORMATS | VIDEO_PAD_FORMATS | {".ogg", ".opus", ".m4a", ".aac", ".aiff", ".aif", ".wma"}
CAPTION_MODELS = LOCAL_MODELS
CAPTION_DEFAULTS = {
    "input": "microphones", "model": "base.en", "model_path": "", "language": "en",
    "device": "cpu", "translate": False, "allow_download": True, "cpu_threads": 2,
    "chunk_seconds": 4.0, "silence_ms": 600, "threshold_db": -45.0,
    "position": "bottom", "alignment": "center", "bold": True, "italic": False,
    "background": "#000000", "background_opacity": 0.75, "margin_percent": 5.0,
    "max_chars": 42, "max_lines": 2, "hold_seconds": 6.0,
}
NOW_PLAYING_DEFAULTS = {
    "prefix": "Now playing:", "show_artist": True, "show_when_paused": True,
    "show_secondary": True, "idle_text": "",
    "position": "top", "alignment": "left", "bold": True, "italic": False,
    "background": "#000000", "background_opacity": 0.75, "margin_percent": 5.0,
    "max_chars": 64, "max_lines": 2,
}
ANCHORED_KINDS = {"captions", "now_playing"}
DUCKING_RULE_DEFAULTS = {
    "id": "microphone_audio_pads", "enabled": True,
    "trigger": "microphones", "target": "audio_pads", "scope": "all",
    "reduction_db": -18.0, "threshold_db": -36.0, "hysteresis_db": 6.0,
    "attack_ms": 15.0, "hold_ms": 300.0, "release_ms": 700.0,
}
DUCKING_SCOPES = {"all", "program", "radio", "monitor", "local"} | {
    f"track:{n}" for n in range(2, 7)}
DUCKING_DEFAULTS = {"enabled": False, "rules": [DUCKING_RULE_DEFAULTS]}

DEFAULTS = {
    "version": 1,
    "studio": {"active_scene": "", "workspace": "studio"},
    "appearance": {"mode": "dark", "accent": "Pink", "background_color": "",
                   "surface_color": "", "text_color": "", "muted_text_color": "",
                   "accent_color": "", "font_family": "", "font_size": 10.5,
                   "compact": False, "show_preview": True},
    "video": {"width": 1280, "height": 720, "fps": 30, "background": "#09090d"},
    "audio": {"sample_rate": 48000, "block_ms": 20, "master_gain_db": 0.0,
              "limiter_db": -1.0, "monitor": False, "monitor_gain_db": -12.0},
    "audio_cable": {"enabled": False},
    "ducking": copy.deepcopy(DUCKING_DEFAULTS),
    "encoder": {"ffmpeg": "ffmpeg", "ffprobe": "ffprobe", "ffplay": "ffplay",
                "preset": "veryfast", "video_kbps": 4500, "audio_kbps": 192,
                "crf": 20, "keyframe_seconds": 2},
    "modules": {"rtmp": True, "icecast": True, "record": True, "replay": True,
                "console": True, "stats": True, "playlists": True, "captions": True},
    "whisper": copy.deepcopy(WHISPER_DEFAULTS),
    "playlists": {"primary": "", "secondary": "", "repeat": True,
                  "rotation": False, "interval_min": 30.0, "interval_max": 45.0,
                  "break_min": 1, "break_max": 3, "local_output": True,
                  "program": True, "radio": True, "monitor": True,
                  "gain_db": 0.0, "muted": False,
                  "recording_tracks": {str(n): False for n in range(2, 7)}},
    "rtmp": {"url": "", "key": "", "audio_only": False, "label": "RTMP 1", "selected": True,
             "connect_timeout": 15, "buffer_seconds": 3.0},
    "icecast": {"host": "", "port": 8000, "mount": "/live.mp3", "username": "source",
                "password": "", "tls": False, "codec": "mp3", "bitrate_kbps": 192,
                "name": "UbunCast Radio", "description": "", "genre": "",
                "website": "", "public": False, "label": "Icecast 1", "selected": True,
                "connect_timeout": 15, "buffer_seconds": 3.0},
    "recording": {"directory": "", "audio_only": False, "format": "mkv",
                  "audio_format": "flac", "multitrack": False},
    "remote_recording": {"enabled": False, "relay_url": "", "key": "", "directory": "",
                         "auto_start": False, "allow_mobile_control": False, "format": "mkv",
                         "segment_minutes": 15, "min_free_mb": 512, "captions": "off",
                         "caption_model": "base.en", "caption_language": "en", "caption_download": False,
                         "caption_device": "cpu", "caption_position": "bottom", "caption_size": 24},
    "production": {"apply_voice_chain": False, "normalize": True, "target_lufs": -16.0,
                   "true_peak_db": -1.5, "loudness_range_lu": 11.0, "audio_kbps": 192},
    "replay": {"mode": "both", "seconds": 120, "megabytes": 256,
               "segment_seconds": 2, "audio_only": False},
    "console": {"enabled": False, "host": "127.0.0.1", "port": 8787,
                "password_hash": "", "session_hours": 12},
    "database": {"backend": "sqlite", "host": "127.0.0.1", "port": 3306,
                 "name": "ubuncast", "username": "", "password": ""},
    "metadata": {"enabled": False, "mode": "manual", "manual_title": "", "idle_title": "",
                 "destinations": {"icecast": True, "icecast_2": True}},
    "shortcuts": {"record": "Ctrl+R", "rtmp": "Ctrl+Shift+S", "icecast": "Ctrl+I",
                  "replay": "Ctrl+B", "save_replay": "F9", "mute_all": "Ctrl+M"},
    "sample_pad_shortcuts": {**{str(i): "" for i in range(1, SAMPLE_PAD_COUNT + 1)}, "stop_all": ""},
    "video_pad_shortcuts": {**{str(i): "" for i in range(1, SAMPLE_PAD_COUNT + 1)}, "stop_all": ""},
}

# The first profiles retain the original keys so existing installations migrate
# without moving credentials. Secondary outputs are opt-in and independent.
DEFAULTS["rtmp_2"] = {**DEFAULTS["rtmp"], "label": "RTMP 2", "selected": False}
DEFAULTS["icecast_2"] = {**DEFAULTS["icecast"], "label": "Icecast 2", "selected": False}
NETWORK_OUTPUTS = {"rtmp": "rtmp", "rtmp_2": "rtmp", "icecast": "icecast", "icecast_2": "icecast"}


def output_kind(identifier):
    if identifier in NETWORK_OUTPUTS:
        return NETWORK_OUTPUTS[identifier]
    if identifier in {"record", "replay"}:
        return identifier
    raise ValueError("Unknown output destination.")


def destination_ready(config, identifier):
    kind = output_kind(identifier)
    if kind == "rtmp":
        return bool(config[identifier]["url"])
    if kind == "icecast":
        return bool(config[identifier]["host"] and config[identifier]["password"])
    return True

RADIO_VOICE = {"preset": "Radio voice", "enabled": True, "input_gain_db": 3.0,
               "highpass_hz": 80, "lowpass_hz": 16000, "gate_db": -48.0,
               "gate_ratio": 2.0, "compressor_db": -18.0, "ratio": 3.0,
               "attack_ms": 5.0, "release_ms": 120.0, "makeup_db": 4.0,
               "limiter_db": -1.0, "denoise": False,
               "mono": False, "highpass_enabled": True, "lowpass_enabled": True,
               "gate_enabled": True, "gate_attack_ms": 10.0, "gate_release_ms": 180.0,
               "gate_range_db": -20.0, "compressor_enabled": True, "knee": 2.8284,
               "eq_enabled": False, "presence_hz": 3000, "presence_db": 3.0,
               "body_hz": 150, "body_db": -2.0, "eq_q": 1.0,
               "compressor2_enabled": False, "compressor2_db": -12.0, "ratio2": 2.0,
               "attack2_ms": 15.0, "release2_ms": 120.0, "knee2": 2.0,
               "makeup2_db": 20 * math.log10(1.2), "limiter_enabled": True,
               "limiter_attack_ms": 5.0, "limiter_release_ms": 50.0,
               "oversample_limiter": False, "noise_mode": "economy", "noise_model": "",
               "noise_mix": 1.0, "noise_reduction_db": 18.0, "noise_floor_db": -40.0,
               "noise_tracking": False, "noise_smoothing": 6}
CLEAN_AUDIO = {**RADIO_VOICE, "preset": "Clean", "enabled": False, "input_gain_db": 0.0}
GENTLE_VOICE = {**RADIO_VOICE, "preset": "Gentle voice", "ratio": 2.0, "makeup_db": 2.0,
                "compressor_db": -14.0, "input_gain_db": 1.0}
RADIO_READY = {**RADIO_VOICE, "preset": "Radio Ready Production", "input_gain_db": 0.0,
               "lowpass_hz": 14000, "release_ms": 60.0, "knee": 3.0,
               "makeup_db": 20 * math.log10(1.5), "denoise": True, "noise_mode": "balanced",
               "mono": True, "eq_enabled": True, "compressor2_enabled": True,
               "limiter_db": -1.5, "oversample_limiter": True}
PRESETS = {"Radio Ready Production": RADIO_READY, "Radio voice": RADIO_VOICE,
           "Gentle voice": GENTLE_VOICE, "Clean": CLEAN_AUDIO}
AUDIO_KINDS = {"microphone", "desktop_audio", "audio_file", "tone", "sample_pad"}
VIDEO_KINDS = {"camera", "screen", "video_file", "video_pad", "image", "text", "color", "test_pattern", "captions", "now_playing"}


def has_audio(source):
    return source["kind"] in AUDIO_KINDS or (source["kind"] in {"video_file", "video_pad"} and source["settings"].get("media_audio", True))


def source_tracks(source):
    settings = source["settings"]
    return ([1] if settings.get("program", True) else []) + [
        number for number in range(2, 7) if settings.get("recording_tracks", {}).get(str(number), False)]


def validate_tracks(tracks):
    if not isinstance(tracks, list) or len(tracks) > 6 or any(type(number) is not int or number not in RECORDING_TRACKS for number in tracks):
        raise ValueError("Choose any combination of Main and tracks 2 through 6.")
    if len(set(tracks)) != len(tracks):
        raise ValueError("Choose each recording track only once.")
    return sorted(tracks)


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
            elif isinstance(value, list):
                if not isinstance(current, list):
                    raise ValueError(f"{label} must be a list.")
            else:
                number(current, -1e9, 1e9, label, isinstance(value, int))
    types(DEFAULTS, c)
    validate_whisper(c["whisper"])
    validate_ducking(c["ducking"])
    def choice(section, field, options):
        if c[section][field] not in options:
            raise ValueError(f"Invalid {section} {field}.")
    choice("appearance", "mode", {"dark", "light"})
    choice("studio", "workspace", {"studio", "playlists"})
    p = c["playlists"]
    for field in ("primary", "secondary"):
        single_line(p[field], "Playlist identifier", 64)
    for field in ("interval_min", "interval_max"):
        number(p[field], 0.1, 1440, "Music interval in minutes")
    for field in ("break_min", "break_max"):
        number(p[field], 1, 100, "Rotation tracks", True)
    if p["interval_min"] > p["interval_max"] or p["break_min"] > p["break_max"]:
        raise ValueError("Rotation minimums must not exceed their maximums.")
    if p["rotation"] and (not p["secondary"] or p["primary"] == p["secondary"]):
        raise ValueError("Choose a different secondary playlist for rotation.")
    number(p["gain_db"], -60, 18, "Playlist gain")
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
    for section in ("console", "database", "icecast", "icecast_2"):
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
    choice("metadata", "mode", {"manual", "audio_pad", "video_pad", "pads", "playlist", "automatic"})
    for field in ("manual_title", "idle_title"):
        single_line(c["metadata"][field], "Icecast " + field.replace("_", " "), 512)
    if not re.fullmatch(r"[a-zA-Z0-9_]{1,64}", c["database"]["name"]):
        raise ValueError("Database name may contain letters, numbers and underscores.")
    choice("encoder", "preset", {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium"})
    number(c["encoder"]["video_kbps"], 150, 50000, "Video bitrate", True)
    number(c["encoder"]["audio_kbps"], 32, 320, "Audio bitrate", True)
    number(c["encoder"]["crf"], 10, 35, "Recording CRF", True)
    number(c["encoder"]["keyframe_seconds"], 1, 4, "Keyframe interval", True)
    number(c["production"]["target_lufs"], -70, -5, "Production loudness target")
    number(c["production"]["true_peak_db"], -9, 0, "Production true-peak target")
    number(c["production"]["loudness_range_lu"], 1, 50, "Production loudness range")
    number(c["production"]["audio_kbps"], 32, 320, "Production AAC bitrate", True)
    for section, kind in NETWORK_OUTPUTS.items():
        single_line(c[section]["label"], "Destination name", 80)
        if not c[section]["label"].strip():
            raise ValueError("Give each broadcast destination a name.")
        number(c[section]["connect_timeout"], 2, 120, "Connection timeout", True)
        number(c[section]["buffer_seconds"], 0.5, 10, "Stream buffer")
        if kind == "icecast":
            choice(section, "codec", {"mp3", "opus", "aac"})
            number(c[section]["bitrate_kbps"], 32, 320, "Icecast bitrate", True)
            if c[section]["host"] and not re.fullmatch(r"[a-zA-Z0-9.\-]+", c[section]["host"]):
                raise ValueError(f"{c[section]['label']}: use an Icecast hostname or IPv4 address without a URL or port.")
            if not c[section]["mount"].startswith("/") or any(x in c[section]["mount"] for x in ("?", "#", "@")):
                raise ValueError(f"{c[section]['label']}: Icecast mount must start with / and have no query string.")
        elif c[section]["url"]:
            parsed = urlsplit(c[section]["url"])
            if parsed.scheme not in {"rtmp", "rtmps"} or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
                raise ValueError(f"{c[section]['label']}: RTMP server must be an rtmp:// or rtmps:// URL without credentials or query parameters; put the key below.")
    r = c["remote_recording"]
    url = urlsplit(r["relay_url"])
    if r["relay_url"] and (url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password
            or url.query or url.fragment or url.path not in {"", "/"} or any(ch.isspace() for ch in r["relay_url"])
            or (url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"})):
        raise ValueError("Use an HTTPS Relay origin (HTTP is allowed only for localhost).")
    if r["key"] and not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", r["key"]):
        raise ValueError("Use the dedicated desktop recording key from Relay.")
    if r["enabled"] and not (r["relay_url"] and r["key"]):
        raise ValueError("Set the Relay origin and desktop recording key before enabling remote recording.")
    choice("remote_recording", "format", {"mkv", "mp4"})
    choice("remote_recording", "captions", {"off", "track", "burn", "sidecar"})
    choice("remote_recording", "caption_model", CAPTION_MODELS)
    choice("remote_recording", "caption_device", {"cpu", "cuda"})
    choice("remote_recording", "caption_position", {"top", "center", "bottom"})
    if not re.fullmatch(r"auto|[a-z]{2,3}", r["caption_language"]):
        raise ValueError("Use an ISO language code or auto for mobile captions.")
    number(r["caption_size"], 12, 72, "Mobile caption size", True)
    number(r["segment_minutes"], 1, 120, "Mobile recording step length", True)
    number(r["min_free_mb"], 128, 1048576, "Mobile recording reserve", True)
    choice("recording", "format", {"mkv", "mp4"})
    choice("recording", "audio_format", {"flac", "wav", "mp3"})
    choice("replay", "mode", {"seconds", "megabytes", "both"})
    number(c["replay"]["seconds"], 5, 7200, "Replay seconds", True)
    number(c["replay"]["megabytes"], 8, 8192, "Replay MB", True)
    number(c["replay"]["segment_seconds"], 1, 4, "Replay segment length", True)
    return c


def validate_ducking(settings):
    if len(settings["rules"]) > 32:
        raise ValueError("Use at most 32 ducking rules.")
    identifiers, rules = set(), []
    for value in settings["rules"]:
        if not isinstance(value, dict):
            raise ValueError("Each ducking rule must be an object.")
        rule = merged(DUCKING_RULE_DEFAULTS, value)
        for key in ("id", "trigger", "target", "scope"):
            single_line(rule[key], "Ducking " + key, 80)
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", rule["id"]) or rule["id"] in identifiers:
            raise ValueError("Ducking rule identifiers must be unique.")
        identifiers.add(rule["id"])
        if type(rule["enabled"]) is not bool:
            raise ValueError("Ducking rule enabled must be true or false.")
        source_pattern = r"source:[a-zA-Z0-9_-]{1,64}"
        if rule["trigger"] != "microphones" and not re.fullmatch(source_pattern + r"|track:[1-6]", rule["trigger"]):
            raise ValueError("Choose microphones, an input or a recording channel to trigger ducking.")
        if rule["target"] not in {"audio_pads", "video_pads", "playlist", "others"} and not re.fullmatch(source_pattern, rule["target"]):
            raise ValueError("Choose an audio input or group to lower with ducking.")
        if rule["trigger"].startswith("source:") and rule["trigger"] == rule["target"]:
            raise ValueError("A ducking input cannot lower itself.")
        if rule["scope"] not in DUCKING_SCOPES:
            raise ValueError("Choose all routes or a specific ducking output channel.")
        for key, low, high in (("reduction_db", -60, 0), ("threshold_db", -80, 0),
                               ("hysteresis_db", 0, 18), ("attack_ms", 1, 500),
                               ("hold_ms", 0, 5000), ("release_ms", 20, 5000)):
            number(rule[key], low, high, "Ducking " + key)
        rules.append(rule)
    settings["rules"] = rules


def source_defaults(kind: str) -> dict:
    settings = {"device": "default" if kind in AUDIO_KINDS else "/dev/video0", "media_audio": True,
            "backend": "pulse", "path": "", "loop": True,
            "x": 0, "y": 0, "width": 1280, "height": 720, "opacity": 1.0,
            "capture_width": 1280, "capture_height": 720, "capture_fps": 30,
            "display": os.environ.get("DISPLAY", ":0.0"), "screen_backend": "portal",
            "capture_x": 0, "capture_y": 0, "frequency": 440,
            "text": "UbunCast", "font_family": "Sans Serif", "font_size": 60,
            "color": "#ff4da6", "program": True, "radio": True, "monitor": True,
            "recording_tracks": {str(number): False for number in range(2, 7)},
            "processing": copy.deepcopy(RADIO_READY if kind == "microphone" else CLEAN_AUDIO)}
    if kind in PAD_KINDS:
        # Legacy banks retain silent local playback until explicitly enabled.
        settings["local_output"] = False
        settings["pads"] = {str(i): {"path": "", "label": "", "loop": False} for i in range(1, SAMPLE_PAD_COUNT + 1)}
    if kind == "captions":
        settings.update(caption=copy.deepcopy(CAPTION_DEFAULTS), font_size=36, color="#ffffff")
    if kind == "now_playing":
        settings.update(now_playing=copy.deepcopy(NOW_PLAYING_DEFAULTS), font_size=32, color="#ffffff")
    return settings


def processing_settings(values):
    """Fill legacy fields without silently applying the new microphone preset."""
    if not isinstance(values, dict):
        raise ValueError("Processing settings must be an object.")
    return merged(RADIO_VOICE, values)


def validate_source(kind, settings):
    if kind not in AUDIO_KINDS | VIDEO_KINDS:
        raise ValueError("Unknown source type.")
    if not isinstance(settings, dict):
        raise ValueError("Source settings must be an object.")
    c = merged(source_defaults(kind), settings)
    if kind == "captions":
        validate_caption(c["caption"])
    if kind == "now_playing":
        validate_now_playing(c["now_playing"])
    tracks = settings.get("recording_tracks", {})
    if not isinstance(tracks, dict) or any(key not in c["recording_tracks"] for key in tracks):
        raise ValueError("Recording track assignments must contain tracks 2 through 6.")
    if any(type(value) is not bool for value in c["recording_tracks"].values()):
        raise ValueError("Recording track assignments must be true or false.")
    if kind in PAD_KINDS:
        if type(c["local_output"]) is not bool:
            raise ValueError("Local output must be true or false.")
        pads = settings.get("pads", {})
        if not isinstance(pads, dict) or any(key not in c["pads"] for key in pads):
            raise ValueError("A pad bank supports slots 1 through 10.")
        for key, pad in pads.items():
            if not isinstance(pad, dict):
                raise ValueError(f"Pad {key} settings must be an object.")
        for key, pad in c["pads"].items():
            if type(pad["loop"]) is not bool:
                raise ValueError(f"Pad {key} loop must be true or false.")
            single_line(pad["label"], f"Pad {key} label", 80)
            single_line(pad["path"], f"Pad {key} file")
            formats = VIDEO_PAD_FORMATS if kind == "video_pad" else SAMPLE_FORMATS
            if pad["path"] and Path(pad["path"]).suffix.lower() not in formats:
                raise ValueError(f"Pad {key}: choose a supported video file." if kind == "video_pad" else f"Pad {key}: choose a WAV, FLAC or MP3 file.")
            if pad["path"].startswith("builtin:"):
                from .media.starter_sounds import pad_media_path
                pad_media_path(pad["path"])
    if "processing" in settings:
        c["processing"] = processing_settings(settings["processing"])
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
    for key, value in RADIO_VOICE.items():
        if isinstance(value, bool) and type(p[key]) is not bool:
            raise ValueError(f"{key} must be true or false.")
    single_line(p["preset"], "Processing preset", 100)
    single_line(p["noise_model"], "RNNoise model path")
    single_line(p["noise_mode"], "Voice isolation mode", 30)
    if p["noise_mode"] not in {"economy", "balanced", "increased"}:
        raise ValueError("Choose Economy, Balanced or Increased voice isolation.")
    for key, low, high in (("input_gain_db", -30, 30), ("highpass_hz", 20, 500),
                          ("lowpass_hz", 3000, 22000), ("gate_db", -80, -10),
                          ("gate_ratio", 1, 10), ("compressor_db", -60, 0),
                          ("ratio", 1, 20), ("attack_ms", 0.1, 100),
                          ("release_ms", 10, 2000), ("makeup_db", 0, 24), ("limiter_db", -12, 0),
                          ("gate_attack_ms", 0.1, 100), ("gate_release_ms", 10, 2000),
                          ("gate_range_db", -80, 0), ("knee", 1, 8), ("knee2", 1, 8),
                          ("presence_hz", 500, 10000), ("presence_db", -12, 12),
                          ("body_hz", 40, 1000), ("body_db", -12, 12), ("eq_q", 0.1, 10),
                          ("compressor2_db", -60, 0), ("ratio2", 1, 20), ("attack2_ms", .1, 100),
                          ("release2_ms", 10, 2000), ("makeup2_db", 0, 24),
                          ("limiter_attack_ms", .1, 80), ("limiter_release_ms", 1, 2000),
                          ("noise_mix", 0, 1), ("noise_reduction_db", .01, 40),
                          ("noise_floor_db", -80, -20)):
        number(p[key], low, high, key)
    number(p["noise_smoothing"], 0, 50, "Noise smoothing", True)
    return c


def validate_caption(c):
    if not isinstance(c, dict):
        raise ValueError("Caption settings must be an object.")
    for key, default in CAPTION_DEFAULTS.items():
        value = c[key]
        if isinstance(default, bool):
            if type(value) is not bool:
                raise ValueError(f"Caption {key} must be true or false.")
        elif isinstance(default, str):
            single_line(value, "Caption " + key)
        else:
            number(value, -10000, 10000, "Caption " + key, isinstance(default, int))
    for key, choices in (("model", CAPTION_MODELS), ("device", {"cpu", "cuda"}),
                         ("position", {"top", "center", "bottom"}),
                         ("alignment", {"left", "center", "right"})):
        if c[key] not in choices:
            raise ValueError(f"Invalid caption {key}.")
    if c["input"] not in {"microphones", "program", "radio"} and not re.fullmatch(r"source:[a-zA-Z0-9_-]{1,64}", c["input"]):
        raise ValueError("Choose microphones, a mix, or an existing audio source for captions.")
    if c["language"] != "auto" and not re.fullmatch(r"[a-z]{2,3}", c["language"]):
        raise ValueError("Caption language must be auto or a language code such as en, fr or ja.")
    if not re.fullmatch(r"#[a-fA-F0-9]{6}", c["background"]):
        raise ValueError("Caption background must be #RRGGBB.")
    for key, low, high in (("cpu_threads", 1, 16), ("chunk_seconds", 2, 10),
                           ("silence_ms", 300, 2000), ("threshold_db", -70, -10),
                           ("background_opacity", 0, 1), ("margin_percent", 0, 20),
                           ("max_chars", 16, 100), ("max_lines", 1, 3), ("hold_seconds", 1, 20)):
        number(c[key], low, high, "Caption " + key, isinstance(CAPTION_DEFAULTS[key], int))


def local_caption_settings(c, whisper):
    c = copy.deepcopy(c)
    if whisper.get("local_model"):
        c.update(model=whisper["local_model"], model_path="")
    return c


def validate_local_caption(c):
    # Server models are independent of these saved local model preferences.
    if not c["model_path"] and c["model"].endswith(".en") and (c["language"] not in {"en", "auto"} or c["translate"]):
        raise ValueError("Choose a multilingual Whisper model for other languages or English translation.")
    if not c["model_path"] and c["model"] == "turbo" and c["translate"]:
        raise ValueError("Choose a multilingual model other than turbo for English translation.")


def validate_now_playing(c):
    if not isinstance(c, dict):
        raise ValueError("Now playing settings must be an object.")
    for key, default in NOW_PLAYING_DEFAULTS.items():
        value = c[key]
        if isinstance(default, bool):
            if type(value) is not bool:
                raise ValueError(f"Now playing {key} must be true or false.")
        elif isinstance(default, str):
            single_line(value, "Now playing " + key, 512)
        else:
            number(value, 0, 10000, "Now playing " + key, isinstance(default, int))
    if c["position"] not in {"top", "center", "bottom"} or c["alignment"] not in {"left", "center", "right"}:
        raise ValueError("Choose a top, center or bottom position and left, centered or right alignment.")
    if not re.fullmatch(r"#[a-fA-F0-9]{6}", c["background"]):
        raise ValueError("Now playing background must be #RRGGBB.")
    for key, low, high in (("background_opacity", 0, 1), ("margin_percent", 0, 20),
                           ("max_chars", 16, 100), ("max_lines", 1, 3)):
        number(c[key], low, high, "Now playing " + key, isinstance(NOW_PLAYING_DEFAULTS[key], int))


class Config:
    def __init__(self, directory: Path | str | None = None):
        self.directory = Path(directory) if directory else data_directory()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.directory, 0o700)
        self.path = self.directory / "config.json"
        if self.path.exists():
            os.chmod(self.path, 0o600)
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
