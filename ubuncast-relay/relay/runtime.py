"""Shared encoder, local HLS publication and bounded, retrying S3 delivery."""

import json
import math
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import threading
import time
from urllib.parse import quote
import uuid

from .config import atomic_write
from .media_files import MAX_PLAYLIST_BYTES, read_media_file
from .audience_captions import AudienceCaptions
from .delivery import active_provider, bucket_settings
from .rtmp import Receiver
from .recording import Recordings
from .inputs import Input, FLV_HEADER, tag
from .s3 import Publisher, S3Error, master_playlist, references
from .store import Store


def ffmpeg_command(settings, directory, captions=False):
    t = settings["transcode"]
    window = t["window_segments"]
    if captions:
        options = settings["audience_captions"]
        window += math.ceil((options["delay_seconds"] + options["speech_window"]) / t["segment_seconds"]) + 2
    command = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-y",
               "-analyzeduration", "1000000", "-probesize", "2097152", "-f", "flv", "-i", "pipe:0"]
    if t["mode"] == "audio":
        command += ["-vn", "-map", "0:a:0"]
    else:
        command += ["-map", "0:v:0?", "-map", "0:a:0?", "-c:v", "libx264", "-preset", t["preset"],
                    "-threads", str(t["threads"]), "-filter_threads", "1", "-profile:v", "main", "-pix_fmt", "yuv420p",
                    "-vf", f"scale=-2:trunc(min(ih\\,{t['height']})/2)*2", "-r", str(t["fps"]),
                    "-b:v", f"{t['video_kbps']}k", "-maxrate", f"{t['video_kbps']}k", "-bufsize", f"{t['video_kbps'] * 2}k",
                    "-g", str(t["fps"] * t["segment_seconds"]), "-keyint_min", str(t["fps"] * t["segment_seconds"]),
                    "-sc_threshold", "0", "-force_key_frames", f"expr:gte(t,n_forced*{t['segment_seconds']})"]
    command += ["-c:a", "aac", "-b:a", f"{t['audio_kbps']}k", "-ar", "48000", "-ac", "2",
                "-max_muxing_queue_size", "1024", "-f", "hls", "-hls_segment_type", "fmp4",
                "-hls_time", str(t["segment_seconds"]), "-hls_list_size", str(window),
                "-hls_delete_threshold", str(max(3, t["retention_seconds"] // t["segment_seconds"])),
                "-hls_flags", "delete_segments+temp_file+independent_segments+program_date_time",
                "-hls_fmp4_init_filename", "init.mp4", "-hls_segment_filename", str(directory / "segment_%09d.m4s"),
                str(directory / ("encoder.m3u8" if captions else "stream.m3u8"))]
    return command


class Job:
    def __init__(self, settings, media_root, recordings=None, role="desktop"):
        self.id = uuid.uuid4().hex
        self.directory = media_root / self.id
        self.directory.mkdir(mode=0o700)
        self.started = time.time()
        self.stopped, self.close_lock = threading.Event(), threading.Lock()
        self.closed, self.error = False, ""
        self.recordings = recordings
        self.orientation = "auto"
        options = settings.get("audience_captions", {})
        enabled = options.get("enabled", False) and (role == "mobile" or options["source"] == "all")
        self.captions = None
        self.process = subprocess.Popen(ffmpeg_command(settings, self.directory, enabled), stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, bufsize=0, start_new_session=True)
        os.set_blocking(self.process.stdin.fileno(), False)
        self.reader = threading.Thread(target=self.drain, daemon=True, name="relay-encoder-errors")
        self.reader.start()
        if enabled:
            self.captions = AudienceCaptions(self.directory, {**options, "whisper": settings.get("whisper", {})}, settings["transcode"],
                                              media_root.parent / "whisper-models")

    def drain(self):
        try:
            while line := self.process.stderr.readline(2048):
                text = line.decode("utf-8", "replace").strip()
                if text:
                    self.error = text[-400:]
        finally:
            self.process.stderr.close()

    def write(self, data):
        remaining, deadline = memoryview(data), time.monotonic() + 15
        descriptor = self.process.stdin.fileno()
        while remaining:
            if self.stopped.is_set() or self.process.poll() is not None:
                raise RuntimeError("The encoder stopped receiving media.")
            if time.monotonic() > deadline:
                raise RuntimeError("The encoder could not keep up with the broadcaster.")
            if select.select([], [descriptor], [], .5)[1]:
                try:
                    amount = os.write(descriptor, remaining[:65536])
                    remaining = remaining[amount:]
                except BlockingIOError:
                    continue
        if self.recordings:
            self.recordings.feed(self.id, data)

    def stop(self):
        with self.close_lock:
            if self.closed:
                return
            self.stopped.set()
            if self.recordings:
                self.recordings.stop(self.id)
            try:
                self.process.stdin.close()
            except OSError:
                pass
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(2)
            self.reader.join(2)
            if self.captions:
                self.captions.stop()
            self.closed = True


class Relay:
    def __init__(self, config):
        self.config = config
        self.media = config.directory / "media"
        self.media.mkdir(mode=0o700, exist_ok=True)
        self.store = Store(config.directory, config.values["database"])
        self.lock, self.sync_lock = threading.RLock(), threading.RLock()
        self.route_lock = threading.RLock()
        self.inputs, self.active_input = {}, None
        self.receiver, self.receiver_thread = None, None
        self.job, self.latest = None, None
        self.publisher = None
        self.error, self.delivery_error = "", ""
        self.delivery_state = "disabled"
        self.last_event, self.changed_at = None, int(time.time())
        self.halt = threading.Event()
        self.worker = None
        self.next_delivery, self.delivery_failures = 0, 0
        self.last_good_delivery, self.last_cleanup = 0, 0
        self.recordings = Recordings(config, self.store, self.event)
        self.write_status(self.public_status())

    def event(self, message, level="info"):
        safe = self.config.redact(message)
        identity = (safe, level)
        with self.lock:
            now = time.monotonic()
            if self.last_event and self.last_event[:2] == identity and now - self.last_event[2] < 30:
                return
            self.last_event = (*identity, now)
        self.store.event(safe, level)

    def start(self):
        self.worker = threading.Thread(target=self.maintenance, daemon=True, name="relay-publication")
        self.worker.start()
        if self.config.values["ingest"]["enabled"]:
            self.start_receiver()

    def start_receiver(self):
        with self.lock:
            if self.receiver:
                return
            if not shutil.which("ffmpeg"):
                raise ValueError("Install FFmpeg before starting the receiver.")
            ingest = self.config.values["ingest"]
            self.receiver = Receiver((ingest["host"], ingest["port"]), self)
            self.receiver_thread = threading.Thread(target=self.receiver.serve_forever, daemon=True, name="relay-rtmp")
            self.receiver_thread.start()
            self.changed_at = int(time.time())
        self.event("RTMP receiver is listening.")

    def stop_receiver(self):
        with self.lock:
            receiver, thread = self.receiver, self.receiver_thread
            self.receiver = self.receiver_thread = None
        if receiver:
            receiver.shutdown()
            receiver.close_clients()
            receiver.server_close()
            thread.join(3)
        with self.route_lock:
            sources = list(self.inputs.values())
            for source in sources:
                self.end(source)
                if source.disconnect:
                    source.disconnect()
        self.changed_at = int(time.time())

    def begin(self, role="desktop", disconnect=None, owner=None):
        with self.route_lock:
            with self.lock:
                if role not in {"desktop", "mobile"} or not self.receiver or role in self.inputs:
                    raise RuntimeError("The receiver is unavailable or another broadcaster already occupies this input.")
                if role == "mobile" and (not self.config.values["mobile"]["enabled"] or
                        "desktop" in self.inputs and not self.config.values["mobile"]["priority"]):
                    raise RuntimeError("Mobile takeover is disabled for the current desktop broadcast.")
                source = Input(self, role, disconnect, owner)
                self.inputs[role] = source
            if role == "desktop" and not self.active_input:
                try:
                    self.activate_input(source)
                except Exception:
                    with self.lock:
                        self.inputs.pop(role, None)
                        source.ended = True
                    raise
        self.event(role.title() + " publisher authenticated. Waiting for media.")
        return source

    def activate_input(self, source):
        """Called with route_lock held; a new HLS session avoids codec/timestamp mixing."""
        if self.active_input is source:
            return
        job = Job(self.config.snapshot(), self.media, self.recordings, source.role)
        job.orientation = source.orientation
        try:
            if self.job:
                self.finish_job(self.job)
        except Exception:
            job.stop()
            raise
        source.origin = None
        with self.lock:
            self.active_input = source
            self.job = self.latest = job
            self.error = ""
            self.changed_at = int(time.time())
            self.store.query("INSERT INTO broadcasts VALUES (?, ?, NULL, 0)", (job.id, job.started))
            self.recordings.connect(job.id)
        job.write(FLV_HEADER)
        for kind, body in sorted(source.headers.items()):
            job.write(tag(kind, 0, body))
        self.event(source.role.title() + " input selected for the public broadcast.")

    def end(self, source):
        with self.route_lock:
            if isinstance(source, Job):
                source = self.active_input
            if source is None or source.ended:
                return
            with self.lock:
                source.ended = True
                for subscriber in source.desktop_subscribers:
                    subscriber.close()
                if self.inputs.get(source.role) is source:
                    self.inputs.pop(source.role)
            if self.active_input is source:
                if self.job:
                    self.finish_job(self.job)
                with self.lock:
                    self.active_input = None
                if self.receiver and "desktop" in self.inputs:
                    self.activate_input(self.inputs["desktop"])

    def drop_input(self, role, owner=None):
        with self.lock:
            source = self.inputs.get(role)
            if owner is not None and (source is None or source.owner != owner):
                return
            job = self.job if self.active_input is source and source is not None else None
        if source:
            if job:
                job.stopped.set()  # Wake a blocked writer before waiting for the routing lock.
            self.end(source)
            if source.disconnect:
                source.disconnect()

    def input_state(self):
        with self.lock:
            return {"desktop": "desktop" in self.inputs, "mobile": "mobile" in self.inputs,
                    "active": self.active_input.role if self.active_input else "",
                    "mobile_pending": "mobile" in self.inputs and self.active_input is not self.inputs["mobile"]}

    def finish_job(self, job):
        job.stop()
        with self.lock:
            if self.job is not job:
                return
            self.job = None
            self.changed_at = int(time.time())
            segments = len(list(job.directory.glob("segment_*.m4s")))
            self.store.query("UPDATE broadcasts SET ended=?, segments=? WHERE id=?", (time.time(), segments, job.id))
            if job.process.returncode:
                self.error = self.config.redact(job.error or "The encoder exited before completing the broadcast.")
        self.event(self.error or "Broadcast segment completed. The receiver remains available.",
                   "error" if self.error else "info")

    def public_status(self):
        with self.lock:
            job, receiver = self.job, self.receiver
            # Allow the delayed final HLS window to finish after a captioned
            # publisher disconnects. A new source immediately supersedes it.
            if not job and self.latest and self.latest.captions and not self.halt.is_set():
                grace = self.latest.captions.hold_seconds + max(
                    15, self.config.values["transcode"]["segment_seconds"] * self.config.values["transcode"]["window_segments"])
                if time.time() - self.changed_at < grace:
                    job = self.latest
            live = False
            if job:
                playlist = job.directory / "stream.m3u8"
                try:
                    live = playlist.is_file() and (
                        (job.closed and job is not self.job) or
                        time.time() - playlist.stat().st_mtime < max(15, self.config.values["transcode"]["segment_seconds"] * 4))
                except OSError:
                    pass
            caption_track = bool(live and job.captions)
            return {"live": live, "updated_at": int(time.time()) // 5 * 5 if live else self.changed_at,
                    "session": job.id if live else "", "captions": caption_track,
                    "video_orientation": job.orientation if live else "auto",
                    "caption_state": job.captions.state() if caption_track else "off",
                    "title": self.config.values["viewer"]["title"],
                    "state": "live" if live else "receiving" if job or self.inputs else "listening" if receiver else "offline"}

    def write_status(self, status):
        text = json.dumps(status, separators=(",", ":"))
        path = self.media / "live.json"
        if not path.exists() or path.read_text() != text:
            atomic_write(path, text)

    def viewer_config(self, absolute=False):
        settings = self.config.snapshot()
        bucket = bucket_settings(settings)
        if bucket:
            base = bucket["public_base_url"].rstrip("/") + "/" + quote(bucket["prefix"], safe="/")
        else:
            base = (settings["server"]["public_url"].rstrip("/") if absolute else "") + "/media"
        viewer = settings["viewer"]
        return {"title": viewer["title"], "description": viewer["description"], "theme": viewer["theme"],
                "accent": viewer["accent"], "source_url": base + "/live.m3u8", "status_url": base + "/live.json",
                "audio_only": settings["transcode"]["mode"] == "audio",
                "analytics_url": settings["server"]["public_url"].rstrip("/") + "/api/visit" if viewer["analytics"] else ""}

    def state(self, search=""):
        result = self.public_status()
        with self.lock:
            result.update({"receiver_running": self.receiver is not None, "error": self.error,
                           "delivery": self.delivery_state, "delivery_error": self.delivery_error,
                           "delivery_provider": active_provider(self.config.values),
                           "last_delivery": self.last_good_delivery, "uptime": int(time.time() - self.job.started) if self.job else 0,
                           "stats": self.store.stats(), "events": self.store.events(search),
                           "recording": self.recordings.state(),
                           "inputs": self.input_state(),
                           "audience_captions": self.job.captions.state() if self.job and self.job.captions else (
                               "disabled" if not self.config.values["audience_captions"]["enabled"] else
                               "source-excluded" if self.active_input and self.active_input.role != "mobile"
                               and self.config.values["audience_captions"]["source"] == "mobile" else "off"),
                           "caption_diagnostics": self.job.captions.diagnostics() if self.job and self.job.captions else None,
                           "viewer": self.viewer_config(absolute=True)})
        return result

    def update(self, candidate):
        with self.sync_lock:
            with self.lock:
                if self.inputs:
                    raise ValueError("Disconnect the broadcaster before changing relay settings.")
                old, was_running = self.config.snapshot(), self.receiver is not None
                if candidate["server"]["host"] != old["server"]["host"] or candidate["server"]["port"] != old["server"]["port"]:
                    raise ValueError("Change the web bind address / port with the serve command after stopping the server.")
            self.stop_receiver()
            try:
                self.config.save(candidate)
                if candidate["ingest"]["enabled"]:
                    self.start_receiver()
            except Exception:
                self.config.save(old)
                if was_running:
                    self.start_receiver()
                raise
            self.publisher = None
            self.next_delivery = self.delivery_failures = 0
            self.last_good_delivery = 0
            self.delivery_state = "disabled" if active_provider(candidate) == "local" else "waiting"
            self.delivery_error = ""
            # Old session files belong to the previous delivery configuration.
            self.latest = None
            self.changed_at = int(time.time())
        self.event("Administrator settings saved.")

    def cleanup_local(self):
        now = time.time()
        retention = self.config.values["transcode"]["retention_seconds"]
        with self.lock:
            protected = self.latest.directory if self.latest else None
        for directory in self.media.iterdir():
            if directory.is_dir() and not directory.is_symlink() and re.fullmatch(r"[a-f0-9]{32}", directory.name):
                files = list(directory.iterdir())
                recent = max((p.stat().st_mtime for p in files if p.exists()), default=directory.stat().st_mtime)
                if directory != protected and now - recent > retention:
                    shutil.rmtree(directory)
        total = sum(p.stat().st_size for p in self.media.rglob("*") if p.is_file())
        if total > self.config.values["transcode"]["max_cache_mb"] * 1024 * 1024:
            with self.lock:
                job = self.job
            if job:
                self.error = "The local media cache reached its configured size limit. Lower bitrate or increase the limit."
                job.stop()
                self.event(self.error, "error")
        with self.lock:
            if self.latest and self.latest.closed and now - self.changed_at > retention:
                self.latest = None
                if self.publisher:
                    self.publisher.protected.clear()

    def maintain_once(self):
        with self.sync_lock:
            settings = self.config.snapshot()
            with self.lock:
                mobile = self.inputs.get("mobile")
            if mobile and (time.monotonic() - mobile.last_media > settings["mobile"]["idle_seconds"] or
                    time.monotonic() - mobile.started > settings["mobile"]["max_minutes"] * 60):
                self.drop_input("mobile")
                self.event("Mobile publisher timed out; returning to the desktop input.", "warning")
            with self.lock:
                latest = self.latest
            if latest and latest.captions:
                latest.captions.publish()
            status = self.public_status()
            text = None
            if latest:
                try:
                    text = read_media_file(latest.directory, "stream.m3u8", MAX_PLAYLIST_BYTES).decode("utf-8")
                    files = references(text)
                    if not all((latest.directory / name).is_file() for name in files):
                        text = None
                    if text:
                        bandwidth = ((settings["transcode"]["video_kbps"] if settings["transcode"]["mode"] == "video" else 0) + settings["transcode"]["audio_kbps"]) * 1200
                        language = settings["audience_captions"]["language"] if latest.captions else None
                        session_master = master_playlist(latest.id, bandwidth, language, relative=True)
                        session_path = latest.directory / "master.m3u8"
                        if not session_path.exists() or read_media_file(latest.directory, session_path.name, MAX_PLAYLIST_BYTES).decode("utf-8") != session_master:
                            atomic_write(session_path, session_master)
                        master = master_playlist(latest.id, bandwidth, language)
                        path = self.media / "live.m3u8"
                        if not path.exists() or read_media_file(self.media, path.name, MAX_PLAYLIST_BYTES).decode("utf-8") != master:
                            atomic_write(path, master)
                except (OSError, ValueError):
                    text = None
            # Advertise the session-specific master only once it and its media
            # have committed. Older viewers still have the global master.
            if text and status["live"] and status["session"] == latest.id:
                status["manifest"] = latest.id + "/master.m3u8"
            else:
                status = {**status, "live": False, "session": "", "captions": False, "caption_state": "off"}
            self.write_status(status)
            now = time.monotonic()
            bucket = bucket_settings(settings)
            if bucket and now >= self.next_delivery:
                if self.publisher is None:
                    self.publisher = Publisher(bucket, self.store, bandwidth=((settings["transcode"]["video_kbps"] if settings["transcode"]["mode"] == "video" else 0) + settings["transcode"]["audio_kbps"]) * 1200)
                try:
                    if text:
                        self.publisher.sync(latest.directory, text, status,
                                            settings["audience_captions"]["language"] if latest.captions else None)
                    else:
                        # An interrupted upload must not advertise live playback.
                        self.publisher.status({**status, "live": False, "session": ""})
                    self.publisher.cleanup()
                    self.delivery_error, self.delivery_failures = "", 0
                    self.delivery_state = "live" if status["live"] and text else "waiting"
                    self.last_good_delivery = time.time()
                    self.next_delivery = now + .5
                except (S3Error, OSError, ValueError) as exc:
                    self.delivery_failures += 1
                    self.next_delivery = time.monotonic() + min(15, 2 ** min(self.delivery_failures, 4))
                    self.delivery_state, self.delivery_error = "error", self.config.redact(exc)
                    self.event(self.delivery_error, "error")
            elif not bucket:
                self.delivery_state, self.delivery_error = "disabled", ""
            if now - self.last_cleanup > 3:
                self.cleanup_local()
                self.recordings.cleanup()
                self.last_cleanup = now

    def maintenance(self):
        while not self.halt.is_set():
            try:
                self.maintain_once()
            except Exception as exc:
                self.event("Publication worker: " + self.config.redact(exc), "error")
            self.halt.wait(.35)

    def close(self):
        self.stop_receiver()
        self.halt.set()
        if self.worker:
            self.worker.join(10)
        # Publish a final offline heartbeat when possible; a crashed server also expires by heartbeat age.
        try:
            self.next_delivery = 0
            self.maintain_once()
        finally:
            self.recordings.close()
            self.store.close()
