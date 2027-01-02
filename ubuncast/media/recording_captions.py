"""Live Whisper transcription of remote audio, with timestamped final embedding.

A separate bounded decoder cannot interrupt the original recording. The source
is the authenticated FLV feed, never a microphone or a studio mix.
"""
import copy
import math
import os
import queue
import subprocess
import threading
from pathlib import Path

from ..process import run_bounded
import re
import shutil
import tempfile
import time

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


MAX_CUES = 20000
MAX_CUE_CHARS = 512


def clean_cue(value):
    if not isinstance(value, dict) or not isinstance(value.get("text"), str):
        return None
    start, end = value.get("start"), value.get("end")
    if (type(start) not in (int, float) or type(end) not in (int, float)
            or not 0 <= start < end <= 7 * 86400):
        return None
    # Collapse line breaks, remove markup/ASS syntax and reject injected SRT timing arrows.
    text = re.sub(r"[<>\\{}\x00-\x1f\x7f]", " ", value["text"][:MAX_CUE_CHARS])
    text = " ".join(text.split()).replace("-->", "→")
    return {"start": start, "end": end, "text": text} if text else None


class RecordingCaptions:
    def __init__(self, config, directory, folder, cancel=None):
        self.config, self.folder = config, Path(folder)
        self.cancel = cancel if cancel is not None else threading.Event()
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
                                         "-analyzeduration", "1000000", "-probesize", "2097152", "-protocol_whitelist", "pipe", "-max_alloc", "67108864", "-threads", "2", "-f", "flv", "-i", "pipe:0", "-map", "0:a:0",
                                         "-af", "aresample=48000:async=1:first_pts=0", "-ac", "2",
                                         "-f", "f32le", "pipe:1"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0)
        os.set_blocking(self.decoder.stdin.fileno(), False)
        try:
            self.source = CaptionSource({"id": "mobile-recording", "name": "Mobile recording",
                                         "settings": {"caption": settings}}, directory, self.events, 0.0,
                                        config.get("whisper"))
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
                write_pipe(self.decoder, data, self.aborting)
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
                cue = clean_cue(value)
                if cue and len(self.cues) < MAX_CUES:
                    self.cues.append(cue)
                elif cue:
                    self.warning = "Caption cue limit reached; raw recording is unaffected."
            elif kind == "end" and value.get("error"):
                self.warning = "Live Whisper failed or is unavailable; check Settings → Whisper and the caption model."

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
            self.aborting.set()
            if self.decoder.poll() is None:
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

    def check_space(self, folder, extra=0):
        reserve = self.config["remote_recording"]["min_free_mb"] * 1024**2
        if shutil.disk_usage(folder).free < reserve + extra:
            raise RuntimeError("Not enough free disk space for caption export.")
        if getattr(self, "cancel", None) is not None and self.cancel.is_set():
            raise RuntimeError("Caption export cancelled.")

    def embed(self, file, start, end):
        """Clip cues to one step; keep original bytes on any export failure."""
        file = Path(file)
        if (file.is_symlink() or not file.is_file() or
                not re.fullmatch(r"Mobile-\d+\.(mkv|mp4)", file.name)
                or not math.isfinite(start) or not math.isfinite(end) or not 0 <= start < end):
            raise ValueError("Invalid recording step.")
        cues = []
        for raw in self.cues[:MAX_CUES]:
            cue = clean_cue(raw)
            if not cue:
                continue
            a, b = max(start, cue["start"]), min(end, cue["end"])
            if b > a:
                cues.append(f"{len(cues)+1}\n{srt_time(a-start)} --> {srt_time(b-start)}\n{cue['text']}\n")
        if not cues:
            return
        subtitle = file.with_suffix(".srt")
        if subtitle.is_symlink():
            raise ValueError("Refusing a symbolic-link subtitle path.")
        content = "\n".join(cues).encode("utf-8")
        self.check_space(file.parent, len(content))
        # Private, unique output; replace the sidecar atomically instead of following links.
        with tempfile.TemporaryDirectory(prefix=".captions-", dir=file.parent) as work:
            temporary = Path(work) / "captions.srt"
            with temporary.open("xb") as handle:
                handle.write(content)
            temporary.chmod(0o600)
            temporary.replace(subtitle)
            r = self.config["remote_recording"]
            if r["captions"] == "sidecar":
                return
            self.check_space(file.parent, file.stat().st_size)
            ffmpeg = self.config["encoder"]["ffmpeg"]
            temp = Path(work) / ("output" + file.suffix)
            demuxer = "mov" if file.suffix == ".mp4" else "matroska"
            cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
                   "-max_alloc", "67108864", "-protocol_whitelist", "file", "-threads", "2",
                   "-max_pixels", "8388608", "-f", demuxer, "-i", file.name]
            if r["captions"] == "burn":
                probe = run_bounded([self.config["encoder"]["ffprobe"], "-v", "error",
                                        "-protocol_whitelist", "file", "-f", demuxer, "-select_streams", "v:0",
                                        "-show_entries", "stream=codec_type", "-of", "csv=p=0", file.name],
                                    cwd=file.parent, timeout=10, check=True)
                burn = b"video" in probe.stdout
            else:
                burn = False
            if burn:
                alignment = {"bottom": 2, "center": 5, "top": 8}[r["caption_position"]]
                vf = f"subtitles={subtitle.name}:force_style='Alignment={alignment},Fontsize={r['caption_size']}'"
                cmd += ["-map", "0:v:0", "-map", "0:a?", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
                        "-threads", "2", "-filter_threads", "1", "-crf", str(self.config["encoder"]["crf"]), "-c:a", "copy"]
            else:
                cmd += ["-protocol_whitelist", "file", "-f", "srt", "-i", subtitle.name, "-map", "0", "-map", "1:0", "-c", "copy",
                        "-c:s", "mov_text" if file.suffix == ".mp4" else "srt", "-metadata:s:s:0", "title=Live captions"]
            process = subprocess.Popen(cmd + [str(temp.resolve())], cwd=file.parent,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 180
                while process.poll() is None:
                    self.check_space(file.parent)
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Caption export timed out.")
                    time.sleep(.25)
                self.check_space(file.parent)
                if process.returncode or not temp.is_file() or not temp.stat().st_size:
                    raise RuntimeError("Caption output failed or is empty.")
                temp.chmod(0o600)
                temp.replace(file)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
