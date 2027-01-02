"""Independent, bounded source-copy MP4 recording and background assembly."""

from datetime import datetime, timezone
import csv
import json
import math
import os
import queue
import re
import select
import shutil
import stat
import subprocess
import threading
import time
import uuid

from .process import run_bounded


MIB = 1024 * 1024
PART = re.compile(r"part_[0-9]{6}\.mp4")
BUSY = {"recording", "finalizing"}


def run_ffmpeg(command):
    """Keep only the last diagnostic, including for a damaged recovery part."""
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE, start_new_session=True, umask=0o077)
    error = [""]
    def drain():
        try:
            while line := process.stderr.readline(2048):
                error[0] = line.decode("utf-8", "replace").strip()[-400:]
        finally:
            process.stderr.close()
    reader = threading.Thread(target=drain, daemon=True, name="relay-combine-errors")
    reader.start()
    try:
        process.wait(3600)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(3)
        raise RuntimeError("Combining timed out. The saved MP4 parts are still available.") from None
    finally:
        reader.join(2)
    if process.returncode:
        raise RuntimeError(error[0] or "Combining the MP4 parts failed.")


def segment_command(settings, directory):
    command = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-y",
               "-analyzeduration", "1000000", "-probesize", "2097152", "-f", "flv", "-i", "pipe:0"]
    command += ["-map", "0:a:0", "-vn"] if settings["tracks"] == "audio" else ["-map", "0:v:0?", "-map", "0:a:0?"]
    # Delay the initial movie header until real timestamps are known. Preserve
    # negative decode offsets so each new part does not shift reordered video.
    return command + ["-map_metadata", "-1", "-c", "copy", "-f", "segment", "-segment_format", "mp4",
        "-segment_format_options", "movflags=+frag_keyframe+delay_moov+default_base_moof:frag_duration=2000000:frag_size=8388608",
        "-segment_time", str(settings["segment_minutes"] * 60), "-reset_timestamps", "1", "-avoid_negative_ts", "disabled",
        "-segment_list", str(directory / "segments.csv"), "-segment_list_type", "csv", "-segment_list_size", "0",
        str(directory / "part_%06d.mp4")]


def flv_tag(kind, timestamp, body):
    return (bytes([kind]) + len(body).to_bytes(3, "big") + (timestamp & 0xffffff).to_bytes(3, "big")
            + bytes([timestamp >> 24]) + b"\0\0\0" + body + (len(body) + 11).to_bytes(4, "big"))


