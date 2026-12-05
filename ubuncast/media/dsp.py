"""Radio source processing uses FFmpeg; live faders and bus ceilings use NumPy."""

import math
import numpy as np


def amplitude(db):
    return 10.0 ** (db / 20.0)


def radio_filter(settings):
    if not settings["enabled"]:
        return "anull"
    filters = [f"volume={settings['input_gain_db']}dB",
               f"highpass=f={settings['highpass_hz']}", f"lowpass=f={settings['lowpass_hz']}"]
    if settings["denoise"]:
        filters.append("afftdn=nf=-30")
    filters.extend([
        f"agate=threshold={amplitude(settings['gate_db']):.8f}:ratio={settings['gate_ratio']}:attack=10:release=180:range=0.1",
        f"acompressor=threshold={amplitude(settings['compressor_db']):.8f}:ratio={settings['ratio']}:attack={settings['attack_ms']}:release={settings['release_ms']}:makeup={amplitude(settings['makeup_db']):.6f}:detection=rms",
        f"alimiter=limit={amplitude(settings['limiter_db']):.6f}:attack=5:release=50:level=false:latency=true",
    ])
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
