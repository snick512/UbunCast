"""Triggered, bounded file playback mixed as one ordinary audio source."""

from concurrent.futures import ThreadPoolExecutor
import copy
import math
import threading
import time

import numpy as np

from ..config import SAMPLE_PAD_COUNT
from .video_pad import VideoVoice
from .starter_sounds import pad_media_path
from .pad_timing import AudioVoice, probe_pad_media


class SamplePad:
    def __init__(self, source, config, plan):
        self.source, self.config = copy.deepcopy(source), copy.deepcopy(config)
        self.is_video = source["kind"] == "video_pad"
        self.processing = plan
        self.state, self.primed = "active", False
        self.lock = threading.Lock()
        self.stopped, self.wakeup = threading.Event(), threading.Event()
        self.voices, self.pending, self.errors = {}, {}, {}
        self.generations = {i: 0 for i in range(1, SAMPLE_PAD_COUNT + 1)}
        self.states = {i: "ready" if self._pad(i)["path"] else "empty" for i in self.generations}
        self.metadata, self.positions, self.touched = {}, {i: 0.0 for i in self.generations}, {i: 0.0 for i in self.generations}
        self.seek_frame = None
        self.loops = {i: self._pad(i).get("loop", False) for i in self.generations}
        self.started = {i: 0.0 for i in self.generations}
        self.next_voices, self.retired, self.loop_errors = {}, [], {}
        self.metadata_pool = None
        self.thread = None

    def _pad(self, number):
        return self.source["settings"]["pads"][str(number)]

    def start(self):
        self.thread = threading.Thread(target=self._run, name="sample-pad", daemon=True)
        self.thread.start()
        self.metadata_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pad-metadata")
        self.metadata_pool.submit(self._inspect)
        return self

    def _inspect(self):
        for number in self.generations:
            if self.stopped.is_set():
                break
            if not self._pad(number)["path"]:
                continue
            try:
                info = probe_pad_media(pad_media_path(self._pad(number)["path"]), self.config, video=self.is_video)
                with self.lock:
                    self.metadata.setdefault(number, info)
            except Exception:
                # A duration is optional. Playback reports any real file error.
                continue

    def trigger(self, number):
        if type(number) is not int or not 1 <= number <= SAMPLE_PAD_COUNT:
            raise ValueError("Choose a pad from 1 to 10.")
        if not self._pad(number)["path"]:
            raise ValueError(f"Pad {number} is empty. Load a file in the source settings.")
        with self.lock:
            if self.stopped.is_set():
                raise ValueError("This pad bank is no longer active.")
            self.touched[number] = time.monotonic()
            if self.states[number] in {"starting", "playing"}:
                self.states[number] = "paused"
                return
            if self.states[number] == "paused":
                self.states[number] = "playing"
                self.started[number] = time.monotonic()
                return
            if self.is_video:
                for other in self.generations:
                    if other != number:
                        self._stop_slot(other)
            self.generations[number] += 1
            # One pending command per slot; repeated keys never build a queue.
            self.pending[number] = (self.generations[number], True, 0.0)
            self.positions[number] = 0.0
            self.states[number] = "starting"
            self.started[number] = time.monotonic()
            self.errors.pop(number, None)
            self.loop_errors.pop(number, None)
        self.wakeup.set()

    def _stop_slot(self, number):
        self._discard_next(number)
        self.generations[number] += 1
        self.pending[number] = (self.generations[number], False, 0.0)
        self.positions[number] = 0.0
        if self.seek_frame and self.seek_frame[0] == number:
            self.seek_frame = None
        self.states[number] = "ready" if self._pad(number)["path"] else "empty"
        self.errors.pop(number, None)
        self.loop_errors.pop(number, None)

    def _discard_next(self, number):
        voice = self.next_voices.pop(number, None)
        if voice is not None:
            self.retired.append(voice)

    def set_loop(self, number, enabled):
        if type(number) is not int or number not in self.generations or type(enabled) is not bool:
            raise ValueError("Choose a pad from 1 to 10 and use true or false for looping.")
        with self.lock:
            if self.loops[number] == enabled:
                return
            self.loops[number] = enabled
            self.source["settings"]["pads"][str(number)]["loop"] = enabled
            if number in self.loop_errors:
                self.errors.pop(number, None)
            self.loop_errors.pop(number, None)
            if not enabled:
                self._discard_next(number)
        self.wakeup.set()

    def stop_pad(self, number):
        if type(number) is not int or not 1 <= number <= SAMPLE_PAD_COUNT:
            raise ValueError("Choose a pad from 1 to 10.")
        with self.lock:
            self._stop_slot(number)
        self.wakeup.set()

    def stop_all(self):
        with self.lock:
            for number in self.generations:
                self._stop_slot(number)
        self.wakeup.set()

    def seek(self, number, seconds):
        if type(number) is not int or number not in self.generations:
            raise ValueError("Choose a pad from 1 to 10.")
        if type(seconds) not in (int, float):
            raise ValueError("Seek position must be a finite number of seconds, zero or greater.")
        try:
            seconds = float(seconds)
        except OverflowError as exc:
            raise ValueError("Seek position must be a finite number of seconds, zero or greater.") from exc
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Seek position must be a finite number of seconds, zero or greater.")
        with self.lock:
            if self.stopped.is_set():
                raise ValueError("This pad bank is no longer active.")
            duration = self.metadata.get(number, {}).get("duration")
            if duration is None:
                raise ValueError("This pad's duration is unavailable or still loading.")
            seconds = min(seconds, duration)
            self.touched[number] = time.monotonic()
            if seconds >= duration:
                self._stop_slot(number)
                self.positions[number] = duration
            else:
                self._discard_next(number)
                resume = self.states[number] in {"starting", "playing"}
                old = self.voices.get(number)
                if self.is_video:
                    if old and old[1].last_frame is not None:
                        self.seek_frame = (number, (old[1].last_frame, old[1].width, old[1].height))
                    for other in self.generations:
                        if other != number:
                            self._stop_slot(other)
                self.generations[number] += 1
                self.positions[number] = seconds
                self.pending[number] = (self.generations[number], True, seconds)
                self.states[number] = "starting" if resume else "paused"
                self.errors.pop(number, None)
                self.loop_errors.pop(number, None)
        self.wakeup.set()

    def pull(self):
        samples = np.zeros((960, 2), dtype="<f4")
        with self.lock:
            for number, (generation, decoder) in self.voices.items():
                if generation != self.generations[number] or self.states[number] == "paused":
                    continue
                picture = (decoder.last_frame, decoder.width, decoder.height) if self.is_video and decoder.last_frame is not None else None
                block = decoder.pull()
                if self.loops[number] and decoder.drained and number not in self.loop_errors:
                    if picture is not None:
                        self.seek_frame = (number, picture)
                    following = self.next_voices.get(number)
                    if following is not None and following.ready:
                        self.next_voices.pop(number)
                        self.voices[number] = (generation, following)
                        self.retired.append(decoder)
                        if self.is_video:
                            block = following.pull()
                        else:
                            used = decoder.valid_frames
                            if block is None:
                                block = np.zeros((960, 2), dtype="<f4")
                            tail = following.take(960 - used)
                            block[used:used + len(tail)] = tail
                        decoder = following
                        self.seek_frame = None
                        self.wakeup.set()
                duration = self.metadata.get(number, {}).get("duration")
                self.positions[number] = min(decoder.position, duration) if duration is not None else decoder.position
                if block is not None:
                    samples += block
        return samples

    def video_frame(self):
        with self.lock:
            for number, (generation, voice) in self.voices.items():
                if generation == self.generations[number] and isinstance(voice, VideoVoice) and voice.last_frame is not None:
                    self.seek_frame = None
                    return voice.last_frame, voice.width, voice.height
            if self.seek_frame and self.states[self.seek_frame[0]] in {"starting", "playing", "paused"}:
                return self.seek_frame[1]
        return None

    def _current(self, number, generation):
        return not self.stopped.is_set() and generation == self.generations[number]

    def _switch(self, number, generation, play, start_seconds=0.0):
        with self.lock:
            if not self._current(number, generation):
                return
            old = self.voices.pop(number, None)
        if old:
            old[1].stop()
        if not play:
            return
        with self.lock:
            if not self._current(number, generation):
                return
        decoder = None
        try:
            path = pad_media_path(self._pad(number)["path"])
            if not path.is_file():
                raise ValueError("The media file is missing. Choose it again in source settings.")
            source = copy.deepcopy(self.source)
            source["settings"].update(path=str(path), loop=False)
            try:
                info = probe_pad_media(path, self.config, video=self.is_video)
            except Exception:
                if self.is_video:
                    raise
                # Audio playback remains available if duration inspection fails.
                info = {"duration": None, "has_audio": True}
            with self.lock:
                self.metadata[number] = info
                if not self._current(number, generation):
                    return
                if info["duration"] is not None and start_seconds >= info["duration"]:
                    self.states[number] = "ready"
                    self.positions[number] = info["duration"]
                    self.seek_frame = None
                    return
            if self.is_video:
                decoder = VideoVoice(source, self.config, self.processing, start_seconds=start_seconds, metadata=info)
            else:
                source["kind"] = "audio_file"
                decoder = AudioVoice(source, self.config, self.processing, start_seconds=start_seconds, duration=info["duration"])
                decoder.start()
            if decoder.state == "failed":
                raise ValueError(decoder.error or "The sound could not be started.")
            with self.lock:
                if self._current(number, generation):
                    self.voices[number] = (generation, decoder)
                    if self.states[number] != "paused":
                        self.states[number] = "playing"
                    decoder = None
        except Exception as exc:
            with self.lock:
                if self._current(number, generation):
                    self.states[number] = "failed"
                    self.errors[number] = str(exc)[:1200]
        finally:
            if decoder:
                decoder.stop()

    def _prepare_loops(self):
        for number in self.generations:
            with self.lock:
                current = self.voices.get(number)
                if (self.stopped.is_set() or not self.loops[number] or current is None
                        or not self._current(number, current[0]) or number in self.next_voices
                        or number in self.loop_errors or current[1].state == "failed"):
                    continue
                generation = current[0]
                info = copy.deepcopy(self.metadata.get(number, {}))
            voice = None
            try:
                source = copy.deepcopy(self.source)
                source["settings"].update(path=str(pad_media_path(self._pad(number)["path"])), loop=False)
                if self.is_video:
                    voice = VideoVoice(source, self.config, self.processing, metadata=info)
                else:
                    source["kind"] = "audio_file"
                    voice = AudioVoice(source, self.config, self.processing, duration=info.get("duration")).start()
                with self.lock:
                    if self._current(number, generation) and self.loops[number] and number not in self.next_voices:
                        self.next_voices[number] = voice
                        voice = None
            except Exception as exc:
                with self.lock:
                    if self._current(number, generation):
                        self.loop_errors[number] = str(exc)[:600]
                        self.errors[number] = "Cannot prepare the next repeat: " + str(exc)[:600]
            finally:
                if voice:
                    voice.stop()

    def _reap(self):
        retired = []
        with self.lock:
            for number, (generation, decoder) in list(self.voices.items()):
                following = self.next_voices.get(number)
                if following is not None and following.state == "failed":
                    self.loop_errors[number] = following.error or "The next repeat could not be decoded."
                    self.errors[number] = self.loop_errors[number]
                    self._discard_next(number)
                if self._current(number, generation) and self.states[number] == "paused" and isinstance(decoder, VideoVoice):
                    decoder.prime()
                done = decoder.state == "failed" or decoder.drained
                if done and decoder.state != "failed" and self.loops[number] and number not in self.loop_errors and self._current(number, generation):
                    continue
                if not done:
                    continue
                self.voices.pop(number)
                retired.append(decoder)
                if self._current(number, generation):
                    self.states[number] = "failed" if decoder.state == "failed" or number in self.loop_errors else "ready"
                    self.positions[number] = self.metadata.get(number, {}).get("duration") or decoder.position
                    if self.seek_frame and self.seek_frame[0] == number:
                        self.seek_frame = None
                    if decoder.state == "failed":
                        self.errors[number] = decoder.error or "The sound could not be decoded."
        for decoder in retired:
            decoder.stop()
        with self.lock:
            old, self.retired = self.retired, []
        for decoder in old:
            decoder.stop()

    def _run(self):
        try:
            while not self.stopped.is_set():
                self.wakeup.wait(.025)
                self.wakeup.clear()
                with self.lock:
                    commands = list(self.pending.items())
                    self.pending.clear()
                for number, (generation, play, position) in commands:
                    self._switch(number, generation, play, position)
                self._reap()
                self._prepare_loops()
        finally:
            with self.lock:
                voices = [decoder for _, decoder in self.voices.values()] + list(self.next_voices.values()) + self.retired
                self.voices.clear()
                self.next_voices.clear()
                self.retired = []
                self.pending.clear()
            if voices:
                with ThreadPoolExecutor(max_workers=min(8, len(voices))) as workers:
                    list(workers.map(lambda decoder: decoder.stop(), voices))

    def stop(self):
        self.stopped.set()
        self.wakeup.set()
        if self.thread:
            self.thread.join(timeout=8)
        if self.metadata_pool:
            self.metadata_pool.shutdown(wait=True, cancel_futures=True)
        self.state = "stopped"

    def status(self):
        with self.lock:
            result = []
            for number in self.generations:
                duration = self.metadata.get(number, {}).get("duration")
                position = self.positions[number]
                result.append({"number": number, "state": self.states[number], "error": self.errors.get(number, ""),
                               "position": position, "duration": duration, "remaining": max(0, duration - position) if duration is not None else None,
                               "seekable": duration is not None, "touched": self.touched[number], "started": self.started[number],
                               "loop": self.loops[number], "title": self.metadata.get(number, {}).get("title", ""),
                               "artist": self.metadata.get(number, {}).get("artist", ""),
                               "has_audio": self.metadata.get(number, {}).get("has_audio", False)})
            return result

    @property
    def error(self):
        with self.lock:
            return " · ".join(f"Pad {number}: {error}" for number, error in self.errors.items())[-1200:]
