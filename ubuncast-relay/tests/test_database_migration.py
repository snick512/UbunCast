import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from relay.config import DEFAULTS
from relay.store import SCHEMA, Store


class Cursor:
    def __init__(self, connection):
        self.cursor = connection.cursor()

    def execute(self, sql, params=()):
        return self.cursor.execute(sql.replace(" ENGINE=InnoDB", "").replace("%s", "?"), params)

    def executemany(self, sql, rows):
        return self.cursor.executemany(sql.replace("%s", "?"), rows)

    def __getattr__(self, key):
        return getattr(self.cursor, key)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.cursor.close()


class TransactionalTarget:
    """Exercise migration transactions without requiring a MySQL service."""
    def __init__(self, path):
        self.connection = sqlite3.connect(path, isolation_level=None)

    def cursor(self):
        return Cursor(self.connection)

    def begin(self):
        self.connection.execute("BEGIN")

    def __getattr__(self, key):
        return getattr(self.connection, key)


class MigrationTests(unittest.TestCase):
    def test_every_table_migrates_and_original_backup_remains(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory, DEFAULTS["database"])
            target = TransactionalTarget(directory + "/mysql-test.sqlite3")
            try:
                store.event("Receiver ready")
                store.visit("visit")
                store.uploaded("live/example", 100, "destination")
                store.query("INSERT INTO broadcasts VALUES (?, ?, NULL, ?)", ("b" * 32, 1, 3))
                store.query("INSERT INTO recordings VALUES (?, ?, 'show.mp4', 1, 2, 'ready', 'source', 100, 1, '')",
                            ("c" * 32, "b" * 32))
                before = {table: store.query(f"SELECT * FROM {table}") for table in SCHEMA}
                activated = []
                with patch.object(Store, "mysql", return_value=target):
                    store.migrate(DEFAULTS["database"], lambda: activated.append(True))
                self.assertEqual(activated, [True])
                self.assertEqual(store.engine, "mysql")
                for table in SCHEMA:
                    self.assertEqual(store.query(f"SELECT * FROM {table}"), before[table])
                self.assertTrue(store.path.with_suffix(".backup.sqlite3").exists())
            finally:
                store.close()

    def test_nonempty_target_never_overwrites_source_or_target(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory, DEFAULTS["database"])
            target = TransactionalTarget(directory + "/mysql-test.sqlite3")
            Store.schema(target, "mysql")
            target.connection.execute("INSERT INTO usage VALUES ('2026-12-05', 'visit', 42)")
            try:
                store.event("Original event")
                with patch.object(Store, "mysql", return_value=target), self.assertRaisesRegex(ValueError, "contains relay data"):
                    store.migrate(DEFAULTS["database"], lambda: self.fail("Must not activate"))
                self.assertEqual(store.engine, "sqlite")
                self.assertEqual(store.events()[0]["message"], "Original event")
                with sqlite3.connect(directory + "/mysql-test.sqlite3") as connection:
                    self.assertEqual(connection.execute("SELECT count FROM usage").fetchone()[0], 42)
            finally:
                store.close()
