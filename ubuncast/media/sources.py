"""One bounded decoder per source; audio devices are opened only once."""

from __future__ import annotations

from collections import deque
import os
import subprocess
import threading
import time

import numpy as np

from .dsp import radio_filter
from ..process import bounded_lines


def exact_read(handle, size, *, partial=False):
    data = bytearray()
    while len(data) < size:
        chunk = handle.read(size - len(data))
        if not chunk:
            return bytes(data) if partial and data else None
        data.extend(chunk)
    return bytes(data)


def stop_process(process, timeout=2):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=timeout)


def base_command(config):
    return [config["encoder"]["ffmpeg"], "-hide_banner", "-loglevel", "warning", "-nostdin",
            "-threads", "2", "-filter_threads", "1"]


def audio_command(source, config, plan=None, *, paced=True, start_seconds=0):
    s, kind = source["settings"], source["kind"]
    command = base_command(config)
    if kind in {"microphone", "desktop_audio"}:
        command += ["-f", s["backend"], "-i", s["device"]]
    elif kind == "tone":
        command += ["-re", "-f", "lavfi", "-i", f"sine=frequency={s['frequency']}:sample_rate=48000"]
    elif kind == "audio_file":
        command += (["-re"] if paced else []) + (["-stream_loop", "-1"] if s["loop"] else [])
        command += (["-ss", f"{start_seconds:.6f}"] if start_seconds > 0 else []) + ["-i", s["path"]]
    else:
        raise ValueError("Not an audio source.")
    return command + ["-vn", "-af", radio_filter(s["processing"], config["encoder"]["ffmpeg"], plan), "-ar", "48000", "-ac", "2",
                      "-c:a", "pcm_f32le", "-flush_packets", "1", "-f", "f32le", "pipe:1"]


def video_command(source, config, *, paced=True, start_seconds=0):
    s, kind, v = source["settings"], source["kind"], config["video"]
    command = base_command(config)
    if kind == "camera":
        command += ["-f", "v4l2", "-framerate", str(s["capture_fps"]), "-video_size",
                    f"{s['capture_width']}x{s['capture_height']}", "-i", s["device"]]
    elif kind == "screen":
        command += ["-f", "x11grab", "-framerate", str(v["fps"]), "-video_size",
                    f"{s['capture_width']}x{s['capture_height']}", "-i",
                    f"{s['display']}+{s['capture_x']},{s['capture_y']}"]
    elif kind == "test_pattern":
        command += ["-re", "-f", "lavfi", "-i", f"testsrc2=size={v['width']}x{v['height']}:rate={v['fps']}"]
    elif kind == "video_file":
        command += (["-re"] if paced else []) + (["-stream_loop", "-1"] if s["loop"] else [])
        command += (["-ss", f"{start_seconds:.6f}"] if start_seconds > 0 else []) + ["-i", s["path"]]
    else:
        raise ValueError("Not a video decoder source.")
    width, height = min(s["width"], v["width"]), min(s["height"], v["height"])
    filters = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={v['fps']}"
    return command + ["-an", "-vf", filters, "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"], width, height


class Decoder:
    def __init__(self, command, block_bytes, audio=False, *, buffered=False, keep_partial=False):
        self.command, self.block_bytes, self.audio = command, block_bytes, audio
        self.buffered = buffered
        self.keep_partial = keep_partial
        self.frames = deque(maxlen=8 if audio else 3 if buffered else 1)
        self.lock = threading.Lock()
        self.condition = threading.Condition(self.lock)
        self.frames_read = 0
        self.errors = deque(maxlen=8)
        self.process = None
        self.thread = None
        self.diagnostic_thread = None
        self.stopped = threading.Event()
        self.state = "starting"
        self.overruns = 0
        self.primed = not audio
        self.started = time.monotonic()

    def start(self):
        try:
            self.process = subprocess.Popen(self.command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, bufsize=0, start_new_session=True)
        except OSError as exc:
            self.errors.append(str(exc))
            self.state = "failed"
            return self
        self.thread = threading.Thread(target=self._read, name="source-decoder", daemon=True)
        self.thread.start()
        self.diagnostic_thread = threading.Thread(target=self._errors, name="source-diagnostics", daemon=True)
        self.diagnostic_thread.start()
        return self

    def _errors(self):
        for line in bounded_lines(self.process.stderr):
            self.errors.append(line.decode(errors="replace").strip())

    def _read(self):
        while not self.stopped.is_set():
            data = exact_read(self.process.stdout, self.block_bytes, partial=self.keep_partial)
            if data is None:
                break
            self.state = "active"
            with self.condition:
                while self.buffered and len(self.frames) == self.frames.maxlen and not self.stopped.is_set():
                    self.condition.wait(.1)
                if self.stopped.is_set():
                    break
                if len(self.frames) == self.frames.maxlen and self.audio:
                    self.overruns += 1
                self.frames.append(np.frombuffer(data, dtype="<f4").reshape(-1, 2).copy() if self.audio else data)
                self.frames_read += 1
        if self.buffered and self.stopped.is_set():
            # FFmpeg can flush on SIGTERM. Keep draining its pipe during source
            # shutdown so a full paused buffer cannot block that flush.
            try:
                while self.process.stdout.read(65536):
                    pass
            except (OSError, ValueError):
                pass
        if not self.stopped.is_set():
            self.process.wait()
            self.state = "ended" if self.process.returncode == 0 else "failed"

    def pull(self):
        with self.condition:
            # A short preroll absorbs capture / pipe scheduling jitter instead
            # of inserting silence between the first few real-time packets.
            if self.audio and not self.primed:
                if len(self.frames) < 3 and self.state in {"starting", "active"}:
                    return None
                self.primed = True
            if not self.frames:
                return None
            frame = self.frames.popleft() if self.audio or self.buffered else self.frames[-1]
            self.condition.notify_all()
            return frame

    @property
    def ready(self):
        with self.lock:
            return bool(self.frames) and (not self.audio or len(self.frames) >= 3 or self.state == "ended")

    @property
    def drained(self):
        with self.lock:
            return self.state == "ended" and not self.frames

    def stop(self):
        self.stopped.set()
        with self.condition:
            self.condition.notify_all()
        stop_process(self.process)
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=2)
        if self.diagnostic_thread:
            self.diagnostic_thread.join(timeout=2)
        if self.process:
            for handle in (self.process.stdout, self.process.stderr):
                if handle:
                    handle.close()
        self.state = "stopped"

    @property
    def error(self):
        return " · ".join(self.errors)[-1200:]
