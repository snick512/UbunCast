"""Shared recording session manager, with independent studio and mobile inputs."""
from __future__ import annotations

import copy
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import threading
import time
import uuid
from urllib.request import Request, HTTPRedirectHandler, build_opener

from .output import Output


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Never forward a recording credential to another host.


def relay_request(settings, path):
    request = Request(settings["relay_url"].rstrip("/") + "/api/desktop-recording/" + path,
                      headers={"Authorization": "Bearer " + settings["key"], "Accept-Encoding": "identity"})
    return build_opener(NoRedirect()).open(request, timeout=5)


def relay_state(settings):
    with relay_request(settings, "state") as response:
        data = json.loads(response.read(8192))
    if not isinstance(data, dict) or type(data.get("ready")) is not bool or type(data.get("enabled")) is not bool:
        raise ValueError("Invalid recorder state.")
    session = data.get("session")
    if not isinstance(session, str) or (session and not re.fullmatch("[a-f0-9]{32}", session)):
        raise ValueError("Invalid mobile session.")
    if data.get("requested") is not None and type(data["requested"]) is not bool:
        raise ValueError("Invalid recording request.")
    return data


def capture_command(config, directory):
    r = config["remote_recording"]
    return [config["encoder"]["ffmpeg"], "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
            "-analyzeduration", "1000000", "-probesize", "2097152", "-f", "flv", "-i", "pipe:0", "-map", "0:v:0?", "-map", "0:a:0?", "-c", "copy",
            "-f", "segment", "-segment_time", str(r["segment_minutes"] * 60),
            "-reset_timestamps", "1", "-segment_list_type", "csv",
            "-segment_list", str(directory / "index.csv"), str(directory / ("Mobile-%06d." + r["format"]))]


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
        path = Path(settings["directory"] or self.config["recording"]["directory"]).expanduser().resolve()
        folder = path / ("Mobile-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:10])
        process = captions = None
        result = -1
        try:
            path.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(path).free < settings["min_free_mb"] * 1024**2:
                raise RuntimeError("Not enough free disk space for mobile recording.")
            folder.mkdir(mode=0o700)
            with relay_request(settings, "stream/" + self.session) as response:
                if response.headers.get_content_type() != "video/x-flv":
                    raise ValueError("Relay did not return the mobile media stream.")
                if self.stop_event.is_set():
                    return
                process = subprocess.Popen(capture_command(self.config, folder), stdin=subprocess.PIPE,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, bufsize=0)
                os.set_blocking(process.stdin.fileno(), False)
                if settings["captions"] != "off":
                    try:
                        from .recording_captions import RecordingCaptions
                        captions = RecordingCaptions(self.config, self.data_dir, folder)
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
            try:
                if captions:
                    captions.finish()
                    if captions.warning:
                        self.completions.put(("error", "mobile captions", captions.warning, False))
                complete = set()
                index = folder / "index.csv"
                if index.is_file():
                    with index.open(newline="") as handle:
                        for row in csv.reader(handle):
                            if len(row) != 3:
                                continue
                            name = Path(row[0]).name
                            if not re.fullmatch(r"Mobile-\d+\.(mkv|mp4)", name):
                                continue
                            file = folder / name
                            if file.is_file() and file.stat().st_size:
                                complete.add(name)
                                if captions:
                                    try:
                                        captions.embed(file, float(row[1]), float(row[2]))
                                    except Exception:
                                        self.completions.put(("error", "mobile captions", "Caption embedding failed; original recording preserved.", False))
                for file in sorted(folder.glob("Mobile-*." + settings["format"])):
                    if file.is_file() and file.stat().st_size:
                        self.completions.put(("mobile", str(file), self.started, file.name in complete or result == 0))
                if folder.exists() and not any(folder.iterdir()):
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
                    self.ready = False
                    self.error = "Cannot reach or authenticate with the configured Relay."
            with self.lock:
                if settings != self.config["remote_recording"] or config["modules"]["record"] != self.config["modules"]["record"]:
                    continue
                self.retired = [capture for capture in self.retired if capture.thread.is_alive()]
                if self.capture:
                    if not enabled or not self.desired() or self.capture.session != self.session:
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
        if self.thread:
            self.thread.join()
        with self.lock:
            captures = [*self.retired] + ([self.capture] if self.capture else [])
        for capture in captures:
            capture.stop()
        for capture in captures:
            capture.thread.join()
