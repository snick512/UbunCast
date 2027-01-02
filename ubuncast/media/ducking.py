"""Feed-forward, stereo-linked radio ducking on the existing mixer clock."""

from dataclasses import dataclass
import math

import numpy as np

from ..config import PLAYLIST_SOURCE_ID


ROUTES = ("program", "radio", "monitor", "local", *(f"track:{n}" for n in range(2, 7)))


def selected(source, selector):
    if selector.startswith("source:"):
        return source["id"] == selector[7:]
    return ((selector == "microphones" and source["kind"] == "microphone")
            or (selector == "audio_pads" and source["kind"] == "sample_pad")
            or (selector == "video_pads" and source["kind"] == "video_pad")
            or (selector == "playlist" and source["id"] == PLAYLIST_SOURCE_ID)
            or selector == "others")


def on_track(source, number):
    if number == 1:
        return source["settings"].get("program", True)
    return source["settings"].get("recording_tracks", {}).get(str(number), False)


@dataclass
class Envelope:
    rule: dict
    reduction_db: float = 0.0
    gate: bool = False
    hold_samples: int = 0
    level_db: float = -90.0

    def render(self, detectors, frames, sample_rate, enabled):
        """Inspect 5 ms RMS windows, then ramp dB smoothly at sample resolution."""
        result = np.empty(frames, dtype=np.float32)
        window = max(1, round(sample_rate * .005))
        rule = self.rule
        self.level_db = -90.0
        for start in range(0, frames, window):
            end = min(frames, start + window)
            # Max channel RMS avoids phase cancellation and keeps stereo linked.
            power = max((float(np.max(np.mean(np.square(audio[start:end], dtype=np.float64), axis=0)))
                         for audio in detectors), default=0.0) if enabled else 0.0
            level = 10 * math.log10(max(power, 1e-18))
            self.level_db = max(self.level_db, level)
            threshold = rule["threshold_db"] - (rule["hysteresis_db"] if self.gate else 0)
            self.gate = enabled and power > 0 and level >= threshold
            if self.gate:
                self.hold_samples = round(rule["hold_ms"] * sample_rate / 1000)
            elif not enabled:
                self.hold_samples = 0
            # A hold can end inside this window. Split there so timing does not
            # depend on the mixer block size or the number of active inputs.
            held = end - start if self.gate else min(self.hold_samples, end - start)
            if not self.gate:
                self.hold_samples -= held
            for first, last, target in ((start, start + held, rule["reduction_db"]),
                                        (start + held, end, 0.0)):
                if last == first:
                    continue
                duration = rule["attack_ms"] if target < self.reduction_db else rule["release_ms"]
                step = max(abs(rule["reduction_db"]), abs(self.reduction_db)) / (duration * sample_rate / 1000)
                distance = min(abs(target - self.reduction_db), step * (last - first))
                direction = -1 if target < self.reduction_db else 1
                ramp = np.minimum(abs(target - self.reduction_db), step * np.arange(1, last - first + 1))
                result[first:last] = self.reduction_db + direction * ramp
                self.reduction_db += direction * distance
        return result


class Ducking:
    """Render gains per input and route. Detectors always hear pre-duck audio."""

    def __init__(self, sample_rate=48000):
        self.sample_rate = sample_rate
        self.envelopes = {}
        self.status = []

    def process(self, sources, blocks, settings, frames=960):
        current = {}
        for rule in settings["rules"]:
            # Changing a route or target releases its previous envelope while
            # the new assignment fades in. Bypass and deletion also fade out.
            key = tuple(rule[field] for field in ("id", "trigger", "target", "scope"))
            current[key] = rule
            if settings["enabled"] and rule["enabled"]:
                if key not in self.envelopes:
                    self.envelopes[key] = Envelope(dict(rule))
                self.envelopes[key].rule = dict(rule)
        reductions, status = {}, []
        for key, envelope in list(self.envelopes.items()):
            rule = envelope.rule
            enabled = settings["enabled"] and key in current and current[key]["enabled"]
            targets = [source for source in sources if source["id"] in blocks and selected(source, rule["target"])]
            if rule["trigger"].startswith("track:"):
                number = int(rule["trigger"][-1])
                if rule["target"] == "others":
                    targets = [source for source in targets if not on_track(source, number)]
                # A target must never drive its own sidechain through a bus.
                target_ids = {source["id"] for source in targets}
                triggers = [source for source in sources if source["id"] not in target_ids
                            and on_track(source, number)]
                mixed = np.zeros((frames, 2), dtype=np.float32)
                for source in triggers:
                    if source["id"] in blocks:
                        mixed += blocks[source["id"]]
                detectors = [mixed]
            else:
                triggers = [source for source in sources if selected(source, rule["trigger"])]
                detectors = [blocks[source["id"]] for source in triggers if source["id"] in blocks]
            trigger_ids = {source["id"] for source in triggers}
            targets = [source for source in targets if source["id"] not in trigger_ids]
            curve = envelope.render(detectors, frames, self.sample_rate, enabled)
            if np.any(curve < 0):
                for source in targets:
                    for route in ROUTES if rule["scope"] == "all" else (rule["scope"],):
                        pair = (source["id"], route)
                        # Several rules use the deepest reduction, never a sum.
                        reductions[pair] = np.minimum(reductions[pair], curve) if pair in reductions else curve
            status.append({"id": rule["id"], "trigger_db": max(-90.0, envelope.level_db),
                           "reduction_db": float(np.min(curve)), "active": envelope.gate,
                           "target_count": len(targets), "scope": rule["scope"]})
            if not enabled and envelope.reduction_db == 0:
                del self.envelopes[key]
        self.status = status
        return {key: np.power(10.0, curve * .05).astype(np.float32)[:, None]
                for key, curve in reductions.items()}


def ducked(samples, gains, identifier, route):
    gain = gains.get((identifier, route))
    return samples if gain is None else samples * gain
