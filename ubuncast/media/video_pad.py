"""One-shot video and soundtrack driven by the shared 20 ms audio clock."""

import copy
import math

import numpy as np

from .sources import Decoder, audio_command, video_command
from .pad_timing import probe_pad_media


class VideoVoice:
    def __init__(self, source, config, plan, *, start_seconds=0, metadata=None):
        metadata = metadata or probe_pad_media(source["settings"]["path"], config, video=True)
        self.duration = metadata["duration"]
        self.offset = start_seconds
        self.fps, self.position, self.frame_index = config["video"]["fps"], start_seconds, -1
        self.started, self.done, self.last_frame = False, False, None
        source = copy.deepcopy(source)
        source["kind"] = "video_file"
        source["settings"]["loop"] = False
        command, self.width, self.height = video_command(source, config, paced=False, start_seconds=start_seconds)
        self.video = Decoder(command, self.width * self.height * 3, buffered=True)
        self.audio = None
        if metadata["has_audio"] and source["settings"]["media_audio"]:
            source["kind"] = "audio_file"
            command = audio_command(source, config, plan, paced=False, start_seconds=start_seconds)
            command[command.index("-af") + 1] += ",apad=pad_len=960"
            self.audio = Decoder(command, 960 * 2 * 4, audio=True, buffered=True)
        try:
            self.video.start()
            if self.audio:
                self.audio.start()
        except Exception:
            self.stop()
            raise

    def prime(self):
        """Show the seek target while paused without consuming any soundtrack."""
        if self.done or self.state == "failed":
            return False
        if not self.started:
            if self.video.drained:
                self.done, self.last_frame = True, None
                return False
            if not self.video.ready or (self.audio and not self.audio.ready and not self.audio.drained):
                return False
            frame = self.video.pull()
            if frame is None:
                return False
            self.frame_index, self.last_frame = 0, frame
            self.started = True
        return True

    @property
    def ready(self):
        return self.prime()

    def pull(self):
        silence = np.zeros((960, 2), dtype="<f4")
        if not self.prime():
            return silence
        # Consume pictures even when hidden or the preview is disabled. The
        # compositor only reads the retained image; it never advances playback.
        target = math.floor((self.position - self.offset + 1e-8) * self.fps)
        while self.frame_index < target:
            frame = self.video.pull()
            if frame is None:
                if self.video.drained:
                    self.done, self.last_frame = True, None
                return silence
            self.frame_index += 1
            self.last_frame = frame
        if self.audio:
            samples = self.audio.pull()
            if samples is None and not self.audio.drained:
                return silence
        else:
            samples = None
        self.position += .02
        return samples if samples is not None else silence

    @property
    def state(self):
        if self.video.state == "failed" or (self.audio and self.audio.state == "failed"):
            return "failed"
        return "ended" if self.done else "active" if self.started else "starting"

    @property
    def drained(self):
        return self.done

    @property
    def error(self):
        return self.video.error or (self.audio.error if self.audio else "")

    @property
    def process(self):
        return self.video.process

    def stop(self):
        self.done, self.last_frame = True, None
        self.video.stop()
        if self.audio:
            self.audio.stop()