class Capture:
    """A recording pipe never makes the live encoder wait for storage."""

    def __init__(self, owner, row, settings, headers):
        self.owner, self.row, self.settings = owner, row, settings
        self.directory = owner.directory / row["id"]
        self.headers = {kind: body for kind, body in headers.items() if kind != 9 or settings["tracks"] != "audio"}
        self.origin, self.duration, self.video_ready = None, 0, False
        self.queue = queue.Queue(maxsize=512)
        self.queue_lock, self.pending = threading.Lock(), 0
        self.closing, self.done = threading.Event(), threading.Event()
        self.error, self.encoder_error = "", ""
        self.thread = threading.Thread(target=self.run, daemon=True, name="relay-recording")

    def offer(self, kind, timestamp, body):
        if self.closing.is_set() or self.done.is_set() or kind not in {8, 9}:
            return
        if self.settings["tracks"] == "audio" and kind == 9:
            return
        if len(body) < 2:
            return
        config = body[1] == 0 and (kind == 9 and body[0] & 15 == 7 or kind == 8 and body[0] >> 4 == 10)
        if config:
            self.headers[kind] = body
            if self.origin is None:
                return
        else:
            if body[1] != 1:
                return
            keyframe = kind == 9 and body[0] >> 4 == 1
            if kind == 9 and not self.video_ready:
                if not keyframe:
                    return
                self.video_ready = True
            if self.origin is None:
                if 9 in self.headers and not keyframe:
                    return
                self.origin = timestamp
                flags = 4 if self.settings["tracks"] == "audio" else 5
                prefix = b"FLV\x01" + bytes([flags]) + b"\0\0\0\x09\0\0\0\0"
                for media_kind, header in sorted(self.headers.items()):
                    if media_kind != 9 or self.settings["tracks"] != "audio":
                        prefix += flv_tag(media_kind, 0, header)
                self.enqueue(prefix)
        relative = (timestamp - self.origin) & 0xffffffff
        relative = relative if relative < 0x80000000 else 0
        self.duration = max(self.duration, relative / 1000)
        self.enqueue(flv_tag(kind, relative, body))

    def enqueue(self, data):
        with self.queue_lock:
            if self.closing.is_set():
                return
            if self.pending + len(data) > 16 * MIB or self.queue.full():
                self.error = "Recording storage could not keep up. Live streaming continues."
                self.closing.set()
                return
            self.pending += len(data)
            self.queue.put_nowait(data)

    def stop(self):
        self.closing.set()

    def drain(self, process):
        try:
            while line := process.stderr.readline(2048):
                self.encoder_error = line.decode("utf-8", "replace").strip()[-400:]
        finally:
            process.stderr.close()

    def run(self):
        process, reader = None, None
        try:
            process = subprocess.Popen(segment_command(self.settings, self.directory), stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, bufsize=0, start_new_session=True, umask=0o077)
            os.set_blocking(process.stdin.fileno(), False)
            reader = threading.Thread(target=self.drain, args=(process,), daemon=True, name="relay-recording-errors")
            reader.start()
            checked = 0
            while not self.closing.is_set() or not self.queue.empty():
                if process.poll() is not None:
                    raise RuntimeError(self.encoder_error or "The MP4 recorder stopped.")
                if time.monotonic() - checked >= .5:
                    self.owner.check_space(self.settings)
                    self.owner.progress(self.row["id"], self.duration)
                    checked = time.monotonic()
                try:
                    data = self.queue.get(timeout=.1)
                except queue.Empty:
                    continue
                with self.queue_lock:
                    self.pending -= len(data)
                remaining, deadline = memoryview(data), time.monotonic() + 10
                while remaining:
                    if process.poll() is not None:
                        raise RuntimeError(self.encoder_error or "The MP4 recorder stopped.")
                    if time.monotonic() > deadline:
                        raise RuntimeError("Recording storage could not keep up. Live streaming continues.")
                    if select.select([], [process.stdin.fileno()], [], .2)[1]:
                        try:
                            amount = os.write(process.stdin.fileno(), remaining[:65536])
                            remaining = remaining[amount:]
                        except BlockingIOError:
                            continue
        except Exception as exc:
            self.error = self.owner.config.redact(exc)
        finally:
            self.closing.set()
            if process:
                try:
                    process.stdin.close()
                except OSError:
                    pass
                try:
                    process.wait(10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(3)
                    self.error = self.error or "The recorder did not close cleanly. Saved parts can be recovered."
                if reader:
                    reader.join(2)
                if process.returncode and self.origin is not None:
                    self.error = self.error or self.encoder_error or "The MP4 recorder exited with an error."
            try:
                self.owner.progress(self.row["id"], self.duration, ended=time.time())
                if self.origin is None:
                    raise ValueError("No matching media arrived before recording stopped.")
                self.owner.assemble(self.row["id"], self.error)
            except Exception as exc:
                self.owner.failed(self.row["id"], exc)
            finally:
                self.done.set()


class Recordings:
    def __init__(self, config, store, event):
        self.config, self.store, self.event = config, store, event
        self.directory = config.directory / "recordings"
        self.directory.mkdir(mode=0o700, exist_ok=True)
        if self.directory.is_symlink():
            raise ValueError("The recordings directory must not be a symbolic link.")
        self.directory.chmod(0o700)
        self.lock, self.control_lock = threading.RLock(), threading.RLock()
        self.storage_lock, self.assembly_lock = threading.RLock(), threading.Lock()
        self.session, self.headers, self.current = None, {}, None
        self.workers, self.closed = {}, False
        # A crash can leave usable MP4 fragments; never discard them on restart.
        for row in self.store.query("SELECT * FROM recordings WHERE state IN ('recording', 'finalizing')"):
            path = self.path(row["id"]) / row["filename"]
            state = "ready" if path.is_file() and not path.is_symlink() else "interrupted"
            self.store.query("UPDATE recordings SET state=?, ended=COALESCE(ended, ?), bytes=?, error=? WHERE id=?",
                (state, time.time(), self.size(self.path(row["id"])), "Server stopped before recording finished." if state != "ready" else "", row["id"]))

    def path(self, identity):
        if not isinstance(identity, str) or not re.fullmatch(r"[a-f0-9]{32}", identity):
            raise ValueError("Invalid recording ID.")
        directory = self.directory / identity
        if directory.is_symlink():
            raise ValueError("Recording directories cannot be symbolic links.")
        return directory

    @staticmethod
    def size(directory):
        total = 0
        try:
            for path in directory.iterdir():
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue  # A completed assembly may have just removed a temp file.
                if stat.S_ISREG(info.st_mode):
                    total += info.st_size
        except FileNotFoundError:
            pass
        return total

    def total(self):
        return sum(self.size(path) for path in self.directory.iterdir()
                   if re.fullmatch(r"[a-f0-9]{32}", path.name) and path.is_dir() and not path.is_symlink())

    def parts(self, identity):
        return sorted(path for path in self.path(identity).iterdir()
                      if PART.fullmatch(path.name) and path.is_file() and not path.is_symlink())

    def row(self, identity):
        self.path(identity)
        rows = self.store.query("SELECT * FROM recordings WHERE id=?", (identity,))
        if not rows:
            raise ValueError("Recording not found.")
        return rows[0]

    def connect(self, session):
        with self.control_lock:
            if self.closed:
                raise ValueError("The relay is shutting down.")
            with self.lock:
                self.session, self.headers, self.current = session, {}, None
            if self.config.values["recording"]["mode"] == "auto":
                try:
                    self.start()
                except (ValueError, OSError, RuntimeError) as exc:
                    self.event("Automatic recording: " + str(exc), "error")

    def feed(self, session, data):
        if not data or data[0] not in {8, 9} or len(data) < 17:
            return
        kind, body = data[0], data[11:-4]
        timestamp = int.from_bytes(data[4:7], "big") | data[7] << 24
        with self.lock:
            if self.session != session:
                return
            if body[1] == 0 and (kind == 9 and body[0] & 15 == 7 or kind == 8 and body[0] >> 4 == 10):
                self.headers[kind] = body
            if self.current:
                self.current.offer(kind, timestamp, body)

    def start(self):
        settings = self.config.snapshot()["recording"]
        if settings["mode"] == "off":
            raise ValueError("Enable manual or automatic recording in settings first.")
        with self.control_lock:
            if self.closed:
                raise ValueError("The relay is shutting down.")
            with self.lock:
                if not self.session:
                    raise ValueError("Connect a broadcaster before starting a recording.")
                if self.current and not self.current.closing.is_set() and not self.current.done.is_set():
                    raise ValueError("This stream is already being recorded.")
                session = self.session
            self.workers = {key: worker for key, worker in self.workers.items() if worker.is_alive()}
            if len(self.workers) >= 4:
                raise ValueError("Wait for previous recordings to finish combining before starting another.")
            self.check_space(settings)
            identity, now = uuid.uuid4().hex, time.time()
            directory = self.path(identity)
            directory.mkdir(mode=0o700)
            filename = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d_%H-%M-%S") + "_" + identity[:8] + ".mp4"
            row = dict(id=identity, session=session, filename=filename)
            self.store.query("INSERT INTO recordings VALUES (?, ?, ?, ?, NULL, 'recording', ?, 0, 0, '')",
                             (identity, session, filename, now, settings["tracks"]))
            with self.lock:
                capture = Capture(self, row, settings, self.headers)
                self.current = capture
            self.workers[identity] = capture.thread
            capture.thread.start()
        self.event("MP4 recording started.")

    def stop(self, session=None):
        with self.control_lock:
            with self.lock:
                if session is not None and session != self.session:
                    return
                if self.current:
                    self.current.stop()
                if session is not None:
                    self.session, self.headers, self.current = None, {}, None

    def progress(self, identity, duration, ended=None):
        self.store.query("UPDATE recordings SET bytes=?, duration=?, ended=? WHERE id=?",
                         (self.size(self.path(identity)), duration, ended, identity))

    def failed(self, identity, error):
        safe = self.config.redact(error)
        self.store.query("UPDATE recordings SET state='interrupted', ended=COALESCE(ended, ?), bytes=?, error=? WHERE id=?",
                         (time.time(), self.size(self.path(identity)), safe, identity))
        self.event("Recording needs attention: " + safe, "error")

    def assemble(self, identity, warning=""):
        self.store.query("UPDATE recordings SET state='finalizing' WHERE id=?", (identity,))
        with self.assembly_lock:
            row = self.row(identity)
            directory = self.path(identity)
            parts = self.parts(identity)
            if not parts:
                raise ValueError("No MP4 parts are available to combine.")
            usable = []
            for path in parts:
                # A crash may leave an empty trailing part after complete parts.
                result = run_bounded(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "json", str(path)], timeout=30)
                try:
                    duration = float(json.loads(result.stdout).get("format", {}).get("duration", 0))
                except (ValueError, TypeError):
                    duration = 0
                if result.returncode == 0 and duration > 0:
                    usable.append(path)
            if not usable:
                raise ValueError("The saved parts contain no readable MP4 media.")
            if len(usable) != len(parts):
                warning = (warning + " Incomplete MP4 parts were excluded; this download contains recovered media.").strip()
            required = sum(path.stat().st_size for path in parts)
            self.check_space(self.config.snapshot()["recording"], assembling=required)
            durations = {}
            try:
                with (directory / "segments.csv").open(newline="") as handle:
                    for fields in csv.reader(handle):
                        try:
                            start, end = float(fields[1]), float(fields[2])
                            name = fields[0].rsplit("/", 1)[-1]
                            if PART.fullmatch(name) and math.isfinite(end - start) and end > start:
                                durations[name] = end - start
                        except (IndexError, ValueError):
                            continue
            except (FileNotFoundError, csv.Error):
                pass
            # Only generated, validated basenames enter FFmpeg's concat manifest.
            manifest = directory / "parts.txt"
            manifest.write_text("".join("file '" + path.name + "'\n" +
                (f"duration {durations[path.name]:.9f}\n" if path.name in durations else "") for path in usable))
            manifest.chmod(0o600)
            temporary = directory / "complete.tmp.mp4"
            try:
                run_ffmpeg(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-f", "concat", "-safe", "1", "-i", str(manifest), "-map", "0", "-c", "copy",
                    "-movflags", "+faststart", str(temporary)])
                if not temporary.is_file() or not temporary.stat().st_size:
                    raise RuntimeError("Combining the MP4 parts produced no output.")
                temporary.chmod(0o600)
                with temporary.open("rb") as handle:
                    os.fsync(handle.fileno())
                with self.storage_lock:
                    os.replace(temporary, directory / row["filename"])
                    self.store.query("UPDATE recordings SET state='ready', bytes=?, error=? WHERE id=?",
                                     ((directory / row["filename"]).stat().st_size, warning, identity))
                    for path in parts + [directory / "segments.csv"]:
                        try:
                            path.unlink(missing_ok=True)
                        except OSError:
                            warning = (warning + " Some temporary parts could not be removed.").strip()
                    if warning:
                        self.store.query("UPDATE recordings SET error=? WHERE id=?", (warning, identity))
            finally:
                manifest.unlink(missing_ok=True)
                temporary.unlink(missing_ok=True)
        self.event("MP4 recording ready for download." + (" " + warning if warning else ""), "warning" if warning else "info")

    def retry(self, identity):
        with self.control_lock, self.storage_lock:
            if self.closed:
                raise ValueError("The relay is shutting down.")
            if sum(worker.is_alive() for worker in self.workers.values()) >= 4:
                raise ValueError("Wait for previous recordings to finish combining before retrying another.")
            row = self.row(identity)
            if row["state"] != "interrupted" or identity in self.workers and self.workers[identity].is_alive():
                raise ValueError("Only interrupted recordings can be combined again.")
            if not self.parts(identity):
                raise ValueError("No saved MP4 parts are available.")
            self.store.query("UPDATE recordings SET state='finalizing' WHERE id=?", (identity,))
            def combine():
                try:
                    self.assemble(identity, "Recovered from saved MP4 parts; the original recording may be incomplete.")
                except Exception as exc:
                    self.failed(identity, exc)
            worker = threading.Thread(target=combine, daemon=True, name="relay-recording-combine")
            self.workers[identity] = worker
            worker.start()

    def remove(self, identity):
        with self.storage_lock:
            row = self.row(identity)
            if row["state"] in BUSY:
                raise ValueError("Wait for recording and combining to finish before deleting.")
            directory = self.path(identity)
            if directory.exists():
                shutil.rmtree(directory)
            self.store.query("DELETE FROM recordings WHERE id=?", (identity,))

    def check_space(self, settings, assembling=0):
        with self.storage_lock:
            self.cleanup(settings)
            def fits():
                return (self.total() < settings["max_total_mb"] * MIB
                        and shutil.disk_usage(self.directory).free >= settings["min_free_mb"] * MIB + assembling)
            if settings["delete_oldest"]:
                for row in self.store.query("SELECT id FROM recordings WHERE state='ready' ORDER BY started ASC"):
                    if fits():
                        break
                    self.remove(row["id"])
            if not fits():
                raise ValueError("Recording storage limit or free-space reserve reached. Free space or raise the limits; live streaming continues.")

    def cleanup(self, settings=None):
        settings = settings or self.config.snapshot()["recording"]
        if settings["retention_days"]:
            with self.storage_lock:
                cutoff = time.time() - settings["retention_days"] * 86400
                for row in self.store.query("SELECT id FROM recordings WHERE state='ready' AND ended < ?", (cutoff,)):
                    self.remove(row["id"])

    def state(self, search=""):
        with self.lock:
            capture = self.current
            active = bool(capture and not capture.closing.is_set() and not capture.done.is_set())
            result = {"active": active, "waiting": active and capture.origin is None,
                      "mode": self.config.values["recording"]["mode"], "connected": self.session is not None}
        result["items"] = self.store.recordings(search)
        return result

    def download(self, identity, part=None):
        row = self.row(identity)
        if part is None:
            if row["state"] != "ready":
                raise ValueError("The complete MP4 is not ready yet.")
            return self.path(identity) / row["filename"]
        if row["state"] != "interrupted" or not PART.fullmatch(part):
            raise ValueError("Only saved parts of an interrupted recording can be downloaded.")
        return self.path(identity) / part

    def close(self):
        with self.control_lock:
            self.closed = True
            self.stop()
            workers = list(self.workers.values())
        for worker in workers:
            worker.join()
