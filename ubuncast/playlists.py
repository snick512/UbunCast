"""SQL playlist library and playback ordering, independent of the audio clock."""

from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import random
import uuid

from .config import single_line, number


class PlaylistLibrary:
    def __init__(self, store):
        self.store = store

    def table(self, name):
        return self.store.table("studio", name)

    def query(self, sql, args=(), fetch=False):
        return self.store.query("studio", sql, args, fetch)

    def lists(self):
        return self.query(f"SELECT p.*, (SELECT COUNT(*) FROM {self.table('playlist_entries')} e WHERE e.playlist_id=p.id) AS tracks "
                          f"FROM {self.table('playlists')} p ORDER BY p.position,p.id", fetch=True)

    def get(self, identifier):
        rows = self.query(f"SELECT * FROM {self.table('playlists')} WHERE id=?", (identifier,), True)
        if not rows:
            raise ValueError("Playlist no longer exists.")
        return rows[0]

    def save(self, name, identifier=None, mode="ordered", memory=100):
        single_line(name, "Playlist name", 200)
        if not name.strip():
            raise ValueError("Give the playlist a name.")
        if mode not in {"ordered", "shuffle"}:
            raise ValueError("Choose In order or Real Shuffle.")
        number(memory, 1, 10000, "Real Shuffle memory", True)
        if identifier:
            self.get(identifier)
            self.query(f"UPDATE {self.table('playlists')} SET name=?,mode=?,memory=? WHERE id=?",
                       (name.strip(), mode, memory, identifier))
        else:
            identifier = uuid.uuid4().hex
            self.query(f"INSERT INTO {self.table('playlists')} VALUES (?,?,?,?,?)",
                       (identifier, name.strip(), mode, memory, len(self.lists())))
        return identifier

    def delete(self, identifier):
        with self.store.lock:
            for name in ("playlist_entries", "playlist_state"):
                self.query(f"DELETE FROM {self.table(name)} WHERE playlist_id=?", (identifier,))
            self.query(f"DELETE FROM {self.table('playlists')} WHERE id=?", (identifier,))

    def entries(self, identifier, search=""):
        # Searching remains in SQL, including for large libraries.
        return self.query(f"SELECT * FROM {self.table('playlist_entries')} WHERE playlist_id=? "
                          "AND (title LIKE ? OR artist LIKE ? OR path LIKE ?) ORDER BY position,id",
                          (identifier, *([f"%{search}%"] * 3)), True)

    def contains(self, identifier, path):
        key = hashlib.sha256(str(Path(path).expanduser().resolve()).encode()).hexdigest()
        return bool(self.query(f"SELECT id FROM {self.table('playlist_entries')} WHERE playlist_id=? AND path_key=?",
                               (identifier, key), True))

    def add(self, identifier, path, metadata):
        path = str(Path(path).expanduser().resolve())
        single_line(path, "Media path")
        key = hashlib.sha256(path.encode()).hexdigest()
        duration = metadata.get("duration") or 0.0
        if not math.isfinite(duration) or duration < 0:
            duration = 0.0
        with self.store.lock:
            self.get(identifier)
            existing = self.query(f"SELECT id FROM {self.table('playlist_entries')} WHERE playlist_id=? AND path_key=?",
                                  (identifier, key), True)
            if existing:
                return False
            position = self.query(f"SELECT MAX(position) AS n FROM {self.table('playlist_entries')} WHERE playlist_id=?",
                                  (identifier,), True)[0]["n"]
            self.query(f"INSERT INTO {self.table('playlist_entries')} VALUES (?,?,?,?,?,?,?,?)",
                       (uuid.uuid4().hex, identifier, path, key,
                        str(metadata.get("title") or Path(path).stem)[:512],
                        str(metadata.get("artist") or "")[:512], duration, 0 if position is None else position + 1))
        return True

    def remove(self, identifier, entry_ids):
        with self.store.lock:
            for entry_id in entry_ids:
                self.query(f"DELETE FROM {self.table('playlist_entries')} WHERE playlist_id=? AND id=?", (identifier, entry_id))

    def move(self, identifier, entry_id, direction):
        with self.store.lock:
            entries = self.entries(identifier)
            index = next((i for i, row in enumerate(entries) if row["id"] == entry_id), -1)
            target = index + direction
            if index < 0 or direction not in {-1, 1} or not 0 <= target < len(entries):
                return
            entries[index], entries[target] = entries[target], entries[index]
            for position, row in enumerate(entries):
                self.query(f"UPDATE {self.table('playlist_entries')} SET position=? WHERE id=?", (position, row["id"]))

    def state(self, identifier):
        rows = self.query(f"SELECT state FROM {self.table('playlist_state')} WHERE playlist_id=?", (identifier,), True)
        try:
            state = json.loads(rows[0]["state"]) if rows else {}
            return state if isinstance(state, dict) else {}
        except (ValueError, TypeError):
            return {}

    def save_state(self, identifier, state):
        with self.store.lock:
            if not self.query(f"SELECT id FROM {self.table('playlists')} WHERE id=?", (identifier,), True):
                return
            table = self.table("playlist_state")
            data = json.dumps(state, separators=(",", ":"))
            if self.store.backend == "sqlite":
                sql = f"INSERT INTO {table} VALUES (?,?) ON CONFLICT(playlist_id) DO UPDATE SET state=excluded.state"
            else:
                sql = f"INSERT INTO {table} VALUES (?,?) ON DUPLICATE KEY UPDATE state=VALUES(state)"
            self.query(sql, (identifier, data))


