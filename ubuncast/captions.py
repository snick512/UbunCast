"""Searchable caption history and bounded-memory, atomic subtitle exports."""

from __future__ import annotations

import html
import os
from pathlib import Path
import tempfile
import uuid

from .config import number
from .storage import now


def subtitle_time(seconds, vtt=False):
    milliseconds = max(0, round(seconds * 1000))
    seconds, ms = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{'.' if vtt else ','}{ms:03d}"


class CaptionHistory:
    def __init__(self, store):
        self.store = store

    def collect(self, events):
        import queue
        changed = False
        while True:
            try:
                kind, session, value = events.get_nowait()
            except queue.Empty:
                return changed
            sessions = self.store.table("captions", "sessions")
            if kind == "start":
                self.store.query("captions", f"INSERT INTO {sessions} VALUES (?,?,?,?,?,?,?,?,?)",
                                 (session, value["source_id"], value["source_name"], now(), "",
                                  value["model"], value["language"], value["origin"], ""))
            elif kind == "end":
                self.store.query("captions", f"UPDATE {sessions} SET ended_at=?,error=? WHERE id=?",
                                 (now(), value["error"], session))
            elif kind == "cue":
                table = self.store.table("captions", "cues")
                self.store.query("captions", f"INSERT INTO {table} VALUES (?,?,?,?,?,?)",
                                 (uuid.uuid4().hex, session, value["sequence"], value["start"], value["end"], value["text"]))
            changed = True

    def sessions(self, search=""):
        table, cues = self.store.table("captions", "sessions"), self.store.table("captions", "cues")
        pattern = "%" + search + "%"
        return self.store.query("captions", f"SELECT s.* FROM {table} s WHERE s.source_name LIKE ? OR EXISTS (SELECT 1 FROM {cues} c WHERE c.session_id=s.id AND c.text LIKE ?) ORDER BY s.started_at DESC, s.id DESC LIMIT 200", (pattern, pattern), True)

    def session(self, identifier):
        rows = self.store.query("captions", f"SELECT * FROM {self.store.table('captions','sessions')} WHERE id=?", (identifier,), True)
        if not rows:
            raise ValueError("Choose an existing caption session.")
        return rows[0]

    def cues(self, identifier, search="", limit=300):
        table = self.store.table("captions", "cues")
        return self.store.query("captions", f"SELECT * FROM {table} WHERE session_id=? AND text LIKE ? ORDER BY cue_index DESC LIMIT {min(1000, max(1, int(limit)))}", (identifier, "%" + search + "%"), True)[::-1]

    def export(self, identifier, path, *, offset=0.0):
        """Offset is seconds after source activation; useful for later recordings."""
        session = self.session(identifier)
        number(offset, 0, 604800, "Subtitle export start")
        path = Path(path)
        if path.suffix.lower() not in {".srt", ".vtt"}:
            raise ValueError("Save subtitles as .srt or .vtt.")
        vtt, page, index = path.suffix.lower() == ".vtt", 0, 0
        fd, temporary = tempfile.mkstemp(prefix=".ubuncast-subtitles-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                if vtt:
                    handle.write("WEBVTT\n\n")
                while True:
                    rows = self.store.query("captions", f"SELECT * FROM {self.store.table('captions','cues')} WHERE session_id=? ORDER BY cue_index LIMIT 1000 OFFSET {page * 1000}", (identifier,), True)
                    for cue in rows:
                        start, end = cue["start_seconds"] - session["origin"] - offset, cue["end_seconds"] - session["origin"] - offset
                        if end <= 0:
                            continue
                        start, end = max(0, start), max(.001, end)
                        if round(end * 1000) <= round(start * 1000):
                            end = start + .001
                        index += 1
                        handle.write(f"{index}\n{subtitle_time(start, vtt)} --> {subtitle_time(end, vtt)}\n{html.escape(cue['text'], quote=False)}\n\n")
                    if len(rows) < 1000:
                        break
                    page += 1
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return index
