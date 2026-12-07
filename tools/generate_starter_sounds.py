#!/usr/bin/env python3
"""Render UbunCast's original synth cues using NumPy and the existing FFmpeg.

Run from any directory with: python3 tools/generate_starter_sounds.py
No sample libraries, downloaded music, runtime synthesis or extra packages.
Copyright (c) 2026 Tyeme Clifford. MIT, as in ../LICENSE.txt.
"""

from pathlib import Path
import json
import subprocess

import numpy as np


RATE = 48000
DESTINATION = Path(__file__).resolve().parents[1] / "ubuncast" / "assets" / "audio"
TAU = 2 * np.pi


class Score:
    def __init__(self, seconds, seed):
        self.audio = np.zeros((round(seconds * RATE), 2), dtype=np.float64)
        self.seconds = seconds
        self.random = np.random.default_rng(seed)

    def add(self, at, signal, gain=1, pan=0):
        first = round(at * RATE)
        count = min(len(signal), len(self.audio) - first)
        if count <= 0:
            return
        # Constant-power stereo positioning; all notes have independent envelopes.
        angle = (pan + 1) * np.pi / 4
        self.audio[first:first + count, 0] += signal[:count] * gain * np.cos(angle)
        self.audio[first:first + count, 1] += signal[:count] * gain * np.sin(angle)

    def note(self, at, midi, duration, gain=.12, pan=0, voice="pluck"):
        t = np.arange(round(duration * RATE)) / RATE
        frequency = 440 * 2 ** ((midi - 69) / 12)
        phase = TAU * frequency * t
        if voice == "pad":
            wave = (np.sin(phase) + .22 * np.sin(phase * 1.002) + .16 * np.sin(phase * 2)) / 1.38
            envelope = np.minimum(t / .25, 1) * np.minimum((duration - t) / .55, 1)
        elif voice == "bass":
            wave = np.sin(phase) + .24 * np.sin(2 * phase) + .07 * np.sin(3 * phase)
            envelope = np.minimum(t / .008, 1) * np.exp(-t * 3.4)
        elif voice == "bell":
            wave = np.sin(phase) + .28 * np.sin(phase * 2) * np.exp(-t * 5) + .12 * np.sin(phase * 3)
            envelope = np.minimum(t / .004, 1) * np.exp(-t * 3)
        elif voice == "chip":
            # Finite harmonics avoid the aliasing of a raw square oscillator.
            wave = np.sin(phase) + np.sin(3 * phase) / 3 + np.sin(5 * phase) / 5
            envelope = np.minimum(t / .004, 1) * np.exp(-t * 7)
        else:
            wave = np.sin(phase) + .27 * np.sin(phase * 2) + .1 * np.sin(phase * 4)
            envelope = np.minimum(t / .006, 1) * np.exp(-t * 8)
        envelope *= np.clip((duration - t) / .025, 0, 1)
        self.add(at, wave * envelope, gain, pan)

    def drum(self, at, kind, gain=.12):
        duration = .32 if kind == "kick" else .15 if kind == "snare" else .045
        t = np.arange(round(duration * RATE)) / RATE
        if kind == "kick":
            phase = TAU * (47 * t + 85 * .023 * (1 - np.exp(-t / .023)))
            signal = np.sin(phase) * np.exp(-t * 17)
        else:
            noise = self.random.normal(0, .45, len(t))
            bright = noise - np.roll(noise, 1)
            if kind == "snare":
                signal = (bright * .45 + np.sin(TAU * 180 * t) * .22) * np.exp(-t * 30)
            else:
                signal = bright * np.exp(-t * 100)
        signal *= np.minimum(t / .001, 1) * np.clip((duration - t) / .008, 0, 1)
        self.add(at, signal, gain, .2 if kind == "hat" else 0)

    def sweep(self, at, duration, gain=.055, rising=True):
        t = np.arange(round(duration * RATE)) / RATE
        phase = TAU * (180 * t + (2600 if rising else -130) * t * t / (2 * duration))
        noise = self.random.normal(0, .16, len(t))
        signal = (np.sin(phase) * .4 + noise) * np.sin(np.pi * t / duration) ** 2
        self.add(at, signal, gain, -.35)

    def finish(self):
        # Short cross-channel echoes place the dry chip voices in a small space.
        dry = self.audio.copy()
        for delay, gain in ((.1875, .16), (.375, .08)):
            count = round(delay * RATE)
            self.audio[count:] += dry[:-count, ::-1] * gain
        self.audio -= self.audio.mean(axis=0)
        fade_in, fade_out = round(.015 * RATE), round(.75 * RATE)
        self.audio[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
        self.audio[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None] ** 2
        self.audio *= .8 / max(.8, np.max(np.abs(self.audio)))
        return self.audio.astype("<f4").tobytes()


# E minor/add9, C major7, G major, D suspended: shared identity across three cues.
CHORDS = ((52, 59, 66, 67), (48, 55, 59, 64), (55, 59, 62, 69), (50, 57, 62, 67))
ROOTS = (40, 36, 43, 38)
MOTIF = (76, 83, 78, 79, 86, 83, 79, 78)


def groove(score, start, bars, *, closing=False):
    for bar in range(bars):
        at = start + bar * 2
        chord = CHORDS[bar % 4]
        breakdown = not closing and 12 <= bar < 16
        for index, midi in enumerate(chord):
            score.note(at, midi, 2.65, .045, (index - 1.5) / 3, "pad")
        for step in range(8):
            score.note(at + step * .25, chord[(step * 3) % 4] + 12, .4,
                       .07 if breakdown else .1, np.sin(step * 1.7) * .65)
            if not breakdown and bar >= (0 if closing else 2):
                score.drum(at + step * .25, "hat", .04 if step % 2 else .055)
        if not breakdown and bar >= (0 if closing else 2):
            for beat in (0, 1, 2, 3):
                score.note(at + beat * .5, ROOTS[bar % 4], .42, .18, voice="bass")
                score.drum(at + beat * .5, "kick" if beat % 2 == 0 else "snare", .2)
        if bar % 4 in (0, 1) and bar >= 4:
            melody = tuple(reversed(MOTIF)) if closing else MOTIF
            for step, midi in enumerate(melody):
                score.note(at + step * .25, midi, .32, .075, -.2, "chip")


def intro():
    score = Score(60, 1101)
    groove(score, 0, 28)
    for step, midi in enumerate((64, 71, 78, 83)):
        score.note(step * .25, midi, .8, .11, (step - 1.5) / 3, "bell")
    for at in (6, 22, 30, 46, 54):
        score.sweep(at, 2)
    for midi in (40, 52, 59, 64, 66, 71):
        score.note(56, midi, 3.85, .11 if midi < 50 else .07, voice="pad")
    for step, midi in enumerate((76, 78, 83, 88)):
        score.note(56 + step * .25, midi, 2, .13, (step - 1.5) / 4, "bell")
    return score


def segue():
    score = Score(8, 1102)
    groove(score, 0, 3, closing=True)
    score.sweep(3.5, 2.5)
    for step, midi in enumerate((76, 78, 79, 83, 86, 88)):
        score.note(4.5 + step * .25, midi, .5, .13, (step - 2.5) / 4, "chip")
    for midi in (52, 59, 66, 76):
        score.note(6, midi, 1.95, .15, voice="bell")
    return score


def outro():
    score = Score(16, 1103)
    groove(score, 0, 6, closing=True)
    score.sweep(10, 2, rising=False)
    for step, midi in enumerate((88, 83, 79, 78, 76)):
        score.note(12 + step * .375, midi, 1.8, .14, .4 - step * .2, "bell")
    for midi in (40, 52, 59, 64, 71):
        score.note(12, midi, 3.9, .09, voice="pad")
    return score


def thinking():
    score = Score(30, 1104)
    # An original, syncopated D Dorian question/answer motif, not a TV melody.
    phrases = ((74, 77, 81, 76, 72, 79, 71, 74),
               (77, 74, 79, 83, 81, 76, 72, 74),
               (81, 77, 74, 79, 76, 72, 71, 74))
    for bar in range(14):
        at = bar * 2
        phrase = phrases[(bar // 2) % 3]
        for step, midi in enumerate(phrase):
            score.note(at + step * .25, midi, .23, .10 if step % 2 else .14,
                       -.4 if step % 2 else .4, "bell" if bar < 12 else "chip")
        for step in range(4):
            score.drum(at + step * .5, "hat", .06)
        score.note(at, (38, 43, 45, 41)[bar % 4], .38, .14, voice="bass")
        score.note(at + 1, (50, 55, 57, 53)[bar % 4], .25, .07, voice="chip")
    for midi in (50, 57, 62, 66, 74, 81):
        score.note(28, midi, 1.9, .10, voice="bell")
    return score


def render(sound, score):
    audio = score.finish()
    common = ["ffmpeg", "-v", "info", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "pipe:0"]
    analysis = subprocess.run(common + ["-af", "loudnorm=I=-18:TP=-3:LRA=9:print_format=json", "-f", "null", "-"],
                              input=audio, capture_output=True, check=True, timeout=45)
    diagnostic = analysis.stderr.decode()
    stats = json.loads(diagnostic[diagnostic.rfind("{"):diagnostic.rfind("}") + 1])
    normalization = ("loudnorm=I=-18:TP=-3:LRA=9:linear=true:"
                     f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
                     f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
                     f"offset={stats['target_offset']}")
    subprocess.run(common + ["-af", normalization, "-ar", str(RATE), "-t", str(sound["seconds"]),
                   "-c:a", "flac", "-sample_fmt", "s16", "-compression_level", "8",
                   "-metadata", "title=" + sound["title"], "-metadata", "artist=Tyeme Clifford",
                   "-metadata", "album=UbunCast Starter Sounds", "-metadata", "license=MIT",
                   "-metadata", "copyright=2026 Tyeme Clifford", "-y", str(DESTINATION / sound["file"])],
                   input=audio, capture_output=True, check=True, timeout=45)
    print(f"Rendered {sound['title']}: {sound['seconds']}s", flush=True)


if __name__ == "__main__":
    catalog = json.loads((DESTINATION / "catalog.json").read_text())
    for entry, compose in zip(catalog, (intro, segue, outro, thinking), strict=True):
        render(entry, compose())
