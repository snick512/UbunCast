"""Small SQL repositories. Studio data and usage counters have separate SQLite files."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import threading
import uuid

from .config import validate_source, single_line, number


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


SCHEMA = {
    "studio": {
        "scenes": "id VARCHAR(64) PRIMARY KEY, name VARCHAR(200) NOT NULL, position INTEGER NOT NULL",
        "sources": "id VARCHAR(64) PRIMARY KEY, scene_id VARCHAR(64) NOT NULL, name VARCHAR(200) NOT NULL, kind VARCHAR(32) NOT NULL, settings TEXT NOT NULL, muted INTEGER NOT NULL, visible INTEGER NOT NULL, gain_db REAL NOT NULL, sort_order INTEGER NOT NULL",
        "recordings": "id VARCHAR(64) PRIMARY KEY, path TEXT NOT NULL, kind VARCHAR(32) NOT NULL, started_at VARCHAR(40) NOT NULL, ended_at VARCHAR(40) NOT NULL, bytes BIGINT NOT NULL",
        "events": "id VARCHAR(64) PRIMARY KEY, at VARCHAR(40) NOT NULL, kind VARCHAR(64) NOT NULL, detail TEXT NOT NULL",
        "playlists": "id VARCHAR(64) PRIMARY KEY, name VARCHAR(200) NOT NULL, mode VARCHAR(16) NOT NULL, memory INTEGER NOT NULL, position INTEGER NOT NULL",
        "playlist_entries": "id VARCHAR(64) PRIMARY KEY, playlist_id VARCHAR(64) NOT NULL, path TEXT NOT NULL, path_key VARCHAR(64) NOT NULL, title VARCHAR(512) NOT NULL, artist VARCHAR(512) NOT NULL, duration REAL NOT NULL, position INTEGER NOT NULL, UNIQUE (playlist_id,path_key)",
        "playlist_state": "playlist_id VARCHAR(64) PRIMARY KEY, state LONGTEXT NOT NULL",
    },
    "usage": {"counters": "day VARCHAR(10) NOT NULL, metric VARCHAR(64) NOT NULL, count BIGINT NOT NULL, PRIMARY KEY (day, metric)"},
    "captions": {
        "sessions": "id VARCHAR(64) PRIMARY KEY, source_id VARCHAR(64) NOT NULL, source_name VARCHAR(200) NOT NULL, started_at VARCHAR(40) NOT NULL, ended_at VARCHAR(40) NOT NULL, model TEXT NOT NULL, language VARCHAR(16) NOT NULL, origin REAL NOT NULL, error TEXT NOT NULL",
        "cues": "id VARCHAR(64) PRIMARY KEY, session_id VARCHAR(64) NOT NULL, cue_index INTEGER NOT NULL, start_seconds REAL NOT NULL, end_seconds REAL NOT NULL, text TEXT NOT NULL, UNIQUE (session_id,cue_index)",
    },
}


class Store:
    def __init__(self, directory: Path, options: dict):
        self.directory, self.options = Path(directory), dict(options)
        self.backend = options["backend"]
        self.lock = threading.RLock()
        self.connections = {}
        try:
            for namespace in SCHEMA:
                if self.backend == "sqlite":
                    path = self.directory / f"{namespace}.sqlite3"
                    connection = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
                    os.chmod(path, 0o600)
                    connection.row_factory = sqlite3.Row
                    connection.execute("PRAGMA journal_mode=WAL")
                    connection.execute("PRAGMA busy_timeout=10000")
                elif self.connections:
                    connection = next(iter(self.connections.values()))
                else:
                    try:
                        import pymysql
                    except ImportError as exc:
                        raise RuntimeError("Install the optional driver: pip install '.[mysql]'") from exc
                    connection = pymysql.connect(host=options["host"], port=options["port"],
                                                 user=options["username"], password=options["password"],
                                                 database=options["name"], charset="utf8mb4",
                                                 connect_timeout=5, read_timeout=10, write_timeout=10,
                                                 autocommit=True, cursorclass=pymysql.cursors.DictCursor)
                self.connections[namespace] = connection
                for table, definition in SCHEMA[namespace].items():
                    suffix = " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4" if self.backend == "mysql" else ""
                    self.query(namespace, f"CREATE TABLE IF NOT EXISTS {self.table(namespace, table)} ({definition}){suffix}")
        except Exception:
            self.close()
            raise

    def table(self, namespace, table):
        if table not in SCHEMA[namespace]:
            raise ValueError("Unknown application table.")
        return f"{namespace}_{table}" if self.backend == "mysql" else table

    def query(self, namespace, sql, args=(), fetch=False):
        with self.lock:
            connection = self.connections[namespace]
            cursor = connection.cursor()
            try:
                cursor.execute(sql.replace("?", "%s") if self.backend == "mysql" else sql, args)
                return [dict(row) for row in cursor.fetchall()] if fetch else cursor.rowcount
            finally:
                cursor.close()

    def scenes(self):
        return self.query("studio", f"SELECT * FROM {self.table('studio', 'scenes')} ORDER BY position, id", fetch=True)

    def add_scene(self, name):
        single_line(name, "Scene name", 200)
        if not name.strip():
            raise ValueError("Give the scene a name.")
        identifier = uuid.uuid4().hex
        self.query("studio", f"INSERT INTO {self.table('studio', 'scenes')} VALUES (?, ?, ?)",
                   (identifier, name.strip(), len(self.scenes())))
        return identifier

    def rename_scene(self, identifier, name):
        single_line(name, "Scene name", 200)
        if not name.strip():
            raise ValueError("Give the scene a name.")
        self.query("studio", f"UPDATE {self.table('studio', 'scenes')} SET name=? WHERE id=?", (name.strip(), identifier))

    def delete_scene(self, identifier):
        if len(self.scenes()) <= 1:
            raise ValueError("Keep at least one scene.")
        self.query("studio", f"DELETE FROM {self.table('studio', 'sources')} WHERE scene_id=?", (identifier,))
        self.query("studio", f"DELETE FROM {self.table('studio', 'scenes')} WHERE id=?", (identifier,))

    def sources(self, scene_id):
        rows = self.query("studio", f"SELECT * FROM {self.table('studio', 'sources')} WHERE scene_id=? ORDER BY sort_order, id", (scene_id,), True)
        for row in rows:
            row["settings"] = json.loads(row["settings"])
            row["muted"], row["visible"] = bool(row["muted"]), bool(row["visible"])
        return rows

    def source(self, identifier):
        rows = self.query("studio", f"SELECT scene_id FROM {self.table('studio', 'sources')} WHERE id=?", (identifier,), True)
        if not rows:
            raise ValueError("Source no longer exists.")
        return next(row for row in self.sources(rows[0]["scene_id"]) if row["id"] == identifier)

    def save_source(self, source):
        settings = validate_source(source["kind"], source["settings"])
        single_line(source["name"], "Source name", 200)
        if not source["name"].strip():
            raise ValueError("Give the source a name.")
        if source["scene_id"] not in {s["id"] for s in self.scenes()}:
            raise ValueError("Scene no longer exists.")
        number(source.get("gain_db", 0), -60, 18, "Source gain")
        identifier = source.get("id") or uuid.uuid4().hex
        table = self.table("studio", "sources")
        values = (source["scene_id"], source["name"].strip(), source["kind"], json.dumps(settings),
                  int(bool(source.get("muted", False))), int(bool(source.get("visible", True))),
                  float(source.get("gain_db", 0)), int(source.get("sort_order", len(self.sources(source["scene_id"])))), identifier)
        exists = self.query("studio", f"SELECT id FROM {table} WHERE id=?", (identifier,), True)
        if exists:
            self.query("studio", f"UPDATE {table} SET scene_id=?,name=?,kind=?,settings=?,muted=?,visible=?,gain_db=?,sort_order=? WHERE id=?", values)
        else:
            self.query("studio", f"INSERT INTO {table} (scene_id,name,kind,settings,muted,visible,gain_db,sort_order,id) VALUES (?,?,?,?,?,?,?,?,?)", values)
        return identifier

    def delete_source(self, identifier):
        self.query("studio", f"DELETE FROM {self.table('studio', 'sources')} WHERE id=?", (identifier,))

    def event(self, kind, detail):
        table = self.table("studio", "events")
        self.query("studio", f"INSERT INTO {table} VALUES (?,?,?,?)", (uuid.uuid4().hex, now(), kind, str(detail)[:1000]))
        # Bounded history, no unbounded memory or ever-growing status log.
        old = self.query("studio", f"SELECT id FROM {table} ORDER BY at DESC, id DESC LIMIT 10000 OFFSET 2000", fetch=True)
        for row in old:
            self.query("studio", f"DELETE FROM {table} WHERE id=?", (row["id"],))

    def events(self, limit=100):
        return self.query("studio", f"SELECT * FROM {self.table('studio', 'events')} ORDER BY at DESC LIMIT {int(limit)}", fetch=True)

    def count(self, metric):
        table, day = self.table("usage", "counters"), now()[:10]
        if self.backend == "sqlite":
            sql = f"INSERT INTO {table} VALUES (?,?,1) ON CONFLICT(day,metric) DO UPDATE SET count=count+1"
        else:
            sql = f"INSERT INTO {table} VALUES (?,?,1) ON DUPLICATE KEY UPDATE count=count+1"
        self.query("usage", sql, (day, metric))

    def stats(self):
        return self.query("usage", f"SELECT metric,SUM(count) AS total FROM {self.table('usage','counters')} GROUP BY metric ORDER BY metric", fetch=True)

    def add_recording(self, path, kind, started_at):
        path = Path(path)
        if not path.is_file():
            return
        self.query("studio", f"INSERT INTO {self.table('studio', 'recordings')} VALUES (?,?,?,?,?,?)",
                   (uuid.uuid4().hex, str(path), kind, started_at, now(), path.stat().st_size))

    def recordings(self, search=""):
        return self.query("studio", f"SELECT * FROM {self.table('studio','recordings')} WHERE path LIKE ? ORDER BY started_at DESC LIMIT 500", (f"%{search}%",), True)

    def migrate(self, options):
        """Copy every application table, validate counts, then return the new repository.

        Existing MySQL tables must be empty. Returning to SQLite keeps a backup of
        both previous SQLite databases. The caller writes JSON only after success.
        """
        with self.lock:
            snapshot = {(n, t): self.query(n, f"SELECT * FROM {self.table(n,t)}", fetch=True)
                        for n, tables in SCHEMA.items() for t in tables}
            if options["backend"] == "sqlite":
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                for n in SCHEMA:
                    path = self.directory / f"{n}.sqlite3"
                    if path.exists():
                        src = sqlite3.connect(path)
                        backup_path = self.directory / f"{n}-{stamp}.backup.sqlite3"
                        dest = sqlite3.connect(backup_path)
                        os.chmod(backup_path, 0o600)
                        try:
                            src.backup(dest)
                        finally:
                            src.close()
                            dest.close()
            target = Store(self.directory, options)
            try:
                for n, tables in SCHEMA.items():
                    if target.backend == "mysql":
                        for t in tables:
                            if target.query(n, f"SELECT COUNT(*) AS n FROM {target.table(n,t)}", fetch=True)[0]["n"]:
                                raise ValueError("Destination MySQL tables contain data. Choose an empty database to avoid overwriting it.")
                connections = list({id(c): c for c in target.connections.values()}.values())
                for connection in connections:
                    connection.begin() if target.backend == "mysql" else connection.execute("BEGIN IMMEDIATE")
                for (n, t), rows in snapshot.items():
                    table = target.table(n, t)
                    target.query(n, f"DELETE FROM {table}")
                    for row in rows:
                        fields = ",".join(row)
                        placeholders = ",".join("?" for _ in row)
                        target.query(n, f"INSERT INTO {table} ({fields}) VALUES ({placeholders})", tuple(row.values()))
                    result = target.query(n, f"SELECT COUNT(*) AS n FROM {table}", fetch=True)[0]["n"]
                    if result != len(rows):
                        raise RuntimeError("Database import verification failed.")
                for connection in connections:
                    connection.commit()
                return target
            except Exception:
                for connection in {id(c): c for c in target.connections.values()}.values():
                    connection.rollback()
                target.close()
                raise

    def close(self):
        for connection in {id(c): c for c in self.connections.values()}.values():
            connection.close()
        self.connections.clear()
