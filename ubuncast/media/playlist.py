"""Global playlist playout with bounded FFmpeg lookahead and off-clock SQL work."""

from __future__ import annotations

import copy
from pathlib import Path
import queue
import subprocess
import threading
import time

import numpy as np

from ..config import PLAYLIST_SOURCE_ID, PLAYLIST_FORMATS, source_defaults
from ..playlists import PlaylistLibrary, TrackOrder, Rotation
from .isolation import isolation_plan
from .pad_timing import AudioVoice, probe_pad_media


def playlist_source(config):
    settings = source_defaults("audio_file")
    settings.update({key: copy.deepcopy(config["playlists"][key]) for key in
                     ("program", "radio", "monitor", "local_output", "recording_tracks")})
    return {"id": PLAYLIST_SOURCE_ID, "scene_id": "", "name": "Playlist player", "kind": "audio_file",
            "settings": settings, "gain_db": config["playlists"]["gain_db"],
            "muted": config["playlists"]["muted"], "visible": False}


class PlaylistImporter:
    """One cancellable importer. No media decoding or folder walks on the GUI."""
    def __init__(self, library, config):
        self.library, self.config = library, copy.deepcopy(config)
        self.jobs = queue.Queue(maxsize=2)
        self.events = queue.Queue(maxsize=1)
        self.cancelled = threading.Event()
        self.closed = threading.Event()
        self.lock = threading.Lock()
        self.progress = self._progress()
        self.thread = threading.Thread(target=self._work, name="playlist-import", daemon=True)
        self.thread.start()

    def submit(self, identifier, paths):
        if not isinstance(paths, list) or not paths or len(paths) > 10000 or any(not isinstance(path, (str, Path)) or not str(path) for path in paths):
            raise ValueError("Choose files or a folder to import.")
        playlist = self.library.get(identifier)
        with self.lock:
            if self.closed.is_set():
                raise ValueError("The playlist importer has stopped. Reopen the studio before importing.")
            if self.progress["active"] or not self.jobs.empty():
                raise ValueError("Wait for the current import, or cancel it first.")
            self.cancelled.clear()
            self.progress = self._progress(active=True, name="Preparing import…", playlist=identifier, playlist_name=playlist["name"])
            self.jobs.put_nowait((identifier, list(paths), copy.deepcopy(self.config)))

    @staticmethod
    def _progress(**values):
        return {"active": False, "added": 0, "skipped": 0, "failed": 0, "unsupported": 0,
                "name": "", "error": "", "errors": [], "playlist": "", "playlist_name": "", **values}

    def status(self):
        with self.lock:
            return copy.deepcopy(self.progress)

    def _notify(self, identifier):
        # The GUI only needs to know that the library changed, not every file.
        try:
            self.events.put_nowait(identifier)
        except queue.Full:
            pass

    def _failure(self, path, exc):
        if isinstance(exc, FileNotFoundError) and getattr(exc, "filename", None) not in (None, str(path)):
            reason = "ffprobe was not found. Check its executable in Studio settings → Video & audio."
        elif isinstance(exc, subprocess.TimeoutExpired):
            reason = "Media inspection timed out. Check that the file or mounted folder is accessible."
        else:
            reason = str(exc) or type(exc).__name__
        message = f"{Path(path).name}: {reason}"[:500]
        with self.lock:
            self.progress["failed"] += 1
            self.progress["error"] = message
            if len(self.progress["errors"]) < 5:
                self.progress["errors"].append(message)

    def _paths(self, paths):
        pending = [Path(path).expanduser() for path in reversed(paths)]
        while pending:
            if self.cancelled.is_set() or self.closed.is_set():
                return
            path = pending.pop()
            try:
                if not path.exists():
                    raise ValueError("File or folder was not found or is inaccessible.")
                if path.is_dir():
                    entries = sorted(path.iterdir(), key=lambda item: item.name.casefold())
                    pending.extend(item for item in reversed(entries) if not (item.is_symlink() and item.is_dir()))
                elif path.suffix.lower() in PLAYLIST_FORMATS:
                    yield path
                else:
                    with self.lock:
                        self.progress["unsupported"] += 1
            except (OSError, ValueError, RuntimeError) as exc:
                # A bad subfolder must not discard the rest of a selected tree.
                self._failure(path, exc)

    def _work(self):
        while not self.closed.is_set():
            try:
                identifier, paths, config = self.jobs.get(timeout=.1)
            except queue.Empty:
                continue
            try:
                last_change = 0
                for path in self._paths(paths):
                    if self.cancelled.is_set() or self.closed.is_set():
                        break
                    with self.lock:
                        self.progress["name"] = path.name
                    try:
                        if not path.is_file():
                            raise ValueError("Media file not found.")
                        if self.library.contains(identifier, path):
                            added = False
                        else:
                            metadata = probe_pad_media(str(path), config)
                            added = self.library.add(identifier, path, metadata)
                        with self.lock:
                            self.progress["added" if added else "skipped"] += 1
                        if added and time.monotonic() - last_change >= .25:
                            self._notify(identifier)
                            last_change = time.monotonic()
                    except Exception as exc:
                        self._failure(path, exc)
            except Exception as exc:
                self._failure(Path(paths[0]), exc)
            finally:
                with self.lock:
                    if self.cancelled.is_set():
                        result = "Import cancelled"
                    elif not (self.progress["added"] or self.progress["skipped"]):
                        result = "Import failed" if self.progress["failed"] else "No supported media files found"
                    else:
                        result = "Import complete"
                    self.progress["name"] = result
                    self._notify(identifier)
                    self.progress["active"] = False

    def close(self):
        self.closed.set()
        self.cancelled.set()
        self.thread.join(timeout=6)


