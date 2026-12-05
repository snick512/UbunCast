import copy
import json
import os
from pathlib import Path
import tempfile
import unittest

from ubuncast.config import Config, DEFAULTS, source_defaults, validate, validate_source
from ubuncast.storage import Store
from ubuncast.security import hash_password


class ConfigTests(unittest.TestCase):
    def test_private_atomic_json_and_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            values = config.snapshot()
            values["appearance"].update(font_family="DejaVu Sans", font_size=13.5, accent="Green")
            config.save(values)
            self.assertEqual(Config(directory).values, values)
            self.assertEqual(os.stat(config.path).st_mode & 0o777, 0o600)
            self.assertEqual(list(Path(directory).glob("config-*.json")), [])

    def test_invalid_config_never_replaces_working_file(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            original = config.path.read_bytes()
            for path, value in (("video.width", 641), ("video.fps", 0), ("audio.master_gain_db", float("nan")),
                                ("appearance.font_size", "large"), ("replay.seconds", True), ("modules", [])):
                candidate = config.snapshot()
                parts = path.split(".")
                target = candidate
                for part in parts[:-1]:
                    target = target[part]
                target[parts[-1]] = value
                with self.subTest(path=path), self.assertRaises(ValueError):
                    config.save(candidate)
                self.assertEqual(config.path.read_bytes(), original)

    def test_lan_requires_password_and_port_is_validated(self):
        values = copy.deepcopy(DEFAULTS)
        values["console"].update(enabled=True, host="0.0.0.0")
        with self.assertRaisesRegex(ValueError, "password"):
            validate(values)
        values["console"]["password_hash"] = hash_password("studio-password")
        self.assertEqual(validate(values)["console"]["port"], 8787)
        values["console"]["port"] = 80
        with self.assertRaises(ValueError):
            validate(values)

    def test_radio_default_and_source_bounds(self):
        settings = source_defaults("microphone")
        self.assertTrue(validate_source("microphone", settings)["processing"]["enabled"])
        settings["processing"]["ratio"] = -3
        with self.assertRaises(ValueError):
            validate_source("microphone", settings)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        self.store = Store(Path(self.temporary.name), self.config.values["database"])

    def tearDown(self):
        self.store.close()
        self.temporary.cleanup()

    def test_scene_source_routes_and_names_persist(self):
        scene = self.store.add_scene("Live studio")
        settings = source_defaults("microphone")
        settings["radio"] = False
        source_id = self.store.save_source({"scene_id": scene, "kind": "microphone", "name": "USB mic", "settings": settings})
        source = self.store.source(source_id)
        source["muted"], source["gain_db"] = True, -6.5
        self.store.save_source(source)
        self.assertTrue(self.store.source(source_id)["muted"])
        self.assertFalse(self.store.source(source_id)["settings"]["radio"])
        self.assertEqual(self.store.source(source_id)["gain_db"], -6.5)
        second = self.store.add_scene("Intermission")
        self.store.delete_scene(scene)
        self.assertEqual(self.store.sources(scene), [])
        with self.assertRaises(ValueError):
            self.store.delete_scene(second)

    def test_usage_is_separate_and_recordings_are_searchable(self):
        self.store.count("console_login")
        self.store.count("console_login")
        self.assertEqual(self.store.stats(), [{"metric": "console_login", "total": 2}])
        self.assertTrue((Path(self.temporary.name) / "usage.sqlite3").exists())
        path = Path(self.temporary.name) / "Friday-radio.flac"
        path.write_bytes(b"test recording")
        self.store.add_recording(path, "record", "2026-12-04T00:00:00+00:00")
        self.assertEqual(len(self.store.recordings("Friday")), 1)
        self.assertEqual(self.store.recordings("Saturday"), [])
        self.assertEqual(self.store.query("studio", "SELECT name FROM sqlite_master WHERE type='table' AND name='counters'", fetch=True), [])

    def test_sql_values_do_not_change_schema(self):
        scene = self.store.add_scene("'); DROP TABLE scenes; --")
        self.assertEqual(len(self.store.scenes()), 1)
        self.assertEqual(self.store.scenes()[0]["id"], scene)


if __name__ == "__main__":
    unittest.main()
