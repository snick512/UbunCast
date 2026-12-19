"""Searchable events, aggregate usage and an upload ledger in SQLite by default."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading
import time
import uuid


SCHEMA = {
    "events": "id VARCHAR(32) PRIMARY KEY, at DOUBLE NOT NULL, level VARCHAR(16) NOT NULL, message TEXT NOT NULL",
    "usage": "day VARCHAR(10) NOT NULL, kind VARCHAR(16) NOT NULL, count BIGINT NOT NULL, PRIMARY KEY(day, kind)",
    "uploads": "target VARCHAR(64) NOT NULL, object_key VARCHAR(512) NOT NULL, at DOUBLE NOT NULL, bytes BIGINT NOT NULL, PRIMARY KEY(target, object_key)",
    "broadcasts": "id VARCHAR(32) PRIMARY KEY, started DOUBLE NOT NULL, ended DOUBLE, segments BIGINT NOT NULL",
    "recordings": "id VARCHAR(32) PRIMARY KEY, session VARCHAR(32) NOT NULL, filename VARCHAR(96) NOT NULL, "
                  "started DOUBLE NOT NULL, ended DOUBLE, state VARCHAR(16) NOT NULL, tracks VARCHAR(16) NOT NULL, "
                  "bytes BIGINT NOT NULL, duration DOUBLE NOT NULL, error TEXT NOT NULL",
}


class Store:
    def __init__(self, directory, settings):
        self.path = Path(directory) / "relay.sqlite3"
        self.lock = threading.RLock()
        self.engine = settings["engine"]
        if self.engine == "sqlite":
            self.connection = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.connection.execute("PRAGMA busy_timeout=5000")
            self.path.chmod(0o600)
        else:
            self.connection = self.mysql(settings)
        self.schema(self.connection, self.engine)

    @staticmethod
    def mysql(settings):
        try:
            import pymysql
        except ImportError as exc:
            raise ValueError("Install the optional MySQL driver with ./install.sh --mysql.") from exc
        return pymysql.connect(host=settings["host"], port=settings["port"], user=settings["user"],
                               password=settings["password"], database=settings["name"], charset="utf8mb4",
                               autocommit=True, connect_timeout=5, read_timeout=10, write_timeout=10)

    @staticmethod
    def schema(connection, engine):
        for table, fields in SCHEMA.items():
            suffix = " ENGINE=InnoDB" if engine == "mysql" else ""
            cursor = connection.cursor()
            try:
                cursor.execute(f"CREATE TABLE IF NOT EXISTS {table} ({fields})" + suffix)
            finally:
                cursor.close()

    def query(self, sql, parameters=()):
        with self.lock:
            cursor = self.connection.cursor()
            try:
                cursor.execute(sql.replace("?", "%s") if self.engine == "mysql" else sql, parameters)
                if cursor.description:
                    names = [col[0] for col in cursor.description]
                    return [dict(zip(names, row)) for row in cursor.fetchall()]
                return []
            finally:
                cursor.close()

    def event(self, message, level="info"):
        self.query("INSERT INTO events VALUES (?, ?, ?, ?)", (uuid.uuid4().hex, time.time(), level, message[:600]))
        # Keep a bounded operational log; broadcasts and daily counts are independent.
        self.query("DELETE FROM events WHERE at < ?", (time.time() - 30 * 86400,))
        cutoff = self.query("SELECT at FROM events ORDER BY at DESC LIMIT 1 OFFSET 1999")
        if cutoff:
            self.query("DELETE FROM events WHERE at < ?", (cutoff[0]["at"],))

    def events(self, search=""):
        return self.query("SELECT at, level, message FROM events WHERE message LIKE ? ORDER BY at DESC LIMIT 50",
                          ("%" + search[:120] + "%",))

    def visit(self, kind):
        if kind not in {"visit", "play"}:
            raise ValueError("Unknown usage counter.")
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self.lock:
            if self.engine == "sqlite":
                self.query("INSERT INTO usage VALUES (?, ?, 1) ON CONFLICT(day, kind) DO UPDATE SET count=count+1", (day, kind))
            else:
                self.query("INSERT INTO usage VALUES (?, ?, 1) ON DUPLICATE KEY UPDATE count=count+1", (day, kind))

    def stats(self):
        return {"usage": self.query("SELECT day, kind, count FROM usage ORDER BY day DESC LIMIT 60"),
                "broadcasts": self.query("SELECT * FROM broadcasts ORDER BY started DESC LIMIT 20"),
                "uploads": self.query("SELECT COUNT(*) AS objects, COALESCE(SUM(bytes), 0) AS bytes FROM uploads")[0]}

    def uploaded(self, key, size, target=""):
        with self.lock:
            self.query("DELETE FROM uploads WHERE object_key=? AND target=?", (key, target))
            self.query("INSERT INTO uploads VALUES (?, ?, ?, ?)", (target, key, time.time(), size))

    def has_upload(self, key, target=""):
        return bool(self.query("SELECT object_key FROM uploads WHERE object_key=? AND target=?", (key, target)))

    def recordings(self, search=""):
        term = "%" + search[:120] + "%"
        return self.query("SELECT * FROM recordings WHERE filename LIKE ? OR session LIKE ? OR state LIKE ? "
                          "ORDER BY started DESC, id DESC LIMIT 100", (term, term, term))

    def migrate(self, settings, activate):
        """Copy every table into an empty InnoDB target; preserve a SQLite backup."""
        with self.lock:
            if self.engine != "sqlite":
                raise ValueError("The database is already using MySQL / MariaDB.")
            target = self.mysql(settings)
            try:
                self.schema(target, "mysql")
                with target.cursor() as cursor:
                    for table in SCHEMA:
                        cursor.execute(f"SELECT COUNT(*) FROM {table}")
                        if cursor.fetchone()[0]:
                            raise ValueError("The target database contains relay data; choose an empty database.")
                backup = sqlite3.connect(self.path.with_suffix(".backup.sqlite3"))
                try:
                    self.connection.backup(backup)
                finally:
                    backup.close()
                self.path.with_suffix(".backup.sqlite3").chmod(0o600)
                target.begin()
                with target.cursor() as cursor:
                    for table in SCHEMA:
                        source = self.connection.execute(f"SELECT * FROM {table}")
                        placeholders = ",".join(["%s"] * len(source.description))
                        while rows := source.fetchmany(500):
                            cursor.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
                target.commit()
                # Activate only after every table was committed. SQLite stays usable on failure.
                activate()
            except Exception:
                target.rollback()
                target.close()
                raise
            self.connection.close()
            self.connection, self.engine = target, "mysql"

    def close(self):
        with self.lock:
            self.connection.close()
