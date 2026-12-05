"""Single command boundary shared by desktop controls and the web console."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
import queue
import threading
import time

from .config import AUDIO_KINDS, has_audio, validate
from .security import redact


@dataclass
class Request:
    action: str
    args: dict
    deadline: float
    event: threading.Event = field(default_factory=threading.Event)
    result: object = None
    error: Exception | None = None


class Controller:
    def __init__(self, config, store, engine):
        self.config, self.store, self.engine = config, store, engine
        self.requests = queue.Queue(maxsize=100)
        self.cache_lock = threading.Lock()
        self.cache = {}
        self.notices = queue.Queue()
        self.console = None
        self._last_poll = 0.0
        scenes = self.store.scenes()
        if not scenes:
            self.store.add_scene("Main studio")
            scenes = self.store.scenes()
        self.scene_id = self.config.values["studio"]["active_scene"]
        if self.scene_id not in {s["id"] for s in scenes}:
            self.scene_id = scenes[0]["id"]
        self.refresh_sources()
        self.count("desktop_launch")
        self.refresh_status()

    def count(self, name):
        if self.config.values["modules"]["stats"]:
            self.store.count(name)

    def refresh_sources(self):
        self.engine.set_sources(self.store.sources(self.scene_id))

    def request(self, action, args=None, timeout=5):
        """Called by HTTP threads. Only the GUI thread performs commands."""
        request = Request(action, args or {}, time.monotonic() + timeout)
        try:
            self.requests.put_nowait(request)
        except queue.Full:
            raise RuntimeError("Studio is busy. Try again.")
        if not request.event.wait(timeout):
            raise TimeoutError("Studio is busy. Refresh its status before trying again.")
        if request.error:
            raise request.error
        return request.result

    def tick(self):
        while True:
            try:
                request = self.requests.get_nowait()
            except queue.Empty:
                break
            if time.monotonic() > request.deadline:
                request.error = TimeoutError("Command expired before execution.")
            else:
                try:
                    request.result = self.perform(request.action, request.args, remote=True)
                except Exception as exc:
                    request.error = ValueError(redact(exc, self.config.values))
            request.event.set()
        if time.monotonic() - self._last_poll >= 0.4:
            self._last_poll = time.monotonic()
            self.engine.poll()
        self.collect_completions()
        self.refresh_status()

    def perform(self, action, args=None, remote=False):
        args = args or {}
        if action == "console.visit":
            self.count("console_login")
            return {"ok": True}
        if "." in action:
            kind, verb = action.split(".", 1)
        else:
            kind, verb = action, ""
        if kind in {"record", "rtmp", "icecast", "replay"} and verb in {"start", "stop"}:
            if verb == "start":
                self.engine.start_output(kind)
            else:
                self.engine.stop_output(kind)
            self.store.event(action, f"{kind.title()} {verb} requested")
        elif action == "replay.save":
            self.engine.save_replay()
        elif action in {"source.mute", "source.gain", "source.visible"}:
            source = self.store.source(args.get("id", ""))
            if source["scene_id"] != self.scene_id:
                raise ValueError("Select the source's scene first.")
            if action == "source.gain":
                from .config import number
                number(args.get("value"), -60, 18, "Source gain")
                source["gain_db"] = args["value"]
            else:
                if type(args.get("value")) is not bool:
                    raise ValueError("Use true or false.")
                source["muted" if action == "source.mute" else "visible"] = args["value"]
            self.store.save_source(source)
            self.engine.update_mix(source)
        elif action == "scene.select":
            identifier = args.get("id", "")
            if identifier not in {s["id"] for s in self.store.scenes()}:
                raise ValueError("Scene no longer exists.")
            self.scene_id = identifier
            values = self.config.snapshot()
            values["studio"]["active_scene"] = identifier
            self.config.save(values)
            self.refresh_sources()
        elif action == "master.mute":
            if type(args.get("value")) is not bool:
                raise ValueError("Use true or false.")
            for source in self.store.sources(self.scene_id):
                if has_audio(source):
                    source["muted"] = args["value"]
                    self.store.save_source(source)
                    self.engine.update_mix(source)
        else:
            raise ValueError("Unknown studio command.")
        self.count("remote_action" if remote else "desktop_action")
        self.refresh_status()
        return {"ok": True}

    def collect_completions(self):
        while True:
            try:
                kind, value, started, success = self.engine.completions.get_nowait()
            except queue.Empty:
                break
            if kind == "error":
                detail = redact(f"{value}: {started}", self.config.values)
                self.store.event("error", detail)
                self.notices.put(("error", detail))
            else:
                self.store.add_recording(value, kind if success else "incomplete", started)
                detail = f"Saved {Path(value).name}" if success else f"Check incomplete file: {Path(value).name}"
                self.store.event("saved" if success else "error", detail)
                self.notices.put(("saved" if success else "error", detail))

    def refresh_status(self):
        with self.engine.lock:
            output_states = {k: self.engine.outputs[k].status() if k in self.engine.outputs else {"state": "stopped", "elapsed": 0, "error": ""}
                             for k in ("rtmp", "icecast", "record", "replay")}
            measured = copy.deepcopy(self.engine.source_levels)
            master = dict(self.engine.master_levels)
        sources = []
        for source in self.store.sources(self.scene_id):
            sources.append({key: source[key] for key in ("id", "name", "kind", "muted", "visible", "gain_db")})
            sources[-1]["levels"] = measured.get(source["id"], {"peak": -90, "rms": -90})
            sources[-1]["has_audio"] = has_audio(source)
        state = {"outputs": output_states, "scene_id": self.scene_id, "scenes": self.store.scenes(),
                 "sources": sources, "master": master,
                 "replay": self.engine.replay.status() if self.engine.replay else {"seconds": 0, "megabytes": 0, "segments": 0},
                 "exporting": self.engine.exporting, "modules": dict(self.config.values["modules"]),
                 "appearance": dict(self.config.values["appearance"]), "frames": self.engine.frames,
                 "late_frames": self.engine.late_frames, "underruns": self.engine.audio_underruns}
        with self.cache_lock:
            self.cache = state

    def status(self):
        with self.cache_lock:
            return copy.deepcopy(self.cache)

    def apply_settings(self, values):
        candidate = validate(values)
        old = self.config.snapshot()
        capture_keys = ("video", "encoder", "rtmp", "icecast", "recording", "replay", "modules", "database")
        changed_capture = any(old[k] != candidate[k] for k in capture_keys)
        if changed_capture and self.engine.is_busy():
            raise ValueError("Stop outputs and finish replay exports before changing capture, output, module or database settings.")
        old_store = self.store
        new_store = None
        if old["database"] != candidate["database"]:
            if old["database"]["backend"] == candidate["database"]["backend"]:
                if candidate["database"]["backend"] == "mysql":
                    raise ValueError("Switch to SQLite before changing the MySQL destination.")
            else:
                new_store = self.store.migrate(candidate["database"])
        try:
            if self.console:
                self.console.configure(candidate)
            self.config.save(candidate)
        except Exception:
            if new_store:
                new_store.close()
            if self.console:
                self.console.configure(old)
            raise
        if new_store:
            self.store = new_store
            old_store.close()
        with self.engine.lock:
            self.engine.config = copy.deepcopy(candidate)
        self.engine.set_monitor(candidate["audio"]["monitor"])
        if changed_capture:
            self.refresh_sources()
        self.refresh_status()
