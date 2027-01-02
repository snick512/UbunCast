"""Non-destructive two-pass mastering of completed files; never in the live clock."""

import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time

from ..config import RADIO_READY, validate, validate_source
from ..process import run_bounded
from .dsp import radio_filter
from .isolation import isolation_plan
from .sources import stop_process


class ProductionCancelled(Exception):
    pass


def suggested_suffix(path):
    suffix = Path(path).suffix.lower()
    if suffix in {".mkv", ".mp4", ".mka", ".flac", ".wav", ".mp3", ".m4a"}:
        return suffix
    return ".mkv" if suffix in {".mov", ".webm", ".avi", ".m4v", ".ts"} else ".flac"


def _execute(command, cancel):
    # FFmpeg statistics go to a disposable file, not an unbounded Python buffer.
    with tempfile.TemporaryFile() as diagnostics:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=diagnostics, start_new_session=True)
        try:
            while process.poll() is None:
                if cancel.wait(.1):
                    raise ProductionCancelled("Production export cancelled; the original file was kept.")
            diagnostics.seek(0, os.SEEK_END)
            diagnostics.seek(max(0, diagnostics.tell() - 12000))
            detail = diagnostics.read().decode(errors="replace")
            if cancel.is_set():
                raise ProductionCancelled("Production export cancelled; the original file was kept.")
            if process.returncode:
                raise ValueError("Production export failed: " + detail[-3000:])
            return detail
        finally:
            stop_process(process)


def _measurement(log):
    matches = re.findall(r'\{\s*"input_i".*?\}', log, re.DOTALL)
    if not matches:
        raise ValueError("FFmpeg did not return a loudness measurement.")
    return json.loads(matches[-1])


