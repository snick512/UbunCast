"""Browser media to classic AVC/AAC FLV, sharing the mobile RTMP input slot."""

import os
import queue
import select
import subprocess
import threading
import time


MIB = 1024 * 1024
FORMATS = {"video/mp4": "mov", "audio/mp4": "mov", "video/webm": "matroska", "audio/webm": "matroska"}


def video_filter(settings, orientation, video_height=None):
    """Return a validated, bounded camera canvas; older publishers keep auto mode."""
    if not isinstance(orientation, str) or orientation not in ("auto", "landscape", "portrait"):
        raise ValueError("Mobile video orientation must be auto, landscape, or portrait.")
    if video_height is not None and (type(video_height) is not int or not 240 <= video_height <= 1080):
        raise ValueError("Mobile video height must be between 240 and 1080 pixels.")
    if orientation == "auto":
        return f"scale=-2:trunc(min(ih\\,{settings['height']})/2)*2"
    height_limit = min(settings["height"], video_height if video_height is not None else settings["height"])
    aspect_w, aspect_h = (16, 9) if orientation == "landscape" else (9, 16)
    multiple = height_limit // (2 * aspect_h) * 2
    width, height = aspect_w * multiple, aspect_h * multiple
    # Fit the whole camera image (never stretch/crop or assume device rotation).
    # Even dimensions keep H.264 compatible; constant framing survives a rotation.
    return (f"scale={width}:{height}:"
            "force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"setsar=1,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black")


def command(settings, mime, audio_only, orientation="auto", video_height=None):
    base = mime.split(";")[0].strip().lower() if isinstance(mime, str) else ""
    if base not in FORMATS or type(audio_only) is not bool:
        raise ValueError("Use MP4 / WebM browser capture with an audio-only or camera mode.")
    framing = video_filter(settings, orientation, video_height)
    result = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-fflags", "+genpts",
              "-analyzeduration", "1000000", "-probesize", "2097152", "-max_alloc", "67108864", "-protocol_whitelist", "pipe",
              "-threads", "2", "-max_pixels", "8388608", "-f", FORMATS[base], "-i", "pipe:0", "-map", "0:a:0"]
    if audio_only:
        result += ["-vn"]
    else:
        result += ["-map", "0:v:0", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
                   "-threads", "2", "-filter_threads", "1", "-pix_fmt", "yuv420p", "-profile:v", "baseline",
                   "-vf", framing, "-r", str(settings["fps"]),
                   "-g", str(settings["fps"] * 2), "-b:v", f"{settings['video_kbps']}k",
                   "-maxrate", f"{settings['video_kbps']}k", "-bufsize", f"{settings['video_kbps'] * 2}k"]
    return result + ["-c:a", "aac", "-b:a", f"{settings['audio_kbps']}k", "-ar", "48000", "-ac", "2",
                     "-max_muxing_queue_size", "256", "-flush_packets", "1", "-f", "flv", "pipe:1"]


