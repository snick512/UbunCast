"""Small metadata reads and an audio playback position on the shared mixer clock."""

import json
import math
import subprocess

from .sources import Decoder, audio_command


def probe_pad_media(path, config, *, video=False):
    result = subprocess.run([config["encoder"]["ffprobe"], "-v", "error", "-show_entries",
                             "stream=codec_type,duration:format=duration", "-of", "json", str(path)],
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
    return {"duration": duration, "has_audio": any(s.get("codec_type") == "audio" for s in streams)}


class AudioVoice(Decoder):
    def __init__(self, source, config, plan, *, start_seconds=0, duration=None):
        self.position, self.duration = start_seconds, duration
        command = audio_command(source, config, plan, paced=False, start_seconds=start_seconds)
        # Keep the final partial mixer block, including sub-20 ms sounds.
        command[command.index("-af") + 1] += ",apad=pad_len=960"
        super().__init__(command, 960 * 2 * 4, audio=True, buffered=True)

    def pull(self):
        block = super().pull()
        if block is not None:
            self.position += len(block) / 48000
            if self.duration is not None:
                self.position = min(self.position, self.duration)
        return block