def master_file(input_path, output_path, config, processing=None, cancel=None, progress=None):
    config = validate(config)
    settings = config["production"]
    cancel = cancel or threading.Event()
    progress = progress or (lambda message: None)
    source, target = Path(input_path).expanduser().resolve(), Path(output_path).expanduser().resolve()
    if not source.is_file():
        raise ValueError("Choose an existing, completed input file.")
    if source == target or target.exists():
        raise ValueError("Choose a new output filename; production export never replaces an existing file.")
    if target.suffix.lower() not in {".mp4", ".mkv", ".mka", ".flac", ".wav", ".mp3", ".m4a"}:
        raise ValueError("Use MP4 / MKV for video, MKA for multitrack audio, or FLAC / WAV / MP3 / M4A for Main-only audio.")
    if cancel.is_set():
        raise ProductionCancelled("Production export cancelled.")
    probe = run_bounded([config["encoder"]["ffprobe"], "-v", "error", "-show_streams", "-of", "json", str(source)],
                        text=True, timeout=20, check=True)
    streams = json.loads(probe.stdout).get("streams", [])
    audio_tracks = [stream for stream in streams if stream.get("codec_type") == "audio"]
    multitrack = len(audio_tracks) > 1
    if not audio_tracks:
        raise ValueError("The input file has no audio stream.")
    if multitrack and target.suffix.lower() not in {".mp4", ".mkv", ".mka"}:
        raise ValueError("The input has multiple audio tracks. Use MKV, MP4 or MKA to preserve them.")
    has_video = any(stream.get("codec_type") == "video" and not stream.get("disposition", {}).get("attached_pic") for stream in streams)
    video = target.suffix.lower() in {".mp4", ".mkv"}
    if has_video and not video:
        raise ValueError("Use MP4 or MKV to keep this file's video.")
    chain, warning = "anull", ""
    if multitrack:
        progress("Processing Main / first audio track; additional tracks will be copied unchanged.")
    if settings["apply_voice_chain"]:
        p = validate_source("audio_file", {"processing": processing if processing is not None else RADIO_READY})["processing"]
        plan = isolation_plan(p, config["encoder"]["ffmpeg"])
        warning = plan["warning"]
        chain = radio_filter(p, config["encoder"]["ffmpeg"], plan)
        if warning:
            progress(warning)
    base = [config["encoder"]["ffmpeg"], "-hide_banner", "-nostats", "-nostdin",
            "-threads", "1", "-filter_threads", "1", "-i", str(source)]
    loudness = f"loudnorm=I={settings['target_lufs']}:TP={settings['true_peak_db']}:LRA={settings['loudness_range_lu']}"
    measured = None
    if settings["normalize"]:
        progress("Pass 1 / 2 · measuring loudness")
        measured = _measurement(_execute(base + ["-map", "0:a:0", "-af", chain + "," + loudness + ":print_format=json", "-f", "null", "-"], cancel))
        if math.isfinite(float(measured["input_i"])):
            names = {"input_i": "measured_I", "input_tp": "measured_TP", "input_lra": "measured_LRA",
                     "input_thresh": "measured_thresh", "target_offset": "offset"}
            if not all(math.isfinite(float(measured[key])) for key in names):
                raise ValueError("FFmpeg returned a non-finite loudness measurement.")
            loudness += ":" + ":".join(f"{value}={measured[key]}" for key, value in names.items())
            chain += "," + loudness + ":linear=true:print_format=json"
        else:
            warning = (warning + " Silent input cannot be loudness-normalized; its level was kept.").strip()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".ubuncast-production-", suffix=target.suffix, dir=target.parent)
    os.close(fd)
    try:
        progress("Pass 2 / 2 · writing production copy" if settings["normalize"] else "Writing production copy")
        command = base + ["-map", "0:a" if multitrack else "0:a:0", "-map_metadata", "0",
                          "-filter:a:0" if multitrack else "-af", chain,
                          "-ar:a:0" if multitrack else "-ar", "48000"]
        if multitrack:
            command += ["-c:a", "copy"]
        codec_option, bitrate_option = ("-c:a:0", "-b:a:0") if multitrack else ("-c:a", "-b:a")
        if video:
            command += ["-map", "0:v?", "-c:v", "copy", codec_option, "aac", bitrate_option, f"{settings['audio_kbps']}k"]
            if target.suffix.lower() == ".mp4":
                command += ["-movflags", "+faststart"]
        elif target.suffix.lower() in {".flac", ".mka"}:
            command += [codec_option, "flac"]
        elif target.suffix.lower() == ".wav":
            command += ["-c:a", "pcm_s24le"]
        else:
            command += ["-c:a", "libmp3lame" if target.suffix.lower() == ".mp3" else "aac", "-b:a", f"{settings['audio_kbps']}k"]
        result = _execute(command + ["-threads", "1", "-y", temporary], cancel)
        if cancel.is_set():
            raise ProductionCancelled("Production export cancelled.")
        # Atomic publication without overwriting a file that appeared while encoding.
        os.link(temporary, target)
        return {"path": str(target), "warning": warning,
                "loudness": _measurement(result) if settings["normalize"] and measured and math.isfinite(float(measured["input_i"])) else None}
    finally:
        Path(temporary).unlink(missing_ok=True)


def benchmark_audio(seconds=10, ffmpeg="ffmpeg"):
    """CPU time / duration estimates one-core live cost, not total system CPU."""
    results = []
    for mode in ("economy", "balanced", "increased"):
        settings = {**RADIO_READY, "noise_mode": mode}
        plan = isolation_plan(settings, ffmpeg)
        started = time.monotonic()
        result = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-nostdin", "-benchmark", "-filter_threads", "1",
                                 "-f", "lavfi", "-i", f"anoisesrc=d={seconds}:r=48000:a=0.03:s=42",
                                 "-af", radio_filter(settings, ffmpeg, plan), "-ac", "2", "-f", "null", "-"],
                                capture_output=True, text=True, timeout=max(20, seconds * 4), check=True)
        elapsed = time.monotonic() - started
        timing = re.search(r"bench: utime=([\d.]+)s stime=([\d.]+)s", result.stderr)
        cpu = sum(float(value) for value in timing.groups()) if timing else None
        results.append({"mode": mode, "backend": plan["backend"], "warning": plan["warning"],
                        "audio_seconds": seconds, "wall_seconds": round(elapsed, 3),
                        "one_core_percent": round(cpu / seconds * 100, 1) if cpu is not None else None,
                        "faster_than_realtime": round(seconds / elapsed, 1)})
    return results
