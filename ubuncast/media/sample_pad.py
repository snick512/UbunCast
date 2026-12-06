"""Triggered, bounded file playback mixed as one ordinary audio source."""

from concurrent.futures import ThreadPoolExecutor
import copy
from pathlib import Path
import threading

import numpy as np

from ..config import SAMPLE_PAD_COUNT
from .sources import Decoder, audio_command
from .video_pad import VideoVoice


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
        self.thread = None

    def _pad(self, number):
        return self.source["settings"]["pads"][str(number)]

    def start(self):
        self.thread = threading.Thread(target=self._run, name="sample-pad", daemon=True)
        self.thread.start()
        return self

    def trigger(self, number):
        if type(number) is not int or not 1 <= number <= SAMPLE_PAD_COUNT:
            raise ValueError("Choose a pad from 1 to 10.")
        if not self._pad(number)["path"]:
            raise ValueError(f"Pad {number} is empty. Load a file in the source settings.")
        with self.lock:
            if self.stopped.is_set():
                raise ValueError("This pad bank is no longer active.")
            if self.states[number] in {"starting", "playing"}:
                self.states[number] = "paused"
                return
            if self.states[number] == "paused":
                self.states[number] = "playing"
                return
            if self.is_video:
                for other in self.generations:
                    if other != number:
                        self._stop_slot(other)
            self.generations[number] += 1
            # One pending command per slot; repeated keys never build a queue.
            self.pending[number] = (self.generations[number], True)
            self.states[number] = "starting"
            self.errors.pop(number, None)
        self.wakeup.set()

    def _stop_slot(self, number):
        self.generations[number] += 1
        self.pending[number] = (self.generations[number], False)
        self.states[number] = "ready" if self._pad(number)["path"] else "empty"
        self.errors.pop(number, None)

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

    def pull(self):
        samples = np.zeros((960, 2), dtype="<f4")
        with self.lock:
            for number, (generation, decoder) in self.voices.items():
                if generation != self.generations[number] or self.states[number] == "paused":
                    continue
                block = decoder.pull()
                if block is not None:
                    samples += block
        return samples

    def video_frame(self):
        with self.lock:
            for number, (generation, voice) in self.voices.items():
                if generation == self.generations[number] and isinstance(voice, VideoVoice) and voice.last_frame is not None:
                    return voice.last_frame, voice.width, voice.height
        return None

    def _current(self, number, generation):
        return not self.stopped.is_set() and generation == self.generations[number]

    def _switch(self, number, generation, play):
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
            path = Path(self._pad(number)["path"]).expanduser().resolve()
            if not path.is_file():
                raise ValueError("The media file is missing. Choose it again in source settings.")
            source = copy.deepcopy(self.source)
            source["settings"].update(path=str(path), loop=False)
            if self.is_video:
                decoder = VideoVoice(source, self.config, self.processing)
            else:
                source["kind"] = "audio_file"
                command = audio_command(source, self.config, self.processing, paced=False)
                # Keep the last partial 20 ms block, including very short sounds.
                index = command.index("-af") + 1
                command[index] += ",apad=pad_len=960"
                decoder = Decoder(command, 960 * 2 * 4, audio=True, buffered=True)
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

    def _reap(self):
        retired = []
        with self.lock:
            for number, (generation, decoder) in list(self.voices.items()):
                done = decoder.state == "failed" or decoder.drained
                if not done:
                    continue
                self.voices.pop(number)
                retired.append(decoder)
                if self._current(number, generation):
                    self.states[number] = "failed" if decoder.state == "failed" else "ready"
                    if decoder.state == "failed":
                        self.errors[number] = decoder.error or "The sound could not be decoded."
        for decoder in retired:
            decoder.stop()

    def _run(self):
        try:
            while not self.stopped.is_set():
                self.wakeup.wait(.025)
                self.wakeup.clear()
                with self.lock:
                    commands = list(self.pending.items())
                    self.pending.clear()
                for number, (generation, play) in commands:
                    self._switch(number, generation, play)
                self._reap()
        finally:
            with self.lock:
                voices = [decoder for _, decoder in self.voices.values()]
                self.voices.clear()
                self.pending.clear()
            if voices:
                with ThreadPoolExecutor(max_workers=len(voices)) as workers:
                    list(workers.map(lambda decoder: decoder.stop(), voices))

    def stop(self):
        self.stopped.set()
        self.wakeup.set()
        if self.thread:
            self.thread.join(timeout=8)
        self.state = "stopped"

    def status(self):
        with self.lock:
            return [{"number": number, "state": self.states[number], "error": self.errors.get(number, "")}
                    for number in self.generations]

    @property
    def error(self):
        with self.lock:
            return " · ".join(f"Pad {number}: {error}" for number, error in self.errors.items())[-1200:]