class PlaylistPlayer:
    """Two finite decoders at most; all subprocess and database work is on a worker.

    The audio thread only takes PCM, updates the music clock and swaps a ready
    voice. SQL history is saved by the worker after a track actually starts.
    """
    def __init__(self, library, config):
        self.library, self.config = library, copy.deepcopy(config)
        self.settings = copy.deepcopy(config["playlists"])
        self.lock = threading.RLock()
        self.closed, self.wake = threading.Event(), threading.Event()
        self.catalog, self.orders = {}, {}
        self.current = self.upcoming = None
        self.retired, self.dirty = [], set()
        self.reload_needed = True
        self.generation = 0
        self.playing = False
        self.requested = None
        self.error = ""
        self.state = "stopped"
        self.rotation = Rotation(self.settings)
        self.break_left, self.break_seen = 0, set()
        self.in_break = False
        self.planned_count = None
        self.failed = set()
        self.history, self.history_cursor = [], -1
        self.events = queue.Queue()
        self.started = 0.0
        self.thread = threading.Thread(target=self._work, name="playlist-playout", daemon=True)
        self.thread.start()

    def configure(self, config):
        with self.lock:
            encoder_changed = self.config["encoder"] != config["encoder"]
            primary_changed = self.settings["primary"] != config["playlists"]["primary"]
            scheduling_changed = any(self.settings[key] != config["playlists"][key] for key in
                                     ("secondary", "repeat", "rotation", "interval_min", "interval_max", "break_min", "break_max"))
            self.config = copy.deepcopy(config)
            self.settings = copy.deepcopy(config["playlists"])
            self.rotation.configure(self.settings)
            if primary_changed or not config["modules"]["playlists"]:
                self._stop()
                self.history, self.history_cursor = [], -1
            elif scheduling_changed or encoder_changed:
                if not self.settings["rotation"]:
                    self.break_left = 0
                self._invalidate()
            self.reload_needed |= primary_changed
        self.wake.set()

    def reload(self):
        with self.lock:
            self.reload_needed = True
            self.failed.clear()
            self._invalidate()
        self.wake.set()

    def clear_history(self, identifier):
        with self.lock:
            current = self.current["entry"]["id"] if self.current and self.current["playlist"] == identifier else None
            self.orders.setdefault(identifier, TrackOrder()).clear(current)
            self.dirty.add(identifier)
            self._invalidate()
        self.wake.set()

    def _invalidate(self):
        self.generation += 1
        self.planned_count = None
        if self.upcoming:
            self.retired.append(self.upcoming["voice"])
            self.upcoming = None

    def _stop(self):
        self._invalidate()
        if self.current:
            self.retired.append(self.current["voice"])
        self.current = None
        self.playing, self.requested, self.state = False, None, "stopped"
        self.break_left, self.break_seen = 0, set()
        self.in_break = False
        self.rotation.reset()
        self.failed.clear()

    def command(self, verb, entry_id=None, seconds=None):
        with self.lock:
            if verb != "stop" and not self.config["modules"]["playlists"]:
                raise ValueError("Enable Playlists in Studio settings first.")
            if verb == "stop":
                self._stop()
            elif verb in {"play", "pause", "toggle"}:
                if verb == "pause" or (verb == "toggle" and self.playing):
                    self.playing = False
                    self.state = "paused" if self.current else "stopped"
                else:
                    if not self.settings["primary"]:
                        raise ValueError("Choose a primary playlist first.")
                    primary = self.catalog.get(self.settings["primary"])
                    if primary and not primary["entries"] and not self.current and not self.reload_needed:
                        raise ValueError("The primary playlist is empty. Add files before pressing Play.")
                    if self.current and not self.playing:
                        self.started = time.monotonic()
                    if self.state == "finished" and self.settings["primary"] in self.orders:
                        self.orders[self.settings["primary"]].clear()
                        self.history, self.history_cursor = [], -1
                    self.playing = True
                    self.error = ""
                    self.failed.clear()
                    self.state = "playing" if self.current else "loading"
                    if not self.current and not self.requested:
                        self.requested = {"kind": "advance"}
            elif verb == "seek":
                if type(seconds) not in (float, int) or not np.isfinite(seconds) or seconds < 0:
                    raise ValueError("Choose a nonnegative seek position in seconds.")
                if not self.current:
                    raise ValueError("Start a playlist track before seeking.")
                duration = self.current["entry"]["duration"]
                if duration > 0:
                    seconds = min(float(seconds), max(0, duration - .001))
                self._invalidate()
                self.requested = {"kind": "seek", "plan": self._plan(self.current), "seconds": seconds}
                self.state = "loading"
            elif verb in {"next", "previous", "track"}:
                plan = None
                if verb == "previous" and self.history_cursor > 0:
                    for index in range(self.history_cursor - 1, -1, -1):
                        pid, eid = self.history[index]
                        plan = self._entry_plan(pid, eid, "primary", history_index=index)
                        if plan and eid not in self.failed:
                            break
                        plan = None
                elif verb == "track":
                    if not isinstance(entry_id, str) or not entry_id:
                        raise ValueError("Choose a track from the primary playlist.")
                    plan = self._entry_plan(self.settings["primary"], entry_id, "primary")
                    if not plan and not self.reload_needed:
                        raise ValueError("Choose a track from the primary playlist.")
                if verb == "previous" and not plan and self.current:
                    return self.command("seek", seconds=0)
                if verb in {"track", "previous"}:
                    self.break_left, self.break_seen = 0, set()
                    if self.in_break:
                        self.rotation.reset()
                    self.in_break = False
                elif self.current and self.current["role"] == "secondary" and self.break_left == 0:
                    self.rotation.reset()
                    self.in_break = False
                self._invalidate()
                if self.current:
                    self.retired.append(self.current["voice"])
                self.current = None
                self.requested = ({"kind": "track", "entry_id": entry_id} if verb == "track" else
                                  {"kind": "advance", "plan": plan})
                self.playing, self.state, self.error = True, "loading", ""
            else:
                raise ValueError("Unknown playlist command.")
        self.wake.set()

    @staticmethod
    def _plan(prepared):
        return {key: value for key, value in prepared.items() if key != "voice"}

    def _entry_plan(self, identifier, entry_id, role, **extra):
        catalog = self.catalog.get(identifier)
        entry = catalog["by_id"].get(entry_id) if catalog else None
        return {"playlist": identifier, "entry": entry, "role": role, **extra} if entry else None

    def _candidate(self, after_current=False, primary_only=False):
        primary, secondary = self.settings["primary"], self.settings["secondary"]
        extra = 0
        if after_current and self.current and self.current["role"] == "primary":
            duration = self.current["entry"]["duration"]
            extra = max(0, duration - self.current["voice"].position) if duration else 0
        in_break = self.in_break
        begin = not primary_only and not in_break and self.rotation.due(extra)
        role = "secondary" if not primary_only and (self.break_left > 0 or begin) else "primary"
        identifier = secondary if role == "secondary" else primary
        catalog = self.catalog.get(identifier)
        if not catalog or not catalog["entries"]:
            if role == "secondary":
                # An empty commercial list never prevents the music from continuing.
                identifier, role, begin = primary, "primary", False
                catalog = self.catalog.get(identifier)
            if not catalog or not catalog["entries"]:
                return None
        ids = [row["id"] for row in catalog["entries"]]
        excluded = self.failed | (self.break_seen if role == "secondary" and not begin else set())
        if role == "primary" and self.history_cursor + 1 < len(self.history):
            for index in range(self.history_cursor + 1, len(self.history)):
                pid, eid = self.history[index]
                if pid == primary and eid not in excluded:
                    plan = self._entry_plan(pid, eid, role, history_index=index)
                    if plan:
                        return plan
        eid = self.orders[identifier].peek(ids, catalog["mode"], catalog["memory"],
                                           repeat=True if role == "secondary" else self.settings["repeat"], exclude=excluded)
        if not eid:
            if role == "secondary":
                plan = self._candidate(after_current, primary_only=True)
                if plan:
                    plan["reset_rotation"] = True
                return plan
            return None
        plan = self._entry_plan(identifier, eid, role)
        if begin:
            if self.planned_count is None:
                self.planned_count = self.rotation.count(len(set(ids) - self.failed))
            plan["break_count"] = self.planned_count
        return plan

    def _activate(self, prepared, seeking=False):
        if self.current:
            self.retired.append(self.current["voice"])
        self.current = prepared
        self.state = "playing" if self.playing else "paused"
        if seeking:
            return
        identifier, entry, role = prepared["playlist"], prepared["entry"], prepared["role"]
        catalog = self.catalog.get(identifier)
        if catalog:
            self.orders[identifier].commit(entry["id"], [row["id"] for row in catalog["entries"] if row["id"] not in self.failed], catalog["mode"], catalog["memory"])
            self.dirty.add(identifier)
        if role == "secondary":
            self.in_break = True
            if "break_count" in prepared:
                self.break_left = prepared["break_count"]
                self.break_seen.clear()
                self.events.put("playlist_rotation")
            self.break_left = max(0, self.break_left - 1)
            self.break_seen.add(entry["id"])
        else:
            if self.in_break or prepared.get("reset_rotation"):
                self.rotation.reset()
                self.break_seen.clear()
                self.in_break = False
            if "history_index" in prepared:
                self.history_cursor = prepared["history_index"]
            else:
                del self.history[self.history_cursor + 1:]
                self.history.append((identifier, entry["id"]))
                self.history = self.history[-100:]
                self.history_cursor = len(self.history) - 1
        self.started = time.monotonic()
        self.events.put("playlist_track")

    def pull(self):
        with self.lock:
            if not self.playing or not self.current or self.requested:
                return None
            blocks, used = [], 0
            # A short track can end inside a mixer block. Splice the ready next
            # track into its tail instead of inserting a padded silent block.
            for _ in range(2):
                voice = self.current["voice"]
                data = voice.take(960 - used)
                if data is not None and len(data):
                    blocks.append(data)
                    used += len(data)
                    was_due = self.rotation.due()
                    self.rotation.consume(len(data), self.current["role"])
                    if not was_due and self.rotation.due() and self.upcoming and self.upcoming["role"] == "primary":
                        self._invalidate()
                        self.wake.set()
                ended = voice.drained or (voice.state == "failed" and not voice.ready)
                if voice.state == "failed":
                    self.failed.add(self.current["entry"]["id"])
                    self.error = "Skipped interrupted track: " + self.current["entry"]["title"]
                if not ended or used >= 960:
                    break
                if self.upcoming and self.upcoming["voice"].ready:
                    prepared, self.upcoming = self.upcoming, None
                    self._activate(prepared)
                    self.planned_count = None
                    self.wake.set()
                else:
                    self.requested = {"kind": "advance"}
                    self.state = "loading"
                    self.wake.set()
                    break
            if not used:
                return None
            result = np.zeros((960, 2), dtype=np.float32)
            result[:used] = np.concatenate(blocks)
            return result

    def _decode(self, plan, seconds=0):
        source = playlist_source(self.config)
        source["settings"].update(path=plan["entry"]["path"], loop=False)
        if not Path(source["settings"]["path"]).is_file():
            raise ValueError("File is missing")
        processing = isolation_plan(source["settings"]["processing"], self.config["encoder"]["ffmpeg"])
        voice = AudioVoice(source, self.config, processing, start_seconds=seconds, duration=plan["entry"]["duration"] or None)
        voice.start()
        return {**plan, "voice": voice}

    def _work(self):
        while not self.closed.is_set():
            try:
                self._step()
            except Exception as exc:
                with self.lock:
                    self.error = "Playlist: " + str(exc)[:400]
                    self.state, self.playing = "failed", False
            self.wake.wait(.015)
            self.wake.clear()
        self._flush()
        with self.lock:
            voices = self.retired + [p["voice"] for p in (self.current, self.upcoming) if p]
            self.retired, self.current, self.upcoming = [], None, None
        for voice in voices:
            voice.stop()

    def _flush(self):
        with self.lock:
            states = [(identifier, self.orders[identifier].snapshot()) for identifier in self.dirty if identifier in self.orders]
            self.dirty.clear()
        for identifier, state in states:
            self.library.save_state(identifier, state)

    def _step(self):
        self._flush()
        with self.lock:
            retired, self.retired = self.retired, []
            reload_needed, self.reload_needed = self.reload_needed, False
        for voice in retired:
            voice.stop()
        if reload_needed:
            catalogs = {}
            new_orders = {}
            for row in self.library.lists():
                entries = self.library.entries(row["id"])
                catalogs[row["id"]] = {**row, "entries": entries, "by_id": {e["id"]: e for e in entries}}
                if row["id"] not in self.orders:
                    new_orders[row["id"]] = TrackOrder(self.library.state(row["id"]))
            with self.lock:
                if self.reload_needed:
                    return
                self.catalog = catalogs
                for identifier, order in new_orders.items():
                    self.orders.setdefault(identifier, order)
        with self.lock:
            if self.reload_needed:
                return
            request = self.requested
            generation = self.generation
            if request:
                plan = (self._entry_plan(self.settings["primary"], request["entry_id"], "primary") if request["kind"] == "track"
                        else request.get("plan") or self._candidate())
                if not plan:
                    primary_entries = self.catalog.get(self.settings["primary"], {}).get("entries", [])
                    failed = bool(primary_entries) and all(entry["id"] in self.failed for entry in primary_entries)
                    self._stop()
                    self.state = "failed" if failed else "finished"
                    if failed:
                        self.error = "No playable tracks remain. Check the media files, then press Play to retry."
                    elif request["kind"] == "track":
                        self.error = "The selected track is no longer in the primary playlist. Choose another track."
                    return
                seconds = request.get("seconds", 0)
            elif self.current and not self.upcoming:
                plan = self._candidate(after_current=True)
                seconds = 0
            else:
                return
            if not plan:
                return
        try:
            prepared = self._decode(plan, seconds)
        except Exception as exc:
            with self.lock:
                if generation != self.generation:
                    return
                self.failed.add(plan["entry"]["id"])
                self.orders[plan["playlist"]].pending = None
                self.error = f"Skipped {plan['entry']['title']}: {str(exc)[:200]}"
                if request and request["kind"] == "seek":
                    self.requested = None
                    self.state = "playing" if self.playing else "paused"
            return
        # Prime off-clock; cancellation is checked while waiting for bounded PCM.
        deadline = time.monotonic() + 6
        voice = prepared["voice"]
        while not voice.ready and not voice.drained and voice.state != "failed" and time.monotonic() < deadline:
            with self.lock:
                cancelled = generation != self.generation
            if cancelled or self.closed.wait(.01):
                break
        with self.lock:
            if generation != self.generation or self.closed.is_set():
                self.retired.append(voice)
            elif not voice.ready:
                self.retired.append(voice)
                self.failed.add(plan["entry"]["id"])
                self.orders[plan["playlist"]].pending = None
                self.error = "Skipped unreadable track: " + plan["entry"]["title"]
                if request and request["kind"] == "seek":
                    self.requested = None
                    self.state = "playing" if self.playing else "paused"
            elif request:
                self.requested = None
                self._activate(prepared, seeking=request["kind"] == "seek")
                self.planned_count = None
            else:
                # EOF can arrive while this worker is opening the lookahead.
                # Reuse that voice for the pending advance instead of opening a
                # duplicate decoder and later replaying the same track twice.
                live_request = self.requested
                expected = self._candidate(after_current=live_request is None)
                same = expected and all(expected.get(key) == plan.get(key) for key in
                                        ("playlist", "entry", "role", "history_index", "break_count", "reset_rotation"))
                if not same:
                    self.retired.append(voice)
                elif live_request and live_request["kind"] == "advance":
                    self.requested = None
                    self._activate(prepared)
                    self.planned_count = None
                else:
                    self.upcoming = prepared

    def status(self):
        with self.lock:
            def public(prepared):
                if not prepared:
                    return None
                return {**{key: prepared["entry"][key] for key in ("id", "title", "artist", "duration")},
                        "playlist": prepared["playlist"], "role": prepared["role"]}
            current = public(self.current)
            position = self.current["voice"].position if self.current else 0
            return {"state": self.state, "playing": self.playing, "current": current,
                    "next": public(self.upcoming), "position": position, "error": self.error,
                    "started": self.started, "music_seconds": self.rotation.elapsed,
                    "break_after": self.rotation.target, "break_left": self.break_left,
                    "loading": self.reload_needed or self.requested is not None}

    def close(self):
        self.closed.set()
        self.wake.set()
        self.thread.join(timeout=12)
