"""Linux device discovery and FFmpeg capability checks."""

import glob
import json
import os
from pathlib import Path
import shutil
import subprocess


def run(command, timeout=5):
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=timeout, check=False)
        return result.stdout if result.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def audio_devices():
    devices = [{"name": "default", "label": "System default microphone", "backend": "pulse"}]
    try:
        for source in json.loads(run(["pactl", "-f", "json", "list", "sources"]) or "[]"):
            devices.append({"name": source["name"], "label": source.get("description", source["name"]), "backend": "pulse"})
    except (ValueError, KeyError):
        pass
    for line in run(["arecord", "-L"]).splitlines():
        if line and not line[0].isspace() and line != "null":
            devices.append({"name": line, "label": f"ALSA · {line}", "backend": "alsa"})
    return devices


def camera_devices():
    devices = []
    for path in sorted(glob.glob("/dev/video*")):
        name = Path("/sys/class/video4linux") / Path(path).name / "name"
        try:
            label = name.read_text().strip()
        except OSError:
            label = Path(path).name
        devices.append({"name": path, "label": f"{label} · {path}"})
    return devices


def capabilities(config):
    import importlib.util
    from . import __version__
    from .config import RADIO_READY
    from .whisper_api import WHISPER_DEFAULTS
    from .media.isolation import isolation_plan
    binary = config["encoder"]["ffmpeg"]
    codecs = run([binary, "-hide_banner", "-encoders"])
    devices = run([binary, "-hide_banner", "-devices"])
    try:
        isolation = isolation_plan(RADIO_READY, binary)
        isolation = {key: value for key, value in isolation.items() if key != "model"}
    except ValueError as exc:
        isolation = {"backend": "unavailable", "warning": str(exc)}
    whisper = config.get("whisper", WHISPER_DEFAULTS)
    remote = whisper["backend"] == "server"
    return {"version": __version__, "voice_isolation": isolation,
            "captions": {"engine": "Whisper API" if remote else "faster-whisper", "installed": bool(importlib.util.find_spec("faster_whisper")),
                         "install": "" if remote else "./install.sh --captions", "audio_uploaded": remote,
                         "model": whisper["api_model"] if remote else whisper["local_model"] or "per source"},
            "ffmpeg": bool(shutil.which(binary)), "ffprobe": bool(shutil.which(config["encoder"]["ffprobe"])),
            "ffplay": bool(shutil.which(config["encoder"]["ffplay"])),
            "h264": "libx264" in codecs, "mp3": "libmp3lame" in codecs,
            "opus": "libopus" in codecs, "pulse": "pulse" in devices,
            "alsa": "alsa" in devices, "v4l2": "video4linux2" in devices,
            "x11": "x11grab" in devices,
            "session": os.environ.get("XDG_SESSION_TYPE", "unknown")}