class Bridge:
    def __init__(self, relay, mime, audio_only, disconnect, owner=None, orientation="auto", video_height=None):
        args = command(relay.config.snapshot()["mobile"], mime, audio_only, orientation, video_height)
        self.relay, self.disconnect_socket = relay, disconnect
        self.closing, self.aborting, self.done = threading.Event(), threading.Event(), threading.Event()
        self.queue, self.lock = queue.Queue(maxsize=128), threading.Lock()
        self.pending, self.error = 0, ""
        self.failure, self.close_result, self.closed = "", "", False
        self.close_lock = threading.Lock()
        self.settings = relay.config.snapshot()["mobile"]
        self.rate = self.settings["max_upload_mbps"] * 1000000 / 8
        self.credit, self.updated = max(2 * MIB, self.rate * 2), time.monotonic()
        self.source = relay.begin("mobile", self.disconnect, owner=owner)
        self.source.expect_video = not audio_only
        self.source.orientation = "auto" if audio_only else orientation
        try:
            self.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, bufsize=0, start_new_session=True)
            os.set_blocking(self.process.stdin.fileno(), False)
            self.errors = threading.Thread(target=self.drain, daemon=True, name="mobile-encoder-errors")
            self.reader = threading.Thread(target=self.read, daemon=True, name="mobile-flv")
            self.writer = threading.Thread(target=self.write, daemon=True, name="mobile-upload")
            self.errors.start()
            self.reader.start()
            self.writer.start()
        except Exception:
            if hasattr(self, "process"):
                self.process.kill()
                self.process.wait(3)
                for handle in (self.process.stdin, self.process.stdout, self.process.stderr):
                    if not handle.closed:
                        handle.close()
            relay.end(self.source)
            raise

    def offer(self, data):
        if self.closing.is_set() or self.done.is_set() or self.process.poll() is not None:
            raise RuntimeError(self.error or "The mobile encoder has stopped.")
        now = time.monotonic()
        self.credit = min(max(2 * MIB, self.rate * 2), self.credit + (now - self.updated) * self.rate)
        self.updated = now
        if len(data) > self.credit:
            raise ValueError("Mobile upload exceeded its configured rate limit.")
        self.credit -= len(data)
        with self.lock:
            if self.pending + len(data) > 8 * MIB or self.queue.full():
                raise RuntimeError("The mobile upload buffer is full. Reduce quality and reconnect.")
            self.pending += len(data)
            self.queue.put_nowait(data)

    def drain(self):
        try:
            while line := self.process.stderr.readline(2048):
                self.error = self.relay.config.redact(line.decode("utf-8", "replace").strip())
        finally:
            self.process.stderr.close()

    def write(self):
        try:
            while not self.closing.is_set() or not self.queue.empty():
                if self.aborting.is_set() or self.process.poll() is not None:
                    break
                try:
                    data = self.queue.get(timeout=.1)
                except queue.Empty:
                    continue
                with self.lock:
                    self.pending -= len(data)
                view, deadline = memoryview(data), time.monotonic() + 5
                while view:
                    if self.aborting.is_set() or self.process.poll() is not None:
                        return
                    if time.monotonic() > deadline:
                        raise RuntimeError("Mobile encoding could not keep up with the upload.")
                    if select.select([], [self.process.stdin.fileno()], [], .2)[1]:
                        try:
                            size = os.write(self.process.stdin.fileno(), view[:65536])
                            view = view[size:]
                        except BlockingIOError:
                            continue
        except (OSError, RuntimeError) as exc:
            self.failure = self.relay.config.redact(exc)
            self.disconnect()
        finally:
            try:
                self.process.stdin.close()
            except OSError:
                pass

    def exact(self, size):
        data = bytearray()
        while len(data) < size:
            chunk = self.process.stdout.read(size - len(data))
            if not chunk:
                raise EOFError
            data.extend(chunk)
        return bytes(data)

    def read(self):
        try:
            header = self.exact(13)
            if header[:3] != b"FLV" or int.from_bytes(header[5:9], "big") != 9:
                raise ValueError("The mobile encoder produced an invalid FLV header.")
            self.source.write(header)
            while True:
                header = self.exact(11)
                size = int.from_bytes(header[1:4], "big")
                if size > 8 * MIB:
                    raise ValueError("The mobile encoder produced an oversized media packet.")
                self.source.write(header + self.exact(size + 4))
        except EOFError:
            pass
        except (OSError, RuntimeError, ValueError) as exc:
            self.failure = self.relay.config.redact(exc)
        finally:
            self.process.stdout.close()
            self.relay.end(self.source)
            self.done.set()
            if not self.closing.is_set():
                self.disconnect_socket()

    def disconnect(self):
        self.aborting.set()
        self.closing.set()
        if hasattr(self, "process") and self.process.poll() is None:
            self.process.terminate()
        self.disconnect_socket()

    def close(self):
        with self.close_lock:
            if self.closed:
                return self.close_result
            self.close_result = self.finish()
            self.closed = True
            return self.close_result

    def finish(self):
        self.closing.set()
        self.writer.join(6)
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.aborting.set()
            self.process.kill()
            self.process.wait(2)
        self.writer.join(2)
        self.reader.join(12)
        self.errors.join(2)
        self.relay.end(self.source)
        error = "" if self.aborting.is_set() else self.failure or (self.error or "The mobile encoder failed." if self.process.returncode else "")
        if error:
            self.relay.event("Mobile encoder: " + error, "warning")
        return error
