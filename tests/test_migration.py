"""Exercise migration transactions with an isolated DB-API MySQL test adapter.

The adapter translates MySQL placeholders / DDL to SQLite for deterministic
fault injection; real MySQL connectivity is a separate deployment check.
"""

from pathlib import Path
import re
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ubuncast.config import Config, source_defaults
from ubuncast.storage import SCHEMA, Store
from ubuncast.playlists import PlaylistLibrary
from ubuncast.captions import CaptionHistory
import queue


class Cursor:
    def __init__(self, connection):
        self.owner = connection
        self.cursor = connection.raw.cursor()

    def execute(self, sql, args):
        if self.owner.failures and sql.startswith("INSERT INTO usage_counters"):
            self.owner.failures.pop()
            raise RuntimeError("Injected import failure")
        sql = re.sub(r" ENGINE=InnoDB DEFAULT CHARSET=utf8mb4$", "", sql)
        sql = sql.replace("%s", "?").replace("ON DUPLICATE KEY UPDATE count=count+1", "ON CONFLICT(day,metric) DO UPDATE SET count=count+1")
        self.cursor.execute(sql, args)

    @property
    def rowcount(self):
        return self.cursor.rowcount

    def fetchall(self):
        return self.cursor.fetchall()

    def close(self):
        self.cursor.close()


class Connection:
    def __init__(self, path, failures):
        self.raw = sqlite3.connect(path, isolation_level=None)
        self.raw.row_factory = sqlite3.Row
        self.failures = failures

    def cursor(self):
        return Cursor(self)

    def begin(self):
        self.raw.execute("BEGIN")

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.config = Config(self.directory)
        self.store = Store(self.directory, self.config.values["database"])
        self.scene = self.store.add_scene("Preserve me")
        self.source = self.store.save_source({"scene_id": self.scene, "name": "USB mic", "kind": "microphone", "settings": source_defaults("microphone"), "gain_db": -7, "muted": True})
        title = source_defaults("now_playing")
        title["now_playing"].update(position="top", alignment="right", prefix="On air:")
        self.song_title = self.store.save_source({"scene_id": self.scene, "name": "Song title", "kind": "now_playing", "settings": title})
        self.store.count("console_login")
        self.store.event("test", "Migration marker")
        caption_events = queue.Queue()
        caption_events.put(("start", "caption-session", {"source_id": "caption", "source_name": "Interview",
                                                           "model": "base.en", "language": "en", "origin": 12}))
        caption_events.put(("cue", "caption-session", {"sequence": 0, "start": 12.2, "end": 13.1,
                                                         "text": "Preserve this caption"}))
        CaptionHistory(self.store).collect(caption_events)
        file = self.directory / "saved.mkv"
        file.write_bytes(b"recording")
        self.store.add_recording(file, "record", "2026-12-04T00:00:00+00:00")
        library = PlaylistLibrary(self.store)
        self.playlist = library.save("Station music", mode="shuffle", memory=250)
        library.add(self.playlist, file, {"title": "Migration song", "artist": "Ty", "duration": 60})
        self.playlist_state = {"played": [library.entries(self.playlist)[0]["id"]], "recent": [], "last": None}
        library.save_state(self.playlist, self.playlist_state)
        self.options = {**self.config.values["database"], "backend": "mysql", "name": "test"}
        self.destination = self.directory / "mysql-adapter.sqlite3"
        self.failures = []
        self.driver = SimpleNamespace(connect=lambda **kwargs: Connection(self.destination, self.failures), cursors=SimpleNamespace(DictCursor=object))
        self.patcher = patch.dict(sys.modules, {"pymysql": self.driver})
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.store.close()
        self.temporary.cleanup()

    def test_all_tables_round_trip_and_previous_sqlite_is_backed_up(self):
        mysql = self.store.migrate(self.options)
        self.store.close()
        self.store = mysql
        self.assertEqual(self.store.source(self.source)["gain_db"], -7)
        self.assertTrue(self.store.source(self.source)["muted"])
        self.assertEqual(self.store.source(self.song_title)["settings"]["now_playing"]["alignment"], "right")
        self.assertEqual(len(self.store.recordings("saved")), 1)
        self.assertEqual(self.store.events()[0]["detail"], "Migration marker")
        self.assertEqual(CaptionHistory(self.store).cues("caption-session")[0]["text"], "Preserve this caption")
        self.assertEqual(self.store.stats()[0]["total"], 1)
        self.assertEqual(PlaylistLibrary(self.store).entries(self.playlist)[0]["title"], "Migration song")
        self.assertEqual(PlaylistLibrary(self.store).state(self.playlist), self.playlist_state)
        extra = self.store.add_scene("Added in MySQL")
        sqlite = self.store.migrate(self.config.values["database"])
        self.store.close()
        self.store = sqlite
        self.assertEqual({s["id"] for s in self.store.scenes()}, {self.scene, extra})
        self.assertEqual(self.store.source(self.song_title)["settings"]["now_playing"]["prefix"], "On air:")
        self.assertEqual(CaptionHistory(self.store).session("caption-session")["origin"], 12)
        self.assertEqual(CaptionHistory(self.store).cues("caption-session")[0]["text"], "Preserve this caption")
        self.assertEqual(PlaylistLibrary(self.store).get(self.playlist)["memory"], 250)
        self.assertEqual(PlaylistLibrary(self.store).state(self.playlist), self.playlist_state)
        backups = list(self.directory.glob("*.backup.sqlite3"))
        self.assertEqual(len(backups), 3)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in backups))

    def test_nonempty_target_is_not_overwritten(self):
        target = self.store.migrate(self.options)
        try:
            target.rename_scene(self.scene, "Keep target data")
            with self.assertRaisesRegex(ValueError, "contain data"):
                self.store.migrate(self.options)
            self.assertEqual(target.scenes()[0]["name"], "Keep target data")
            self.assertEqual(self.store.scenes()[0]["name"], "Preserve me")
        finally:
            target.close()

    def test_failed_import_rolls_back_every_namespace_and_can_retry(self):
        self.failures.append(True)
        with self.assertRaisesRegex(RuntimeError, "Injected"):
            self.store.migrate(self.options)
        connection = sqlite3.connect(self.destination)
        try:
            for namespace, tables in SCHEMA.items():
                for table in tables:
                    self.assertEqual(connection.execute(f"SELECT COUNT(*) FROM {namespace}_{table}").fetchone()[0], 0)
        finally:
            connection.close()
        self.assertEqual(self.store.source(self.source)["name"], "USB mic")
        target = self.store.migrate(self.options)
        try:
            self.assertEqual(target.stats()[0]["total"], 1)
        finally:
            target.close()


if __name__ == "__main__":
    unittest.main()
