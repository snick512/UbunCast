"""Independent FFmpeg encoders fed by the shared live mixer and compositor."""

from __future__ import annotations

from collections import deque
import math
import os
from pathlib import Path
import queue
import subprocess
import threading
import time
from urllib.parse import quote, urlsplit

from .sources import base_command, stop_process
from .frame_buffer import FrameBuffer
from ..security import redact
from ..config import RECORDING_TRACKS
from ..process import bounded_lines


def input_arguments(config, audio_fd, video_fd=None, *, multitrack=False):
    v = config["video"]
    arguments = []
    if video_fd is not None:
        arguments += ["-thread_queue_size", "16", "-probesize", "32", "-analyzeduration", "0",
                      "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{v['width']}x{v['height']}",
                      "-framerate", str(v["fps"]), "-i", f"pipe:{video_fd}"]
    arguments += ["-thread_queue_size", "64", "-probesize", "32", "-analyzeduration", "0",
                  "-f", "f32le", "-ar", "48000", "-ac", "12" if multitrack else "2", "-i", f"pipe:{audio_fd}"]
    if multitrack:
        audio_index = 1 if video_fd is not None else 0
        graph = f"[{audio_index}:a:0]asplit=6" + "".join(f"[mix{number}]" for number in range(6))
        graph += ";" + ";".join(f"[mix{number}]pan=stereo|c0=c{number*2}|c1=c{number*2+1}[track{number}]" for number in range(6))
        arguments += ["-filter_complex", graph]
        if video_fd is not None:
            arguments += ["-map", "0:v:0"]
        else:
            arguments += ["-vn"]
        for index, name in enumerate(RECORDING_TRACKS.values()):
            arguments += ["-map", f"[track{index}]", f"-metadata:s:a:{index}", "title=" + name,
                          f"-metadata:s:a:{index}", "handler_name=" + name,
                          f"-disposition:a:{index}", "default" if index == 0 else "0"]
        return arguments
    if video_fd is not None:
        arguments += ["-map", "0:v:0", "-map", "1:a:0"]
    else:
        arguments += ["-map", "0:a:0", "-vn"]
    return arguments


def video_encoder(config, live=False, replay=False):
    e, fps = config["encoder"], config["video"]["fps"]
    gop = fps * (config["replay"]["segment_seconds"] if replay else e["keyframe_seconds"])
    command = ["-c:v", "libx264", "-threads", "2", "-preset", e["preset"], "-tune", "zerolatency",
               "-pix_fmt", "yuv420p", "-g", str(gop), "-keyint_min", str(gop), "-sc_threshold", "0"]
    if live:
        bitrate = str(e["video_kbps"]) + "k"
        command += ["-b:v", bitrate, "-maxrate", bitrate, "-bufsize", str(e["video_kbps"] * 2) + "k"]
    else:
        command += ["-crf", str(e["crf"])]
    return command


def build_output_command(kind, config, audio_fd, video_fd=None, destination=None):
    multitrack = kind == "record" and config["recording"]["multitrack"]
    command = base_command(config) + ["-y"] + input_arguments(config, audio_fd, video_fd, multitrack=multitrack)
    if multitrack:
        command += ["-threads:a", "1"]
    e = config["encoder"]
    if kind in {"rtmp", "replay", "record"} and video_fd is not None:
        command += video_encoder(config, live=kind == "rtmp", replay=kind == "replay")
    if kind == "icecast":
        c = config["icecast"]
        codec, fmt, content = {"mp3": ("libmp3lame", "mp3", "audio/mpeg"),
                               "opus": ("libopus", "ogg", "audio/ogg"),
                               "aac": ("aac", "adts", "audio/aac")}[c["codec"]]
        url = f"icecast://{quote(c['username'], safe='')}:{quote(c['password'], safe='')}@{c['host']}:{c['port']}/{quote(c['mount'].lstrip('/'), safe='/')}"
        if c["tls"]:
            # FFmpeg TLS defaults differ by build. Require peer verification
            # rather than treating an encrypted socket as authenticated.
            command += ["-tls_verify", "1", "-verifyhost", c["host"]]
        command += ["-c:a", codec, "-b:a", f"{c['bitrate_kbps']}k", "-content_type", content,
                    "-ice_name", c["name"], "-ice_description", c["description"], "-ice_genre", c["genre"],
                    "-ice_url", c["website"], "-ice_public", str(int(c["public"])),
                    "-tls", str(int(c["tls"])), "-rw_timeout", str(c["connect_timeout"] * 1_000_000), "-f", fmt, url]
    elif kind == "record" and video_fd is None:
        codec = "flac" if multitrack else {"flac": "flac", "wav": "pcm_s24le", "mp3": "libmp3lame"}[config["recording"]["audio_format"]]
        command += ["-c:a", codec]
        if codec == "libmp3lame":
            command += ["-b:a", f"{e['audio_kbps']}k"]
        if multitrack:
            command += ["-f", "matroska"]
        command += [str(destination)]
    else:
        command += ["-c:a", "aac", "-b:a", f"{e['audio_kbps']}k", "-ar", "48000"]
        if kind == "rtmp":
            r = config["rtmp"]
            url = r["url"].rstrip("/") + ("/" + r["key"].lstrip("/") if r["key"] else "")
            endpoint = urlsplit(r["url"])
            if endpoint.scheme == "rtmps":
                command += ["-tls_verify", "1", "-verifyhost", endpoint.hostname]
            command += ["-rw_timeout", str(r["connect_timeout"] * 1_000_000), "-f", "flv", "-flvflags", "no_duration_filesize", url]
        elif kind == "replay":
            directory = Path(destination)
            command += ["-f", "segment", "-segment_time", str(config["replay"]["segment_seconds"]),
                        "-reset_timestamps", "1", "-segment_format", "mpegts", "-segment_list_type", "csv",
                        "-segment_list_size", "8", "-segment_list_flags", "+live",
                        "-segment_list", str(directory / "index.csv"), str(directory / "part-%09d.ts")]
        else:
            if config["recording"]["format"] == "mp4":
                command += ["-movflags", "+faststart"]
            command += [str(destination)]
    # Options apply to the output immediately before its URL.
    return command[:-1] + ["-progress", "pipe:1", "-stats_period", "0.5"] + command[-1:]


