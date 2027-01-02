"""Single command boundary shared by desktop controls and the web console."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
import queue
import threading
import time
from typing import Callable

from .config import AUDIO_KINDS, PAD_KINDS, PLAYLIST_SOURCE_ID, has_audio, source_tracks, validate_tracks, validate, NETWORK_OUTPUTS, destination_ready
from .security import redact
from .playlists import PlaylistLibrary
from .media.playlist import PlaylistPlayer, PlaylistImporter, playlist_source
from .captions import CaptionHistory


@dataclass
class Request:
    action: str
    args: dict
    deadline: float
    event: threading.Event = field(default_factory=threading.Event)
    result: object = None
    error: Exception | None = None
    authorization: Callable[[], bool] | None = None


class Controller:
    def __init__(self, config, store, engine):
        self.config, self.store, self.engine = config, store, engine
        self.requests = queue.Queue(maxsize=100)
        self.cache_lock = threading.Lock()
        self.cache = {}
        self.notices = queue.Queue()
        self.console = None
        self._last_poll = 0.0
        self.playlist_revision = 0
        self.caption_revision = 0
        self.caption_history = CaptionHistory(store)
        self._setup_playlists()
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
        return self.engine.set_sources(self.store.sources(self.scene_id))

    def _setup_playlists(self):
        self.library = PlaylistLibrary(self.store)
        self.engine.playlist = PlaylistPlayer(self.library, self.config.values)
        self.engine.playlist_importer = PlaylistImporter(self.library, self.config.values)

    def playlists_changed(self):
        self.playlist_revision += 1
        self.engine.playlist.reload()

    def mix_sources(self):
        sources = self.store.sources(self.scene_id)
        if self.config.values["modules"]["playlists"] and self.config.values["playlists"]["primary"]:
            sources.append(playlist_source(self.config.values))
        return sources

    def mix_source(self, identifier):
        return playlist_source(self.config.values) if identifier == PLAYLIST_SOURCE_ID else self.store.source(identifier)

    def save_mix_source(self, source):
        if source["id"] == PLAYLIST_SOURCE_ID:
            values = self.config.snapshot()
            for key in ("gain_db", "muted"):
                values["playlists"][key] = source[key]
            for key in ("program", "radio", "monitor", "local_output", "recording_tracks"):
                values["playlists"][key] = source["settings"][key]
            self.apply_settings(values)
        else:
            self.store.save_source(source)
            self.engine.update_mix(source)

    def request(self, action, args=None, timeout=5, *, authorization=None):
        """Called by HTTP threads. Only the GUI thread performs commands."""
        request = Request(action, args or {}, time.monotonic() + timeout, authorization=authorization)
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
        changed = False
        while True:
            try:
                self.engine.playlist_importer.events.get_nowait()
                changed = True
            except queue.Empty:
                break
        if changed:
            self.playlists_changed()
        while True:
            try:
                self.count(self.engine.playlist.events.get_nowait())
            except queue.Empty:
                break
        while True:
            try:
                request = self.requests.get_nowait()
            except queue.Empty:
                break
            if time.monotonic() > request.deadline:
                request.error = TimeoutError("Command expired before execution.")
            else:
                try:
                    if request.authorization is not None and not request.authorization():
                        request.error = PermissionError("Session expired. Please connect again.")
                    else:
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
        if kind == "remote_record" and verb in {"start", "stop"}:
            self.engine.recordings.command(verb == "start")
            self.store.event(action, "Mobile recording " + verb + " requested")
        elif kind in {"record", "rtmp", "icecast", "replay"} and verb in {"start", "stop"}:
            if kind in {"rtmp", "icecast"}:
                identifier = args.get("destination")
                if identifier is not None and (not isinstance(identifier, str) or NETWORK_OUTPUTS.get(identifier) != kind):
                    raise ValueError("Choose a destination for this output type.")
                targets = [identifier] if identifier is not None else [key for key, output in NETWORK_OUTPUTS.items()
                           if output == kind and (verb == "stop" or self.config.values[key]["selected"])]
                if verb == "start":
                    if not targets:
                        raise ValueError("Select a server in Broadcast destinations first.")
                    for key in targets:
                        if not destination_ready(self.config.values, key):
                            raise ValueError(f"Configure {self.config.values[key]['label']} in Studio settings first.")
                    failures = []
                    for key in targets:
                        with self.engine.lock:
                            existing = self.engine.outputs.get(key)
                            running = existing and existing.state in {"starting", "active"}
                        if running:
                            continue
                        try:
                            self.engine.start_output(key)
                        except Exception as exc:
                            failures.append(self.config.values[key]["label"] + ": " + redact(exc, self.config.values))
                    if failures:
                        self.refresh_status()
                        raise ValueError("; ".join(failures))
                else:
                    for key in targets:
                        self.engine.stop_output(key)
            elif verb == "start":
                self.engine.start_output(kind)
            else:
                self.engine.stop_output(kind)
            self.store.event(action, f"{kind.title()} {verb} requested")
        elif action == "destination.select":
            identifier = args.get("id")
            if not isinstance(identifier, str) or identifier not in NETWORK_OUTPUTS or type(args.get("value")) is not bool:
                raise ValueError("Choose a destination and use true or false for its selection.")
            values = self.config.snapshot()
            values[identifier]["selected"] = args["value"]
            self.apply_settings(values)
        elif action == "audio_cable.enable":
            if type(args.get("value")) is not bool:
                raise ValueError("Use true or false for the audio cable.")
            values = self.config.snapshot()
            values["audio_cable"]["enabled"] = args["value"]
            self.apply_settings(values)
            self.count("audio_cable_enable" if args["value"] else "audio_cable_disable")
        elif action == "replay.save":
            self.engine.save_replay()
        elif kind == "playlist":
            if verb == "configure":
                settings = args.get("settings", {})
                if not isinstance(settings, dict) or any(key not in self.config.values["playlists"] for key in settings):
                    raise ValueError("Provide valid playlist settings.")
                values = self.config.snapshot()
                values["playlists"].update(copy.deepcopy(settings))
                known = {row["id"] for row in self.library.lists()}
                if any(values["playlists"][key] and values["playlists"][key] not in known for key in ("primary", "secondary")):
                    raise ValueError("Choose an existing playlist.")
                self.apply_settings(values)
            elif verb in {"play", "pause", "toggle", "stop", "next", "previous", "seek", "track"}:
                self.engine.playlist.command(verb, entry_id=args.get("entry"), seconds=args.get("seconds"))
            elif verb == "clear_history":
                self.library.get(args.get("id"))
                self.engine.playlist.clear_history(args["id"])
            else:
                raise ValueError("Unknown playlist command.")
        elif action in {"metadata.configure", "metadata.publish"}:
            values = self.config.snapshot()
            settings = args.get("settings", {})
            if not isinstance(settings, dict) or any(key not in values["metadata"] for key in settings):
                raise ValueError("Provide valid Icecast metadata settings.")
            values["metadata"].update(copy.deepcopy(settings))
            if action == "metadata.publish":
                values["metadata"].update(enabled=True, mode="manual", manual_title=args.get("title"))
            self.apply_settings(values)
            self.count("metadata_publish" if action == "metadata.publish" else "metadata_configure")
        elif action in {"sample.trigger", "sample.stop", "sample.stop_all", "sample.seek", "sample.loop"}:
            identifier = args.get("id")
            if not isinstance(identifier, str):
                raise ValueError("Choose a pad bank in the active scene.")
            source = self.store.source(identifier)
            if source["scene_id"] != self.scene_id or source["kind"] not in PAD_KINDS:
                raise ValueError("Choose a pad bank in the active scene.")
            number = args.get("number")
            if action != "sample.stop_all" and (type(number) is not int or not 1 <= number <= 10):
                raise ValueError("Choose a pad from 1 to 10.")
            if action == "sample.loop":
                if type(args.get("value")) is not bool:
                    raise ValueError("Use true or false for looping.")
                source["settings"]["pads"][str(number)]["loop"] = args["value"]
                self.store.save_source(source)
                self.engine.update_mix(source)
                self.count(source["kind"] + "_loop")
            elif action == "sample.seek":
                seconds = args.get("seconds")
                if type(seconds) not in (int, float):
                    raise ValueError("Provide the seek position in seconds.")
                self.engine.sample_command(identifier, number, position=seconds)
                self.count(source["kind"] + "_seek")
            elif action == "sample.stop":
                self.engine.sample_command(identifier, number, stop=True)
            else:
                self.engine.sample_command(identifier, number if action == "sample.trigger" else None)
            if action == "sample.trigger":
                self.count(source["kind"] + "_trigger")
        elif action in {"source.mute", "source.gain", "source.visible", "source.tracks", "source.local_output"}:
            source = self.mix_source(args.get("id", ""))
            if source["id"] != PLAYLIST_SOURCE_ID and source["scene_id"] != self.scene_id:
                raise ValueError("Select the source's scene first.")
            if action == "source.tracks":
                if not has_audio(source):
                    raise ValueError("Choose a source with audio to assign recording tracks.")
                tracks = validate_tracks(args.get("tracks"))
                source["settings"]["program"] = 1 in tracks
                source["settings"]["recording_tracks"] = {str(number): number in tracks for number in range(2, 7)}
            elif action == "source.local_output":
                if (source["kind"] not in PAD_KINDS and source["id"] != PLAYLIST_SOURCE_ID) or type(args.get("value")) is not bool:
                    raise ValueError("Choose a pad bank and use true or false for local output.")
                source["settings"]["local_output"] = args["value"]
            elif action == "source.gain":
                from .config import number
                number(args.get("value"), -60, 18, "Source gain")
                source["gain_db"] = args["value"]
            else:
                if type(args.get("value")) is not bool:
                    raise ValueError("Use true or false.")
                source["muted" if action == "source.mute" else "visible"] = args["value"]
            self.save_mix_source(source)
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
            for source in self.mix_sources():
                if has_audio(source):
                    source["muted"] = args["value"]
                    self.save_mix_source(source)
        else:
            raise ValueError("Unknown studio command.")
        self.count("remote_action" if remote else "desktop_action")
        self.refresh_status()
        return {"ok": True}

    def collect_completions(self):
        if self.caption_history.collect(self.engine.captions.events):
            self.caption_revision += 1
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
            actual = {key: self.engine.outputs[key].status() if key in self.engine.outputs else {"state": "stopped", "elapsed": 0, "error": ""}
                      for key in (*NETWORK_OUTPUTS, "record", "replay")}
            measured = copy.deepcopy(self.engine.source_levels)
            master = dict(self.engine.master_levels)
            track_levels = copy.deepcopy(self.engine.track_levels)
            ducking_levels = copy.deepcopy(self.engine.ducking_levels)
            sessions = {key: {**actual[key], "session": id(self.engine.outputs[key]) if key in self.engine.outputs else None}
                        for key in ("icecast", "icecast_2")}
        destinations = [{"id": key, "kind": kind, "name": self.config.values[key]["label"],
                         "selected": self.config.values[key]["selected"], "configured": destination_ready(self.config.values, key),
                         **actual[key]} for key, kind in NETWORK_OUTPUTS.items()]
        output_states = {key: actual[key] for key in ("record", "replay")}
        output_states["remote_record"] = self.engine.recordings.status()
        for kind in ("rtmp", "icecast"):
            members = [d for d in destinations if d["kind"] == kind and (d["selected"] or d["state"] in {"starting", "active", "stopping"})]
            phases = {d["state"] for d in members}
            phase = next((value for value in ("active", "starting", "stopping", "failed") if value in phases), "stopped")
            output_states[kind] = {"state": phase, "elapsed": max((d["elapsed"] for d in members), default=0),
                                   "error": "; ".join(d["name"] + ": " + d["error"] for d in members if d["error"]),
                                   "active_count": sum(d["state"] == "active" for d in members),
                                   "selected_count": sum(d["selected"] for d in destinations if d["kind"] == kind)}
        sources = []
        definitions = self.mix_sources()
        for source in definitions:
            sources.append({key: source[key] for key in ("id", "name", "kind", "muted", "visible", "gain_db")})
            sources[-1]["levels"] = measured.get(source["id"], {"peak": -90, "rms": -90})
            sources[-1]["has_audio"] = has_audio(source)
            sources[-1]["tracks"] = source_tracks(source) if has_audio(source) else []
            if source["kind"] in PAD_KINDS:
                sources[-1]["local_output"] = source["settings"].get("local_output", False)
        pads = self.engine.sample_status()
        playlist = self.engine.playlist.status()
        metadata = self.engine.metadata.reconcile(self.config.values, definitions, pads, sessions, playlist)
        state = {"outputs": output_states, "destinations": destinations, "scene_id": self.scene_id, "scenes": self.store.scenes(),
                 "sample_pads": pads, "metadata": metadata, "playlist": playlist,
                 "captions": self.engine.captions.status(), "audio_cable": self.engine.audio_cable.status(),
                 "ducking": {"enabled": self.config.values["ducking"]["enabled"], "rules": ducking_levels},
                 "sources": sources, "master": master,
                 "recording_tracks": [{"number": number, **level} for number, level in track_levels.items()],
                 "replay": self.engine.replay.status() if self.engine.replay else {"seconds": 0, "megabytes": 0, "segments": 0},
                 "exporting": self.engine.exporting, "modules": {**self.config.values["modules"], "remote_record": self.config.values["modules"]["record"] and self.config.values["remote_recording"]["enabled"]},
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
        capture_keys = ("video", "encoder", "recording", "remote_recording", "replay", "modules", "database", "whisper")
        changed_capture = any(old[k] != candidate[k] for k in capture_keys) or any(
            {key: value for key, value in old[section].items() if key != "selected"} !=
            {key: value for key, value in candidate[section].items() if key != "selected"} for section in NETWORK_OUTPUTS)
        if changed_capture and self.engine.is_busy():
            raise ValueError("Stop outputs and finish replay exports before changing capture, output, module or database settings.")
        old_store = self.store
        new_store = None
        migrating = old["database"]["backend"] != candidate["database"]["backend"]
        if migrating:
            if (self.engine.captions.snapshot() or any(runtime.thread.is_alive() for runtime in self.engine.captions.retired)
                    or (old["modules"]["captions"] and any(source["kind"] == "captions" and source["visible"]
                                                           for source in self.engine.sources))):
                raise ValueError("Hide live caption sources and wait for transcription to finish before migrating databases.")
            self.collect_completions()
            if self.engine.playlist_importer.status()["active"] or self.engine.playlist.status()["state"] not in {"stopped", "finished", "failed"}:
                raise ValueError("Stop playlist playback and finish or cancel the import before migrating databases.")
            self.engine.playlist_importer.close()
            self.engine.playlist.close()  # Flush shuffle history before taking the SQL snapshot.
        if old["database"] != candidate["database"]:
            if old["database"]["backend"] == candidate["database"]["backend"]:
                if candidate["database"]["backend"] == "mysql":
                    raise ValueError("Switch to SQLite before changing the MySQL destination.")
            else:
                try:
                    new_store = self.store.migrate(candidate["database"])
                except Exception:
                    self._setup_playlists()
                    raise
        try:
            if self.console:
                self.console.configure(candidate)
            self.config.save(candidate)
        except Exception:
            if new_store:
                new_store.close()
            if migrating:
                self._setup_playlists()
            if self.console:
                self.console.configure(old)
            raise
        if new_store:
            self.store = new_store
            self.caption_history = CaptionHistory(new_store)
            old_store.close()
            self._setup_playlists()
            self.playlist_revision += 1
        elif old["playlists"] != candidate["playlists"] or old["encoder"] != candidate["encoder"] or old["modules"]["playlists"] != candidate["modules"]["playlists"]:
            self.engine.playlist.configure(candidate)
        self.engine.playlist_importer.config = copy.deepcopy(candidate)
        with self.engine.lock:
            self.engine.config = copy.deepcopy(candidate)
        self.engine.recordings.configure(candidate)
        self.engine.set_monitor(candidate["audio"]["monitor"])
        if old["audio_cable"] != candidate["audio_cable"] or self.engine.audio_cable.status()["state"] == "failed":
            self.engine.audio_cable.configure(candidate["audio_cable"]["enabled"])
        if changed_capture:
            self.refresh_sources()
        self.refresh_status()
