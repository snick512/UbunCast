"""Small metadata reads and an audio playback position on the shared mixer clock."""

import json
import math
import subprocess

import numpy as np

from .sources import Decoder, audio_command


def probe_pad_media(path, config, *, video=False):
    result = subprocess.run([config["encoder"]["ffprobe"], "-v", "error", "-show_entries",
                             "stream=codec_type,duration:stream_tags=title,artist:format=duration:format_tags=title,artist", "-of", "json", str(path)],
                            capture_output=True, timeout=5, check=False)
    if result.returncode:
        raise ValueError("Cannot read this media. Check the file and its codecs.")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    kind = "video" if video else "audio"
    selected = next((stream for stream in streams if stream.get("codec_type") == kind), None)
    if selected is None:
        raise ValueError(f"Choose a file containing {kind}.")
    duration = None
    for value in (selected.get("duration"), data.get("format", {}).get("duration")):
        try:
            seconds = float(value)
            if math.isfinite(seconds) and seconds > 0:
                duration = seconds
                break
        except (TypeError, ValueError):
            pass
    tags = {key.lower(): value for group in (selected.get("tags", {}), data.get("format", {}).get("tags", {}))
            for key, value in group.items()}
    return {"duration": duration, "has_audio": any(s.get("codec_type") == "audio" for s in streams),
            "title": clean_tag(tags.get("title", "")), "artist": clean_tag(tags.get("artist", ""))}


def clean_tag(value):
    if not isinstance(value, str):
        return ""
    return " ".join("".join(char if ord(char) >= 32 and ord(char) != 127 else " " for char in value).split())[:512]


class AudioVoice(Decoder):
    def __init__(self, source, config, plan, *, start_seconds=0, duration=None):
        self.position, self.duration = start_seconds, duration
        self.pending_audio = np.empty((0, 2), dtype="<f4")
        self.valid_frames = 0
        command = audio_command(source, config, plan, paced=False, start_seconds=start_seconds)
        super().__init__(command, 960 * 2 * 4, audio=True, buffered=True, keep_partial=True)

    def take(self, count):
        chunks, remaining = [], count
        while remaining:
            if not len(self.pending_audio):
                block = super().pull()
                if block is None:
                    break
                self.pending_audio = block
            used = min(remaining, len(self.pending_audio))
            chunks.append(self.pending_audio[:used])
            self.pending_audio = self.pending_audio[used:]
            remaining -= used
        self.position += (count - remaining) / 48000
        if self.duration is not None:
            self.position = min(self.position, self.duration)
        return np.concatenate(chunks) if chunks else np.empty((0, 2), dtype="<f4")

    def pull(self):
        chunk = self.take(960)
        self.valid_frames = len(chunk)
        if not self.valid_frames:
            return None
        block = np.zeros((960, 2), dtype="<f4")
        block[:self.valid_frames] = chunk
        return block

    @property
    def drained(self):
        return super().drained and not len(self.pending_audio)

    @property
    def ready(self):
        return bool(len(self.pending_audio)) or super().ready
