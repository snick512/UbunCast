"""Bounded live caption sources; inference cannot hold up the studio clocks."""

from __future__ import annotations

from collections import deque
import copy
import math
import multiprocessing
from pathlib import Path
import queue
import threading
import time
import uuid

import numpy as np

from .caption_worker import run
from ..whisper_api import WHISPER_DEFAULTS

ENGINE_FIELDS = ("input", "model", "model_path", "language", "device", "translate",
                 "allow_download", "cpu_threads", "chunk_seconds", "silence_ms", "threshold_db")


def clean_text(text):
    return " ".join(str(text).replace("\x00", "").split())[:4000]


def word_cues(words, offset, cutoff, duration, width=42, lines=2):
    """Commit only new words from overlapping windows; keep capture timestamps."""
    groups, group, length = [], [], 0
    for start, end, text in words:
        if not all(math.isfinite(value) for value in (start, end)):
            continue
        start, end = max(0.0, start), min(duration, end)
        text = clean_text(text)
        if not text or end <= start or offset + (start + end) / 2 < cutoff:
            continue
        if group and length + len(text) + 1 > width * lines:
            groups.append(group)
            group, length = [], 0
        group.append((max(offset + start, cutoff), offset + end, text))
        length += len(text) + 1
    if group:
        groups.append(group)
    return [{"start": group[0][0], "end": max(word[1] for word in group),
             "text": " ".join(word[2] for word in group)} for group in groups]


class SpeechChunks:
    """48 kHz stereo -> 16 kHz mono, with a streaming anti-alias FIR and VAD gate."""
    def __init__(self, settings):
        self.settings = settings
        taps = np.arange(63) - 31
        kernel = 2 * .15 * np.sinc(2 * .15 * taps) * np.hamming(63)
        self.kernel = kernel / kernel.sum()
        self.tail = np.zeros(62, dtype=np.float32)
        self.preroll = deque(maxlen=15)
        self.blocks, self.start, self.silence = [], 0.0, 0.0
        self.last_end = None

    def push(self, timestamp, samples):
        # A dropped block must leave a gap, rather than shifting later words.
        if self.last_end is not None and abs(timestamp - self.last_end) > .03:
            self.blocks.clear()
            self.preroll.clear()
            self.tail.fill(0)
            self.silence = 0
        self.last_end = timestamp + .020
        mono = np.nan_to_num(samples.mean(axis=1), nan=0.0, posinf=0.0, neginf=0.0)
        extended = np.concatenate((self.tail, mono))
        audio = np.convolve(extended, self.kernel, mode="valid")[::3].astype(np.float32)
        self.tail = extended[-62:]
        speech = float(np.sqrt(np.mean(audio * audio))) >= 10 ** (self.settings["threshold_db"] / 20)
        if not self.blocks:
            self.preroll.append((timestamp, audio))
            if not speech:
                return None
            self.start = self.preroll[0][0]
            self.blocks = [block for _, block in self.preroll]
            self.preroll.clear()
        else:
            self.blocks.append(audio)
        self.silence = 0 if speech else self.silence + .020
        forced = len(self.blocks) * .020 >= self.settings["chunk_seconds"]
        if forced or self.silence * 1000 >= self.settings["silence_ms"]:
            result = self.flush()
            if forced:
                # Short context overlap protects words at the window boundary.
                self.preroll.extend((timestamp - (14-i) * .020, block) for i, block in enumerate(result[1].reshape(-1, 320)[-15:]))
            return result
        return None

    def flush(self):
        if not self.blocks:
            return None
        result = self.start, np.concatenate(self.blocks)
        self.blocks, self.silence = [], 0.0
        return result