class Output:
    def __init__(self, kind, config, destination=None):
        self.kind, self.config, self.destination = kind, config, destination
        self.identifier = kind
        self.multitrack = kind == "record" and config["recording"]["multitrack"]
        self.has_video = kind != "icecast" and not config[
            {"rtmp": "rtmp", "record": "recording", "replay": "replay"}.get(kind, "recording")]["audio_only"]
        self.network = kind in {"rtmp", "icecast"}
        self.buffer_seconds = config[kind]["buffer_seconds"] if self.network else 0
        self.audio = queue.Queue(maxsize=math.ceil(self.buffer_seconds * 50) if self.network else 75)
        if self.network and self.has_video:
            # Store at most 32 MiB of distinct pictures (or one large frame).
            # Repeated-frame runs keep the complete video timeline during a
            # short stall without allocating seconds of uncompressed pictures.
            frame_bytes = config["video"]["width"] * config["video"]["height"] * 3
            image_limit = max(1, min(8, 32 * 1024 * 1024 // frame_bytes))
            self.video = FrameBuffer(math.ceil(self.buffer_seconds * config["video"]["fps"]), image_limit)
        else:
            self.video = queue.Queue(maxsize=8)
        self.errors = deque(maxlen=12)
        self.state = "starting"
        self.process = None
        self.stopping = threading.Event()
        self.finished = threading.Event()
        self.writers = []
        self.readers = []
        self.elapsed = 0.0
        self.started_at = time.monotonic()
        self.failure = ""
        self._network_ready = threading.Event()
        self._startup_done = threading.Event()
        # Give FFmpeg a short, aligned sample of both inputs to probe and open
        # the output. Hold subsequent live input until its first progress report
        # confirms the output opened. A slow handshake must not fill raw-video
        # queues, grow memory, or accumulate seconds of broadcast latency.
        self._startup_frames = max(1, math.ceil(config["video"]["fps"] / 10))
        seconds = self._startup_frames / config["video"]["fps"] if self.has_video else 0.1
        self._startup_audio_bytes = round(seconds * 48000) * 2 * 4

    def start(self):
        audio_r, audio_w = os.pipe()
        video_r, video_w = os.pipe() if self.has_video else (None, None)
        read_fds = [audio_r] + ([video_r] if self.has_video else [])
        write_fds = [audio_w] + ([video_w] if self.has_video else [])
        try:
            command = build_output_command(self.kind, self.config, audio_r, video_r, self.destination)
            self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, pass_fds=read_fds, bufsize=0, start_new_session=True)
        except Exception:
            for fd in write_fds:
                os.close(fd)
            self.state = "failed"
            self.finished.set()
            raise
        finally:
            for fd in read_fds:
                os.close(fd)
        for fd, data_queue in [(audio_w, self.audio)] + ([(video_w, self.video)] if self.has_video else []):
            thread = threading.Thread(target=self._write, args=(fd, data_queue), daemon=True, name=f"{self.kind}-pipe")
            self.writers.append(thread)
            thread.start()
        for target, name in ((self._diagnostics, "diagnostics"), (self._progress, "progress")):
            reader = threading.Thread(target=target, name=f"{self.kind}-{name}", daemon=True)
            self.readers.append(reader)
            reader.start()
        threading.Thread(target=self._watch, name=f"{self.kind}-watch", daemon=True).start()
        if self.network:
            threading.Thread(target=self._connection_watch, name=f"{self.kind}-connect", daemon=True).start()
        return self

    def _connection_watch(self):
        timeout = self.config[self.kind]["connect_timeout"]
        if not self._startup_done.wait(timeout) and not self.stopping.is_set():
            service = "RTMP" if self.kind == "rtmp" else "Icecast"
            self._fail(f"{service} connection timed out after {timeout} seconds. Check the server address, ingest port, and publishing credentials.")

    def _write(self, fd, data_queue):
        try:
            while True:
                try:
                    data = data_queue.get(timeout=0.1)
                except queue.Empty:
                    if self.stopping.is_set():
                        break
                    continue
                if data is None:
                    break
                view = memoryview(data)
                while view:
                    count = os.write(fd, view)
                    view = view[count:]
        except (BrokenPipeError, OSError):
            pass
        finally:
            os.close(fd)

    def _diagnostics(self):
        for line in bounded_lines(self.process.stderr):
            self.errors.append(redact(line.decode(errors="replace").strip(), self.config))

    def _progress(self):
        for raw in bounded_lines(self.process.stdout):
            key, _, value = raw.decode(errors="replace").strip().partition("=")
            if key == "out_time_us":
                try:
                    self.elapsed = max(0, int(value) / 1_000_000)
                    self._network_ready.set()
                    self._startup_done.set()
                    if self.state == "starting" and self.elapsed > 0:
                        self.state = "active"
                except ValueError:
                    pass

    def _watch(self):
        code = self.process.wait()
        self.stopping.set()
        self._startup_done.set()
        # Read the final diagnostic before freezing the failure message. Process
        # exit can otherwise race the stderr reader and lose the server's reason.
        for reader in self.readers:
            reader.join(timeout=2)
        if self.state == "stopping" and code == 0 and not self.failure:
            self.state = "stopped"
        else:
            self.state = "failed"
            if not self.failure:
                self.failure = self.error or f"Encoder stopped (exit {code})."
        self.finished.set()

    def offer_audio(self, data):
        if self.network and not self._network_ready.is_set():
            if self._startup_audio_bytes <= 0:
                return
            data = data[:self._startup_audio_bytes]
            self._startup_audio_bytes -= len(data)
        self._offer(self.audio, data)

    def offer_video(self, data):
        if self.has_video:
            if self.network and not self._network_ready.is_set():
                if self._startup_frames <= 0:
                    return
                self._startup_frames -= 1
            self._offer(self.video, data)

    def _offer(self, data_queue, data):
        if self.state not in {"starting", "active"}:
            return
        try:
            data_queue.put_nowait(data)
        except queue.Full:
            if self.process is not None and self.process.poll() is not None:
                return  # The watcher will report the encoder's actual error.
            if self.network:
                media = "audio" if data_queue is self.audio else "video"
                self._fail(f"Stream {media} buffer is full ({self.buffer_seconds:g} seconds of queued media). "
                           "The encoder or upload is not keeping up. Reduce bitrate, resolution or FPS, or use a faster encoder preset.")
            else:
                self._fail("Encoder cannot keep up. Lower resolution / FPS / bitrate or use a faster encoder preset.")

    def _fail(self, message):
        if self.state not in {"starting", "active"}:
            return
        self.failure = message
        self.state = "failed"
        self.stopping.set()
        self._startup_done.set()
        # A failed output never blocks another encoder or the live mix.
        threading.Thread(target=stop_process, args=(self.process,), daemon=True).start()

    def stop(self):
        if self.state not in {"failed", "stopped"}:
            self.state = "stopping"
        self.stopping.set()
        self._startup_done.set()
        # Drain bounded queues, close both inputs, and let FFmpeg finalize files.
        if self.process:
            try:
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.failure = self.failure or "Encoder did not finalize in time. Check the output file."
                stop_process(self.process)
            for thread in self.writers:
                thread.join(timeout=2)
            self.finished.wait(2)
            for thread in self.readers:
                thread.join(timeout=2)
            for handle in (self.process.stdout, self.process.stderr):
                handle.close()

    @property
    def error(self):
        return self.failure or " · ".join(self.errors)[-1500:]

    def status(self):
        status = {"state": self.state, "elapsed": round(self.elapsed, 1), "error": self.error if self.state == "failed" else "",
                  "audio_tracks": 6 if self.multitrack else 1}
        if self.network:
            status.update(buffered_seconds=round(max(self.audio.qsize() * .02,
                          self.video.qsize() / self.config["video"]["fps"] if self.has_video else 0), 2),
                          repeated_video_frames=getattr(self.video, "repeated", 0))
        return status
