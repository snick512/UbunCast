"""Shared recording session manager, with independent studio and mobile inputs."""
from __future__ import annotations

import copy
import csv
from datetime import datetime, timezone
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
import uuid
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, ProxyHandler, build_opener

from .output import Output


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Never forward a recording credential to another host.


def relay_request(settings, path):
    origin, key = settings["relay_url"], settings["key"]
    parsed = urlsplit(origin)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.query or parsed.fragment or parsed.path not in {"", "/"}
            or any(ord(ch) <= 32 or ord(ch) == 127 for ch in origin)
            or (parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"})
            or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", key)
            or not re.fullmatch(r"state|stream/[a-f0-9]{32}", path)):
        raise ValueError("Invalid Relay recorder origin, key or endpoint.")
    request = Request(origin.rstrip("/") + "/api/desktop-recording/" + path,
                      headers={"Authorization": "Bearer " + key, "Accept-Encoding": "identity"})
    # Only the configured origin receives the bearer, never a redirect or environment proxy.
    return build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=5)


def unique_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate recorder state field.")
        result[name] = value
    return result


def relay_state(settings):
    deadline = time.monotonic() + 7
    with relay_request(settings, "state") as response:
        if (response.headers.get_content_type() != "application/json"
                or response.headers.get("Content-Encoding", "identity").lower() != "identity"):
            raise ValueError("Invalid recorder state content type.")
        body = bytearray()
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError("Recorder state timed out.")
            part = response.read1(8193 - len(body))
            if not part:
                break
            body.extend(part)
            if len(body) > 8192:
                raise ValueError("Recorder state exceeds 8 KiB.")
        data = json.loads(body, object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or type(data.get("ready")) is not bool or type(data.get("enabled")) is not bool:
        raise ValueError("Invalid recorder state.")
    session = data.get("session")
    if not isinstance(session, str) or (session and not re.fullmatch("[a-f0-9]{32}", session)):
        raise ValueError("Invalid mobile session.")
    if data.get("requested") is not None and type(data["requested"]) is not bool:
        raise ValueError("Invalid recording request.")
    if not session and (data["ready"] or data.get("requested") is not None):
        raise ValueError("Invalid mobile session state.")
    return data


def capture_command(config, directory):
    r = config["remote_recording"]
    return [config["encoder"]["ffmpeg"], "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
            "-analyzeduration", "1000000", "-probesize", "2097152", "-protocol_whitelist", "pipe", "-max_alloc", "67108864", "-f", "flv", "-i", "pipe:0", "-map", "0:v:0?", "-map", "0:a:0?", "-c", "copy",
            "-f", "segment", "-segment_time", str(r["segment_minutes"] * 60),
            "-reset_timestamps", "1", "-segment_list_type", "csv",
            "-segment_list", "index.csv", "Mobile-%06d." + r["format"]]


def write_pipe(process, data, stopping):
    fd = process.stdin.fileno()
    remaining = memoryview(data)
    deadline = time.monotonic() + 5
    while remaining and not stopping.is_set():
        if process.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError("Desktop recorder stopped accepting media.")
        if select.select([], [fd], [], .2)[1]:
            try:
                remaining = remaining[os.write(fd, remaining):]
            except BlockingIOError:
                continue


def finish_process(process):
    if process is None:
        return -1
    if process.stdin and not process.stdin.closed:
        try:
            process.stdin.close()
        except OSError:
            pass
    try:
        return process.wait(6)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            return process.wait(2)
        except subprocess.TimeoutExpired:
            process.kill()
            return process.wait(2)


class MobileCapture:
    """One attempt, never switches source. Reconnections spin up a new step."""
    def __init__(self, config, data_dir, session, completions):
        self.config, self.session, self.completions = copy.deepcopy(config), session, completions
        self.data_dir = Path(data_dir)
        self.stop_event, self.finished_media = threading.Event(), threading.Event()
        self.cancel_exports = threading.Event()
        self.started = timestamp()
        self.clock = time.monotonic()
        self.state, self.error = "starting", ""
        self.thread = threading.Thread(target=self.run, name="mobile-recording", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if not self.finished_media.is_set():
            self.state = "stopping"

    def status(self):
        return {"state": self.state, "error": self.error, "elapsed": int(time.monotonic() - self.clock)}

    def run(self):
        settings = self.config["remote_recording"]
        folder = None
        process = captions = None
        result = -1
        try:
            path = Path(settings["directory"] or self.config["recording"]["directory"]).expanduser().resolve()
            path.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(path).free < settings["min_free_mb"] * 1024**2:
                raise RuntimeError("Not enough free disk space for mobile recording.")
            folder = path / ("Mobile-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:10])
            folder.mkdir(mode=0o700)
            with relay_request(settings, "stream/" + self.session) as response:
                if (response.headers.get_content_type() != "video/x-flv"
                        or response.headers.get("Content-Encoding", "identity").lower() != "identity"):
                    raise ValueError("Relay did not return the mobile media stream.")
                if self.stop_event.is_set():
                    return
                process = subprocess.Popen(capture_command(self.config, folder), stdin=subprocess.PIPE,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, bufsize=0, cwd=folder)
                os.set_blocking(process.stdin.fileno(), False)
                if settings["captions"] != "off":
                    try:
                        from .recording_captions import RecordingCaptions
                        captions = RecordingCaptions(self.config, self.data_dir, folder, cancel=self.cancel_exports)
                    except Exception:
                        self.completions.put(("error", "mobile captions", "Could not start live captions; raw recording will continue.", False))
                next_disk = 0
                while not self.stop_event.is_set():
                    data = response.read1(65536)
                    if not data:
                        break
                    if time.monotonic() >= next_disk:
                        next_disk = time.monotonic() + 1
                        if shutil.disk_usage(folder).free < settings["min_free_mb"] * 1024**2:
                            raise RuntimeError("Mobile recording stopped at the free disk space limit.")
                    write_pipe(process, data, self.stop_event)
                    if captions and not self.stop_event.is_set():
                        captions.offer(data)
                    if not self.stop_event.is_set() and any(folder.glob("Mobile-*." + settings["format"])):
                        self.state = "active"
        except Exception:
            if not self.stop_event.is_set():
                # HTTP/server errors may include credentials or the private URL.
                self.error = "Mobile feed interrupted, unavailable, or disk space limit reached. Check Relay connectivity and free space."
        finally:
            try:
                result = finish_process(process)
            except Exception:
                self.error = "Mobile recorder did not finalize cleanly; check saved steps."
            self.finished_media.set()
            self.state = "stopping"
            if captions:
                try:
                    captions.finish()
                    if captions.warning:
                        self.completions.put(("error", "mobile captions", captions.warning, False))
                except Exception:
                    self.completions.put(("error", "mobile captions", "Caption finalization failed; raw recording preserved.", False))
                    captions = None
            try:
                complete = set()
                index = folder / "index.csv" if folder else None
                if index and index.is_file() and not index.is_symlink() and index.stat().st_size <= 8 * 1024**2:
                    with index.open(newline="") as handle:
                        for row in csv.reader(handle):
                            if len(row) != 3:
                                continue
                            name = Path(row[0]).name
                            if not re.fullmatch(r"Mobile-\d+\.(mkv|mp4)", name):
                                continue
                            file = folder / name
                            if file.is_file() and not file.is_symlink() and file.stat().st_size and name not in complete:
                                complete.add(name)
                                if captions and not self.cancel_exports.is_set():
                                    try:
                                        start, end = float(row[1]), float(row[2])
                                        if math.isfinite(start) and math.isfinite(end) and end > start >= 0:
                                            captions.embed(file, start, end)
                                    except Exception:
                                        self.completions.put(("error", "mobile captions", "Caption embedding failed; original recording preserved.", False))
                for file in sorted(folder.glob("Mobile-*." + settings["format"])) if folder else ():
                    if file.is_file() and not file.is_symlink() and file.stat().st_size:
                        self.completions.put(("mobile", str(file), self.started, file.name in complete or result == 0))
                if folder and folder.exists() and not any(folder.iterdir()):
                    folder.rmdir()
            except Exception:
                self.completions.put(("error", "mobile recording", "Could not index all recording steps; check the recording directory.", False))
            self.state = "failed" if self.error or (result != 0 and process is not None) else "stopped"
            if self.state == "failed":
                self.error = self.error or "Mobile encoder exited before completing the recording."
                self.completions.put(("error", "mobile recording", self.error, False))


class RecordingSessions:
    """One recording lifecycle and completion queue; local keeps its six-track adapter.

    The mobile supervisor is separate from the studio clocks and never receives
    the mixer or compositor's bytes. Settings are snapshotted per attempt.
    """
    def __init__(self, config, directory, completions):
        self.config, self.directory, self.completions = copy.deepcopy(config), Path(directory), completions
        self.lock = threading.RLock()
        self.halt = threading.Event()
        self.wake = threading.Event()
        self.thread = None
        self.local = None
        self.capture = None
        self.retired = []
        self.session, self.ready = "", False
        self.manual, self.requested = None, None
        self.error = ""
        self.retry_at = 0.0

    def local_output(self, config, destination):
        self.local = Output("record", config, destination)
        return self.local

    def local_completed(self, output):
        self.completions.put(("record", str(output.destination), output.record_started, output.state == "stopped"))
        if self.local is output:
            self.local = None

    def configure(self, config):
        with self.lock:
            if self.config["remote_recording"] != config["remote_recording"]:
                self.session, self.ready, self.manual, self.requested = "", False, None, None
                self.error = ""
                if self.capture:
                    self.capture.stop()
                self.retry_at = 0
            self.config = copy.deepcopy(config)
        self.wake.set()

    def start(self):
        if not self.thread:
            self.thread = threading.Thread(target=self.run, name="mobile-recording-supervisor", daemon=True)
            self.thread.start()

    def command(self, enabled):
        with self.lock:
            if not self.config["modules"]["record"] or not self.config["remote_recording"]["enabled"]:
                raise ValueError("Enable mobile recordings and configure the Relay in Settings first.")
            self.manual = enabled
            self.retry_at = 0
            if not enabled and self.capture:
                self.capture.stop()
        self.wake.set()

    def desired(self):
        r = self.config["remote_recording"]
        if self.manual is not None:
            return self.manual
        if r["allow_mobile_control"] and self.requested is not None:
            return self.requested
        return r["auto_start"]

    def status(self):
        with self.lock:
            if self.capture:
                result = self.capture.status()
            else:
                result = {"state": "starting" if self.manual is True else "stopped", "elapsed": 0, "error": self.error}
            result.update(armed=self.desired(), ready=self.ready, session=self.session, finalizing=len(self.retired))
            if self.error and not result["error"]:
                result["error"] = self.error
            return result

    def busy(self):
        with self.lock:
            return bool(self.capture or self.retired)

    def observe(self, data):
        """Reconcile a validated, mobile-only state. Manual stop suppresses auto for this session."""
        if data["session"] != self.session:
            if self.session:
                self.manual = None
            self.session, self.requested = data["session"], None
            self.retry_at = 0
        request = data.get("requested")
        if request != self.requested and request is not None and self.config["remote_recording"]["allow_mobile_control"]:
            self.manual = None
        self.requested = request
        self.ready = data["ready"] and data["enabled"] and bool(self.session)

    def run(self):
        while not self.halt.is_set():
            with self.lock:
                config = copy.deepcopy(self.config)
            settings = config["remote_recording"]
            enabled = config["modules"]["record"] and settings["enabled"]
            try:
                data = relay_state(settings) if enabled else {"session": "", "ready": False, "enabled": False}
                with self.lock:
                    if settings != self.config["remote_recording"]:
                        continue
                    self.observe(data)
                    self.error = ""
            except Exception:
                with self.lock:
                    if settings != self.config["remote_recording"]:
                        continue
                    self.ready = False
                    self.error = "Cannot reach or authenticate with the configured Relay."
            with self.lock:
                if settings != self.config["remote_recording"] or config["modules"]["record"] != self.config["modules"]["record"]:
                    continue
                self.retired = [capture for capture in self.retired if capture.thread.is_alive()]
                if self.capture:
                    if not enabled or not self.ready or not self.desired() or self.capture.session != self.session:
                        self.capture.stop()
                    if self.capture.finished_media.is_set():
                        delay = 0 if self.capture.session != self.session else 10 if self.capture.error else 2
                        self.retired.append(self.capture)
                        self.capture = None
                        self.retry_at = time.monotonic() + delay
                if (not self.halt.is_set() and enabled and self.ready and self.desired() and not self.capture
                        and len(self.retired) < 2 and time.monotonic() >= self.retry_at):
                    self.capture = MobileCapture(config, self.directory, self.session, self.completions)
            self.wake.wait(1.5)
            self.wake.clear()

    def close(self):
        self.halt.set()
        self.wake.set()
        with self.lock:
            captures = [*self.retired] + ([self.capture] if self.capture else [])
        for capture in captures:
            capture.stop()
            capture.cancel_exports.set()
        if self.thread:
            self.thread.join(8)
        deadline = time.monotonic() + 25
        for capture in captures:
            capture.thread.join(max(0, deadline - time.monotonic()))
