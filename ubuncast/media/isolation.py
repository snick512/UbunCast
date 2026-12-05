"""Local, bounded-cost speech suppression through FFmpeg's native audio filters."""

from functools import lru_cache
import hashlib
from pathlib import Path
import subprocess

from ..config import processing_settings


BUNDLED_MODEL = Path(__file__).parents[1] / "assets" / "models" / "bd.rnnn"
MODEL_SHA256 = "ae3f7411e1e6a884f839a4a145c394408398f09854dbc1216ee02faafc98a17b"


def filter_path(path):
    # Two parsers: filter option values, then the surrounding filter graph.
    # subprocess receives argv directly; there is no shell escaping layer.
    def escape(value, special):
        return "".join("\\" + c if c in special else c for c in value)
    return escape(escape(str(path), "\\':"), "\\'[],;")


@lru_cache(maxsize=16)
def audio_filters(ffmpeg="ffmpeg"):
    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True,
                                text=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Cannot inspect FFmpeg audio filters. Check the FFmpeg executable in Studio settings.") from exc
    return frozenset(parts[1] for line in result.stdout.splitlines()
                     if len(parts := line.split()) >= 3 and "->" in parts[2])


@lru_cache(maxsize=32)
def _model_error(ffmpeg, path, size, modified_ns, bundled):
    try:
        if bundled and hashlib.sha256(Path(path).read_bytes()).hexdigest() != MODEL_SHA256:
            return "The bundled voice model failed its integrity check. Reinstall UbunCast."
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-filter_threads", "1",
             "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-frames:a", "1",
             "-af", f"arnndn=m={filter_path(path)}", "-f", "null", "-"],
            capture_output=True, text=True, timeout=5)
        if result.returncode:
            return "FFmpeg could not load the selected RNNoise .rnnn model."
    except (OSError, subprocess.SubprocessError):
        return "The RNNoise model check failed or timed out."
    return ""


def isolation_plan(settings, ffmpeg="ffmpeg"):
    p = processing_settings(settings)
    plan = {"backend": "off", "label": "Voice isolation off", "warning": "", "model": ""}
    if not p["enabled"] or not p["denoise"]:
        return plan
    available = audio_filters(ffmpeg)
    if p["noise_mode"] != "economy":
        path = Path(p["noise_model"]).expanduser() if p["noise_model"] else BUNDLED_MODEL
        path = path.resolve()
        reason = ""
        if "arnndn" not in available:
            reason = "This FFmpeg build has no RNNoise (arnndn) filter."
        elif not path.is_file():
            reason = "The RNNoise voice model is missing."
        else:
            stat = path.stat()
            reason = _model_error(ffmpeg, str(path), stat.st_size, stat.st_mtime_ns, not p["noise_model"])
        if not reason:
            plan.update(backend="rnnoise", model=str(path), label="RNNoise voice isolation · " + p["noise_mode"].capitalize())
            if p["noise_mode"] == "increased" and "afftdn" not in available:
                raise ValueError("Increased isolation requires FFmpeg's afftdn filter. Choose Balanced or install full FFmpeg.")
            return plan
        plan["warning"] = reason + " Using Economy FFT noise reduction; neural voice isolation is unavailable."
    if "afftdn" not in available:
        raise ValueError("Noise suppression requires FFmpeg's afftdn or arnndn filter. Install full FFmpeg or disable voice isolation.")
    plan.update(backend="fft", label="Economy · FFT noise reduction")
    return plan


def noise_filters(settings, plan):
    p = settings
    filters = []
    if plan["backend"] == "rnnoise":
        filters.append(f"arnndn=m={filter_path(plan['model'])}:mix={p['noise_mix']}")
    if plan["backend"] == "fft" or (plan["backend"] == "rnnoise" and p["noise_mode"] == "increased"):
        # Increased mode uses a mild residual pass after neural isolation.
        reduction = min(p["noise_reduction_db"], 9) if plan["backend"] == "rnnoise" else p["noise_reduction_db"]
        filters.append(f"afftdn=nr={reduction}:nf={p['noise_floor_db']}:tn={int(p['noise_tracking'])}:gs={p['noise_smoothing']}")
    return filters
