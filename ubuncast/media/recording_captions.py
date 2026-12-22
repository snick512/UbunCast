"""Live Whisper transcription of remote audio, with timestamped final embedding.

A separate bounded decoder cannot interrupt the original recording. The source
is the authenticated FLV feed, never a microphone or a studio mix.
"""
import copy
import queue
import subprocess
import threading
from pathlib import Path
import re

import numpy as np

from ..config import CAPTION_DEFAULTS
from .captions import CaptionSource
from .recording import finish_process, write_pipe


def srt_time(seconds):
    ms = max(0, round(seconds * 1000))
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


class RecordingCaptions:
    def __init__(self, config, directory, folder):
        self.config, self.folder = config, Path(folder)
        r = config["remote_recording"]
        settings = copy.deepcopy(CAPTION_DEFAULTS)
        settings.update(model=r["caption_model"], language=r["caption_language"], allow_download=r["caption_download"],
                        device=r["caption_device"], input="program")
        self.events = queue.Queue(maxsize=256)
        self.cues = []
        self.warning = ""
        self.stopping = threading.Event()
        self.aborting = threading.Event()
        self.pending = queue.Queue(maxsize=32)
        self.decoder = subprocess.Popen([config["encoder"]["ffmpeg"], "-hide_banner", "-loglevel", "error", "-nostdin",
                                         "-analyzeduration", "1000000", "-probesize", "2097152", "-f", "flv", "-i", "pipe:0", "-map", "0:a:0",
                                         "-af", "aresample=48000:async=1:first_pts=0", "-ac", "2",
                                         "-f", "f32le", "pipe:1"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0)
        import os
        os.set_blocking(self.decoder.stdin.fileno(), False)
        try:
            self.source = CaptionSource({"id": "mobile-recording", "name": "Mobile recording",
                                         "settings": {"caption": settings}}, directory, self.events, 0.0)
        except Exception:
            finish_process(self.decoder)
            self.decoder.stdout.close()
            raise
        self.writer = threading.Thread(target=self.write, daemon=True, name="mobile-caption-input")
        self.reader = threading.Thread(target=self.read, daemon=True, name="mobile-caption-audio")
        self.writer.start()
        self.reader.start()

    def offer(self, data):
        if self.stopping.is_set():
            return
        try:
            self.pending.put_nowait(data)
        except queue.Full:
            self.warning = "Live caption decoder fell behind; recording is unaffected. Captions may be incomplete."
            self.aborting.set()
            self.stopping.set()

    def write(self):
        try:
            while not self.stopping.is_set() or not self.pending.empty():
                try:
                    data = self.pending.get(timeout=.1)
                except queue.Empty:
                    continue
                # A separate stop event lets queued audio finish on a normal stop.
                if self.aborting.is_set():
                    break
                write_pipe(self.decoder, data, threading.Event())
        except Exception:
            self.warning = "Remote audio decoding stopped; raw recording is unaffected."
            self.stopping.set()
        finally:
            try:
                self.decoder.stdin.close()
            except OSError:
                pass

    def collect(self):
        while True:
            try:
                kind, _, value = self.events.get_nowait()
            except queue.Empty:
                return
            if kind == "cue":
                self.cues.append(value)
            elif kind == "end" and value.get("error"):
                self.warning = "Live Whisper failed or is unavailable; check the caption model and install the captions extra."

    def read(self):
        block_size = 960 * 2 * 4
        pending = bytearray()
        index = 0
        try:
            while chunk := self.decoder.stdout.read(block_size):
                pending.extend(chunk)
                while len(pending) >= block_size:
                    data = bytes(pending[:block_size])
                    del pending[:block_size]
                    if self.source.state == "loading":
                        self.warning = self.warning or "Whisper was loading at the beginning; early captions may be missing."
                    self.source.offer(np.frombuffer(data, dtype="<f4").reshape(960, 2), index * .02)
                    index += 1
                    self.collect()
        except OSError:
            pass

    def finish(self):
        self.stopping.set()
        self.writer.join(6)
        if self.writer.is_alive():
            self.decoder.kill()
            self.writer.join(2)
        finish_process(self.decoder)
        self.reader.join(3)
        self.decoder.stdout.close()
        self.source.stop()
        self.source.thread.join(15)
        self.collect()
        if self.source.error or self.source.dropped:
            self.warning = "Live captions are incomplete; check Whisper settings and processor capacity."
        if not self.cues and not self.warning:
            self.warning = "No speech captions were produced."

    def embed(self, file, start, end):
        """Clip each cue to the FFmpeg segment's time range. Keep the original on error."""
        cues = []
        for cue in self.cues:
            a, b = max(start, cue["start"]), min(end, cue["end"])
            if b > a:
                # Do not let recognized speech inject subtitle markup or SRT syntax.
                text = re.sub(r"[<>\x00]", "", cue["text"]).replace("{", "(").replace("}", ")")
                cues.append(f"{len(cues)+1}\n{srt_time(a-start)} --> {srt_time(b-start)}\n{text}\n")
        if not cues:
            return
        file = Path(file)
        subtitle = file.with_suffix(".srt")
        subtitle.write_text("\n".join(cues), encoding="utf-8")
        r = self.config["remote_recording"]
        if r["captions"] == "sidecar":
            return
        ffmpeg = self.config["encoder"]["ffmpeg"]
        temp = file.with_name("." + file.stem + ".captioned" + file.suffix)
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", file.name]
        if r["captions"] == "burn":
            probe = subprocess.run([self.config["encoder"]["ffprobe"], "-v", "error", "-select_streams", "v:0",
                                    "-show_entries", "stream=codec_type", "-of", "csv=p=0", file.name],
                                   cwd=file.parent, capture_output=True, timeout=10, check=True)
            burn = b"video" in probe.stdout
        else:
            burn = False
        if burn:
            alignment = {"bottom": 2, "center": 5, "top": 8}[r["caption_position"]]
            vf = f"subtitles={subtitle.name}:force_style='Alignment={alignment},Fontsize={r['caption_size']}'"
            cmd += ["-map", "0:v:0", "-map", "0:a?", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", str(self.config["encoder"]["crf"]), "-c:a", "copy"]
        else:
            cmd += ["-i", subtitle.name, "-map", "0", "-map", "1:0", "-c", "copy",
                    "-c:s", "mov_text" if file.suffix == ".mp4" else "srt", "-metadata:s:s:0", "title=Live captions"]
        try:
            subprocess.run(cmd + [temp.name], cwd=file.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=180, check=True)
            if not temp.stat().st_size:
                raise RuntimeError("Caption output is empty.")
            temp.replace(file)
        finally:
            temp.unlink(missing_ok=True)