class CaptionSource:
    def __init__(self, source, directory, events, origin, whisper=None):
        self.source_id, self.name = source["id"], source["name"]
        self.settings = copy.deepcopy(source["settings"]["caption"])
        self.whisper = copy.deepcopy(whisper if whisper is not None else WHISPER_DEFAULTS)
        self.session = uuid.uuid4().hex
        self.origin = origin
        self.directory, self.events = Path(directory), events
        self.frames = queue.Queue(maxsize=50)
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.state, self.error = "loading", ""
        self.text, self.shown_at, self.recent = "", 0.0, deque(maxlen=80)
        self.presentation = deque(maxlen=6)
        self.dropped, self.lag, self.language = 0, 0.0, ""
        self.process = None
        self.thread = threading.Thread(target=self._run, daemon=True, name="live-captions")
        self.thread.start()

    def offer(self, samples, timestamp):
        if self.state != "active" or self.stopping.is_set():
            return
        try:
            self.frames.put_nowait((timestamp, samples.copy()))
        except queue.Full:
            self.dropped += 1

    def _event(self, kind, value):
        self.events.put((kind, self.session, value), timeout=.5)

    def _run(self):
        requests = results = None
        pending, sequence, committed = 0, 0, self.origin
        ready = False
        try:
            self._event("start", {"source_id": self.source_id, "source_name": self.name,
                                  "model": (self.whisper["api_model"] if self.whisper["backend"] == "server"
                                            else self.whisper.get("local_model") or self.settings["model_path"] or self.settings["model"]),
                                  "language": self.settings["language"], "origin": self.origin})
            cache = self.directory / "whisper-models"
            cache.mkdir(parents=True, exist_ok=True, mode=0o700)
            context = multiprocessing.get_context("spawn")
            requests, results = context.Queue(maxsize=2), context.Queue(maxsize=8)
            self.process = context.Process(target=run, args=({**self.settings, "whisper": self.whisper}, str(cache), requests, results), daemon=True)
            self.process.start()
            chunker = SpeechChunks(self.settings)
            stop_deadline = None
            while True:
                if self.stopping.is_set() and stop_deadline is None:
                    stop_deadline = time.monotonic() + 12
                    self.state = "stopping"
                    if not ready:
                        break  # Cancel model loading immediately.
                if stop_deadline and time.monotonic() >= stop_deadline:
                    raise RuntimeError("Caption shutdown timed out; the last pending speech may be incomplete.")
                try:
                    kind, payload = results.get_nowait()
                except queue.Empty:
                    kind, payload = "", None
                if kind == "error":
                    raise RuntimeError(payload)
                if kind == "ready" and not self.stopping.is_set():
                    ready = True
                    self.state = "active"
                if kind == "result":
                    pending -= 1
                    _, start, duration, words, language = payload
                    self.language = language
                    cues = word_cues(words, start, committed, duration,
                                     self.settings["max_chars"], self.settings["max_lines"])
                    if cues:
                        committed = max(committed, max(cue["end"] for cue in cues))
                    for cue in cues:
                        cue.update(sequence=sequence)
                        sequence += 1
                        with self.lock:
                            self.recent.append(cue)
                            self.presentation.append(cue["text"])
                        self._event("cue", cue)
                    self.lag = max(0, (chunker.last_end or start) - (start + duration))
                if not self.process.is_alive() and not kind:
                    # Queue feeder can deliver one final result after process exit.
                    try:
                        kind, payload = results.get(timeout=.1)
                    except queue.Empty:
                        raise RuntimeError("Whisper stopped unexpectedly. Check the model, device and available memory.") from None
                    if kind == "error":
                        raise RuntimeError(payload)
                    raise RuntimeError("Whisper stopped unexpectedly.")
                try:
                    timestamp, samples = self.frames.get(timeout=.010)
                    job = chunker.push(timestamp, samples)
                except queue.Empty:
                    job = chunker.flush() if self.stopping.is_set() else None
                if job is not None:
                    try:
                        requests.put_nowait((sequence, *job))
                        pending += 1
                    except queue.Full:
                        self.dropped += round(len(job[1]) / 320)
                if self.stopping.is_set() and self.frames.empty() and not chunker.blocks and pending == 0:
                    break
        except queue.Full:
            self.error = "Caption history could not keep up. Hide and show the source to restart recognition."
        except Exception as exc:
            self.error = str(exc)[:1500]
        finally:
            if self.process is not None and self.process.pid:
                if self.process.is_alive():
                    self.process.terminate()
                self.process.join(timeout=1)
                if self.process.is_alive():
                    self.process.kill()
                    self.process.join(timeout=1)
            for channel in (requests, results):
                if channel is not None:
                    channel.cancel_join_thread()
                    channel.close()
            self.state = "failed" if self.error else "stopped"
            with self.lock:
                self.text = ""
            try:
                self._event("end", {"error": self.error})
            except queue.Full:
                pass

    def stop(self):
        self.stopping.set()
        with self.lock:
            self.text = ""
            self.presentation.clear()

    def status(self):
        text = self.display(self.settings["hold_seconds"])
        with self.lock:
            return {"session": self.session, "state": self.state, "error": self.error,
                    "text": text, "language": self.language,
                    "dropped_seconds": self.dropped * .020, "lag_seconds": self.lag,
                    "recent": list(self.recent)[-12:]}

    def display(self, hold):
        with self.lock:
            if self.stopping.is_set() or self.state not in {"active", "stopping"}:
                return ""
            now = time.monotonic()
            duration = min(hold, max(1.0, len(self.text) / 18))
            if not self.text or now - self.shown_at >= duration:
                if self.presentation:
                    self.text, self.shown_at = self.presentation.popleft(), now
                elif now - self.shown_at >= hold:
                    self.text = ""
            return self.text


class CaptionManager:
    def __init__(self, directory):
        self.directory = directory
        self.lock = threading.RLock()
        self.sources, self.retired = {}, []
        self.events = queue.Queue(maxsize=256)
        self.closing = False

    def reconcile(self, definitions, enabled, origin, whisper=None):
        whisper = whisper if whisper is not None else WHISPER_DEFAULTS
        wanted = {source["id"]: source for source in definitions
                  if source["kind"] == "captions" and source["visible"] and enabled and not self.closing}
        with self.lock:
            for identifier, runtime in list(self.sources.items()):
                settings = wanted.get(identifier, {}).get("settings", {}).get("caption", {})
                if runtime.whisper != whisper or any(runtime.settings[key] != settings.get(key) for key in ENGINE_FIELDS):
                    runtime.stop()
                    self.retired.append(runtime)
                    del self.sources[identifier]
            for identifier, source in wanted.items():
                if identifier not in self.sources:
                    self.sources[identifier] = CaptionSource(source, self.directory, self.events, origin, whisper)
                else:
                    # Appearance edits do not reload a model or lose audio.
                    for key, value in source["settings"]["caption"].items():
                        if key not in ENGINE_FIELDS:
                            self.sources[identifier].settings[key] = value
            self.retired = [runtime for runtime in self.retired if runtime.thread.is_alive()]

    def snapshot(self):
        with self.lock:
            return dict(self.sources)

    def status(self):
        return {identifier: runtime.status() for identifier, runtime in self.snapshot().items()}

    def close(self):
        self.closing = True
        with self.lock:
            sources = [*self.sources.values(), *self.retired]
        for runtime in sources:
            runtime.stop()
        deadline = time.monotonic() + 14
        for runtime in sources:
            runtime.thread.join(timeout=max(0, deadline - time.monotonic()))
            if runtime.thread.is_alive() and runtime.process is not None and runtime.process.pid:
                runtime.process.terminate()
                runtime.thread.join(timeout=2)
