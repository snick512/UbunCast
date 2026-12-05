"""Radio source processing uses FFmpeg; live faders and bus ceilings use NumPy."""

import math
import numpy as np

from ..config import processing_settings
from .isolation import isolation_plan, noise_filters


def amplitude(db):
    return 10.0 ** (db / 20.0)


def radio_filter(settings, ffmpeg="ffmpeg", plan=None):
    p = processing_settings(settings)
    if not p["enabled"]:
        return "anull"
    plan = plan if plan is not None else isolation_plan(p, ffmpeg)
    filters = ["aformat=sample_rates=48000" + (":channel_layouts=mono" if p["mono"] else ""),
               f"volume={p['input_gain_db']}dB"]
    if p["highpass_enabled"]:
        filters.append(f"highpass=f={p['highpass_hz']}")
    if p["lowpass_enabled"]:
        filters.append(f"lowpass=f={p['lowpass_hz']}")
    filters.extend(noise_filters(p, plan))
    if p["gate_enabled"]:
        filters.append(f"agate=threshold={amplitude(p['gate_db']):.8f}:ratio={p['gate_ratio']}:attack={p['gate_attack_ms']}:release={p['gate_release_ms']}:range={amplitude(p['gate_range_db']):.8f}")
    if p["eq_enabled"]:
        filters.extend([f"equalizer=f={p['presence_hz']}:width_type=q:width={p['eq_q']}:g={p['presence_db']}",
                        f"equalizer=f={p['body_hz']}:width_type=q:width={p['eq_q']}:g={p['body_db']}"])
    if p["compressor_enabled"]:
        filters.append(f"acompressor=threshold={amplitude(p['compressor_db']):.8f}:ratio={p['ratio']}:attack={p['attack_ms']}:release={p['release_ms']}:knee={p['knee']}:makeup={amplitude(p['makeup_db']):.6f}:detection=rms")
    if p["compressor2_enabled"]:
        filters.append(f"acompressor=threshold={amplitude(p['compressor2_db']):.8f}:ratio={p['ratio2']}:attack={p['attack2_ms']}:release={p['release2_ms']}:knee={p['knee2']}:makeup={amplitude(p['makeup2_db']):.6f}:detection=rms")
    if p["limiter_enabled"]:
        if p["oversample_limiter"]:
            filters.append("aresample=192000")
        filters.append(f"alimiter=limit={amplitude(p['limiter_db']):.6f}:attack={p['limiter_attack_ms']}:release={p['limiter_release_ms']}:level=false:latency=true")
        if p["oversample_limiter"]:
            filters.append("aresample=48000")
    return ",".join(filters)


def levels(samples):
    if not len(samples):
        return {"peak": -90.0, "rms": -90.0}
    peak = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    return {"peak": max(-90.0, 20 * math.log10(max(peak, 1e-9))),
            "rms": max(-90.0, 20 * math.log10(max(rms, 1e-9)))}


def ceiling(samples, db):
    # A final sample-peak safety ceiling after source processing and summing.
    # This is deliberately separate from each source's look-ahead limiter.
    return np.clip(samples, -amplitude(db), amplitude(db)).astype("<f4", copy=False)