class TrackOrder:
    """UbunTunes-style full-cycle exclusion plus a persistent recent-play log.

    Peeking never consumes a track: cancelled preloads do not burn shuffle picks.
    Identity is the SQL entry id, so edits and reordering preserve cycle history.
    """
    def __init__(self, state=None, rng=None):
        state = state or {}
        self.played = set(state.get("played", []))
        self.recent = list(state.get("recent", []))[-10000:]
        self.last = state.get("last")
        self.rng = rng or random.Random()
        self.pending = None

    def peek(self, ids, mode="ordered", memory=100, repeat=True, exclude=()):
        ids = list(dict.fromkeys(ids))
        allowed = [identifier for identifier in ids if identifier not in exclude]
        if not allowed:
            return None
        if mode == "ordered":
            start = ids.index(self.last) + 1 if self.last in ids else 0
            following = ids[start:] + (ids[:start] if repeat else [])
            return next((identifier for identifier in following if identifier in allowed), None)
        self.played.intersection_update(ids)
        pending = [identifier for identifier in allowed if identifier not in self.played]
        if not pending:
            if not repeat:
                return None
            pending = allowed
        if self.pending in pending:
            return self.pending
        recent = self.recent[-memory:]
        fresh = [identifier for identifier in pending if identifier not in recent]
        older = [identifier for identifier in pending if identifier in recent]
        recency = {identifier: i for i, identifier in enumerate(recent)}
        self.rng.shuffle(fresh)
        older.sort(key=lambda identifier: -math.log1p(-self.rng.random()) / (len(recent) - recency[identifier]))
        choices = fresh + older
        if self.last in choices and len(choices) > 1:
            choices.remove(self.last)
            choices.append(self.last)
        self.pending = choices[0]
        return self.pending

    def commit(self, identifier, ids, mode, memory):
        if mode == "shuffle" and not any(item not in self.played for item in ids):
            self.played.difference_update(ids)
        self.played.add(identifier)
        self.last = identifier
        self.recent = (self.recent + [identifier])[-memory:]
        self.pending = None

    def clear(self, current=None):
        self.played = {current} if current else set()
        self.recent = []
        self.last, self.pending = current, None

    def snapshot(self):
        return {"played": sorted(self.played), "recent": list(self.recent), "last": self.last}


class Rotation:
    """A music-only clock; the player applies due breaks at track boundaries."""
    def __init__(self, settings, rng=None):
        self.rng = rng or random.Random()
        self.settings = copy.deepcopy(settings)
        self.elapsed = 0.0
        self.reset()

    def reset(self):
        self.elapsed = 0.0
        self.target = self.rng.uniform(self.settings["interval_min"], self.settings["interval_max"]) * 60

    def configure(self, settings):
        changed = any(self.settings[key] != settings[key] for key in ("rotation", "secondary", "interval_min", "interval_max"))
        self.settings = copy.deepcopy(settings)
        if changed:
            self.reset()

    def consume(self, frames, role):
        if role == "primary":
            self.elapsed += frames / 48000

    def due(self, extra=0):
        return self.settings["rotation"] and self.elapsed + extra >= self.target - 1e-6

    def count(self, available):
        return min(available, self.rng.randint(self.settings["break_min"], self.settings["break_max"]))
