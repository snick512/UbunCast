"""Playlist scheduling, real PCM playout, persistence and workspace integration."""

import copy
import json
import os
from pathlib import Path
import random
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from ubuncast.config import Config, DEFAULTS, PLAYLIST_SOURCE_ID, validate, source_defaults
from ubuncast.storage import Store
from ubuncast.playlists import PlaylistLibrary, TrackOrder, Rotation
from ubuncast.media.playlist import PlaylistPlayer, PlaylistImporter, playlist_source
from ubuncast.media.metadata import selected_title


class OrderingTests(unittest.TestCase):
    def test_shuffle_excludes_full_cycle_even_with_short_memory_and_new_cycle_avoids_last(self):
        order, ids = TrackOrder(rng=random.Random(33)), list("abcdefghijklm")
        cycles = []
        for _ in range(3):
            cycle = []
            for _ in ids:
                pick = order.peek(ids, "shuffle", 2)
                self.assertEqual(pick, order.peek(ids, "shuffle", 2))
                order.commit(pick, ids, "shuffle", 2)
                cycle.append(pick)
            self.assertEqual(set(cycle), set(ids))
            self.assertEqual(len(set(cycle)), len(ids))
            cycles.append(cycle)
        self.assertNotEqual(cycles[0][-1], cycles[1][0])
        self.assertNotEqual(cycles[1][-1], cycles[2][0])

    def test_saved_shuffle_history_survives_restart_and_edits(self):
        order, ids = TrackOrder(rng=random.Random(1)), list("abcde")
        picks = []
        for _ in range(3):
            pick = order.peek(ids, "shuffle", 3)
            order.commit(pick, ids, "shuffle", 3)
            picks.append(pick)
        restored = TrackOrder(json.loads(json.dumps(order.snapshot())), rng=random.Random(2))
        edited = ids + ["f"]
        unplayed = []
        for _ in range(3):
            pick = restored.peek(edited, "shuffle", 3)
            restored.commit(pick, edited, "shuffle", 3)
            unplayed.append(pick)
        self.assertEqual(set(unplayed), set(edited) - set(picks))
        restored.clear(unplayed[-1])
        self.assertNotEqual(restored.peek(edited, "shuffle", 3), unplayed[-1])

    def test_ordered_cursor_repeat_and_secondary_exclusions(self):
        order, ids = TrackOrder(), list("abcd")
        for identifier in ids:
            self.assertEqual(order.peek(ids, repeat=False), identifier)
            order.commit(identifier, ids, "ordered", 100)
        self.assertIsNone(order.peek(ids, repeat=False))
        self.assertEqual(order.peek(ids), "a")
        self.assertEqual(order.peek(ids, exclude={"a", "b"}), "c")
        self.assertIsNone(order.peek(ids, exclude=set(ids)))

    def test_music_clock_counts_consumed_primary_audio_only(self):
        settings = {**DEFAULTS["playlists"], "rotation": True, "interval_min": .1, "interval_max": .1,
                    "break_min": 1, "break_max": 3}
        rotation = Rotation(settings, random.Random(5))
        rotation.consume(48000 * 5, "primary")
        rotation.consume(48000 * 100, "secondary")
        self.assertEqual(rotation.elapsed, 5)
        self.assertFalse(rotation.due())
        self.assertTrue(rotation.due(extra=1))
        self.assertTrue(all(1 <= rotation.count(2) <= 2 for _ in range(100)))
        rotation.reset()
        self.assertEqual(rotation.elapsed, 0)
        self.assertEqual(rotation.target, 6)

    def test_rotation_validation_and_legacy_config(self):
        legacy = validate({})
        self.assertFalse(legacy["playlists"]["rotation"])
        self.assertEqual(legacy["studio"]["workspace"], "studio")
        for changes in ({"interval_min": 50}, {"break_min": 4}, {"rotation": True}, {"interval_max": float("nan")}, {"gain_db": 90}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate({"playlists": changes})


class LibraryFixture:
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        self.store = Store(self.config.directory, self.config.values["database"])
        self.library = PlaylistLibrary(self.store)

    def tearDown(self):
        self.store.close()
        self.temporary.cleanup()


class LibraryTests(LibraryFixture, unittest.TestCase):
    def test_crud_search_order_duplicate_paths_and_private_database(self):
        identifier = self.library.save("Music", mode="shuffle", memory=4)
        file = self.config.directory / "Example.wav"
        file.touch()
        self.assertTrue(self.library.add(identifier, file, {"artist": "Fixture Artist", "title": "Song", "duration": 20}))
        self.assertFalse(self.library.add(identifier, file, {}))
        other = self.library.save("Commercials")
        self.assertTrue(self.library.add(other, file, {}))
        self.library.add(identifier, self.config.directory / "Second.wav", {})
        rows = self.library.entries(identifier)
        # Searches also match paths; a short token can occur in the random
        # temporary directory and match both tracks accidentally.
        self.assertEqual(len(self.library.entries(identifier, "Fixture Artist")), 1)
        self.assertEqual(self.library.entries(identifier, "Song")[0]["title"], "Song")
        self.library.move(identifier, rows[1]["id"], -1)
        self.assertEqual(self.library.entries(identifier)[0]["id"], rows[1]["id"])
        self.library.save("Renamed", identifier, "ordered", 9)
        self.assertEqual(self.library.get(identifier)["name"], "Renamed")
        self.library.save_state(identifier, {"played": [rows[0]["id"]]})
        self.assertEqual(self.library.state(identifier)["played"], [rows[0]["id"]])
        self.library.remove(identifier, [rows[0]["id"]])
        self.assertEqual(len(self.library.entries(identifier)), 1)
        self.library.delete(identifier)
        self.assertEqual(self.library.state(identifier), {})
        self.assertTrue(file.exists())
        self.assertEqual(len(self.library.lists()), 1)
        self.assertEqual((self.config.directory / "studio.sqlite3").stat().st_mode & 0o777, 0o600)

    def test_long_shuffle_state_round_trip(self):
        identifier = self.library.save("Large library")
        state = {"played": [str(i).zfill(32) for i in range(10000)]}
        self.library.save_state(identifier, state)
        self.assertGreater(len(json.dumps(state)), 65535)
        self.assertEqual(self.library.state(identifier), state)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class PlayoutTests(LibraryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.player = self.importer = None
        self.music = self.library.save("Music")
        self.ads = self.library.save("Ads")

    def tearDown(self):
        if self.player:
            self.player.close()
        if self.importer:
            self.importer.close()
        super().tearDown()

    def add_tone(self, playlist, title, seconds=.7, frequency=440):
        path = self.config.directory / (title + ".wav")
        samples = (np.sin(np.arange(round(seconds * 48000)) * (2 * np.pi * frequency / 48000)) * 10000).astype("<i2")
        with wave.open(str(path), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(48000)
            stream.writeframes(samples.tobytes())
        self.library.add(playlist, path, {"title": title, "artist": "Test", "duration": seconds})
        return self.library.entries(playlist)[-1]

    def start(self, **changes):
        values = self.config.snapshot()
        values["playlists"].update(primary=self.music, secondary=self.ads, local_output=False, **changes)
        self.player = PlaylistPlayer(self.library, values)
        self.wait(lambda: bool(self.player.catalog))
        self.player.command("play")
        self.wait(lambda: self.player.status()["state"] == "playing")

    def wait(self, predicate, timeout=6, pump=False):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            if pump:
                self.player.pull()
            time.sleep(.005)
        self.fail("Timed out: " + repr(self.player.status() if self.player else "import"))

    def test_ordered_audio_pause_seek_previous_and_persistence(self):
        first = self.add_tone(self.music, "First", seconds=1)
        second = self.add_tone(self.music, "Second", seconds=1, frequency=880)
        self.start(repeat=False)
        self.wait(lambda: self.player.status()["position"] >= .2, pump=True)
        self.player.command("pause")
        position = self.player.status()["position"]
        for _ in range(10):
            self.assertIsNone(self.player.pull())
        self.assertEqual(self.player.status()["position"], position)
        self.player.command("seek", seconds=.65)
        self.wait(lambda: not self.player.status()["loading"])
        self.assertFalse(self.player.status()["playing"])
        self.assertAlmostEqual(self.player.status()["position"], .65)
        self.assertLess(self.player.status()["music_seconds"], .3)
        self.player.command("play")
        self.wait(lambda: (self.player.status()["current"] or {}).get("id") == second["id"], pump=True)
        self.player.command("previous")
        self.wait(lambda: (self.player.status()["current"] or {}).get("id") == first["id"])
        self.player.command("next")
        self.wait(lambda: (self.player.status()["current"] or {}).get("id") == second["id"])
        self.wait(lambda: self.player.status()["state"] == "finished", pump=True)
        self.player.close()
        self.player = None
        self.assertEqual(self.library.state(self.music)["last"], second["id"])

    def test_rotation_at_track_boundary_pause_excluded_unique_ads_and_return_to_music(self):
        for i in range(5):
            self.add_tone(self.music, f"Music {i}", seconds=2)
        for i in range(2):
            self.add_tone(self.ads, f"Ad {i}", seconds=.35, frequency=1000 + i * 200)
        self.start(rotation=True, interval_min=.1, interval_max=.1, break_min=3, break_max=3)
        self.player.command("pause")
        time.sleep(.12)
        self.assertEqual(self.player.status()["music_seconds"], 0)
        self.player.command("play")
        starts, last = [], None
        music_before_break = None
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status = self.player.status()
            current = status["current"]
            if current and current["id"] != last:
                starts.append((current["title"], current["role"], status["music_seconds"]))
                last = current["id"]
                if current["role"] == "secondary" and music_before_break is None:
                    music_before_break = status["music_seconds"]
                if len(starts) >= 6:
                    break
            self.player.pull()
            time.sleep(.005)
        self.assertEqual([row[0] for row in starts[:6]], ["Music 0", "Music 1", "Music 2", "Ad 0", "Ad 1", "Music 3"])
        self.assertAlmostEqual(music_before_break, 6, places=2)
        self.assertAlmostEqual(starts[4][2], music_before_break, places=2)
        self.assertLess(starts[5][2], .05)

    def test_secondary_order_continues_across_breaks_and_skip_does_not_restart_break(self):
        for i in range(2):
            self.add_tone(self.music, f"Music {i}", seconds=6)
        for i in range(3):
            self.add_tone(self.ads, f"Ad {i}", seconds=1)
        self.start(rotation=True, interval_min=.1, interval_max=.1, break_min=2, break_max=2)
        self.wait(lambda: self.player.status()["current"]["role"] == "secondary", pump=True)
        self.assertEqual(self.player.status()["current"]["title"], "Ad 0")
        self.player.command("next")
        self.wait(lambda: self.player.status()["state"] == "playing")
        self.assertEqual(self.player.status()["current"]["title"], "Ad 1")
        self.player.command("next")
        self.wait(lambda: self.player.status()["state"] == "playing")
        self.assertEqual(self.player.status()["current"]["title"], "Music 1")
        self.wait(lambda: self.player.status()["current"]["role"] == "secondary", pump=True)
        self.assertEqual(self.player.status()["current"]["title"], "Ad 2")

    def test_shuffle_restart_and_clearing_history_do_not_autoplay(self):
        for i in range(4):
            self.add_tone(self.music, f"Music {i}")
        self.library.save("Music", self.music, "shuffle", 2)
        self.start()
        first = self.player.status()["current"]["id"]
        self.player.command("next")
        self.wait(lambda: (self.player.status()["current"] or {}).get("id") not in {None, first})
        second = self.player.status()["current"]["id"]
        self.player.close()
        values = self.config.snapshot()
        values["playlists"]["primary"] = self.music
        self.player = PlaylistPlayer(self.library, values)
        self.wait(lambda: bool(self.player.catalog))
        self.assertEqual(self.player.status()["state"], "stopped")
        self.assertEqual(set(self.player.orders[self.music].snapshot()["played"]), {first, second})
        self.player.command("play")
        self.wait(lambda: self.player.status()["state"] == "playing")
        self.assertNotIn(self.player.status()["current"]["id"], {first, second})

    def test_missing_and_corrupt_files_skip_and_all_failed_stops(self):
        missing = self.add_tone(self.music, "Missing")
        Path(missing["path"]).unlink()
        broken = self.add_tone(self.music, "Broken")
        Path(broken["path"]).write_text("not audio")
        good = self.add_tone(self.music, "Good")
        self.start(repeat=False)
        self.assertEqual(self.player.status()["current"]["id"], good["id"])
        self.player.command("stop")
        Path(good["path"]).unlink()
        self.player.orders[self.music].clear()
        self.player.command("play")
        self.wait(lambda: self.player.status()["state"] == "failed")
        self.assertFalse(self.player.status()["playing"])

    def test_importer_probes_audio_and_skips_duplicates_and_silent_media(self):
        first = self.add_tone(self.music, "One")
        second = self.add_tone(self.music, "Two")
        self.library.remove(self.music, [first["id"], second["id"]])
        (self.config.directory / "Broken.wav").write_text("invalid")
        self.importer = PlaylistImporter(self.library, self.config.values)
        self.importer.submit(self.music, [str(self.config.directory)])
        self.wait(lambda: not self.importer.status()["active"])
        self.assertEqual(self.importer.status()["added"], 2)
        self.assertEqual(self.importer.status()["failed"], 1)
        rows = self.library.entries(self.music)
        self.assertAlmostEqual(rows[0]["duration"], .7)
        self.importer.submit(self.music, [first["path"], second["path"]])
        self.wait(lambda: not self.importer.status()["active"])
        self.assertEqual(self.importer.status()["skipped"], 2)

    def test_eof_during_slow_lookahead_reuses_voice_without_replaying_track(self):
        for i in range(3):
            self.add_tone(self.music, f"Short {i}", seconds=.13)
        original = PlaylistPlayer._decode
        entered, release = threading.Event(), threading.Event()
        decoded = []
        def delayed(player, plan, seconds=0):
            decoded.append(plan["entry"]["title"])
            if len(decoded) == 2:
                entered.set()
                release.wait(3)
            return original(player, plan, seconds)
        try:
            with patch.object(PlaylistPlayer, "_decode", delayed):
                self.start(repeat=False)
                self.assertTrue(entered.wait(2))
                self.wait(lambda: self.player.status()["loading"], pump=True)
                release.set()
                self.wait(lambda: self.player.status()["state"] == "finished", pump=True)
            self.assertEqual(decoded, ["Short 0", "Short 1", "Short 2"])
        finally:
            release.set()

    def test_unreadable_secondary_playlist_does_not_stop_music(self):
        self.add_tone(self.music, "Music A", seconds=6)
        self.add_tone(self.music, "Music B", seconds=1)
        ad = self.add_tone(self.ads, "Missing ad", seconds=.3)
        Path(ad["path"]).unlink()
        self.start(rotation=True, interval_min=.1, interval_max=.1)
        self.wait(lambda: (self.player.status()["current"] or {}).get("title") == "Music B", pump=True)
        self.assertEqual(self.player.status()["state"], "playing")
        self.assertLess(self.player.status()["music_seconds"], .1)

    def test_import_reports_unsupported_files_and_continues_after_unreadable_folder(self):
        good = self.add_tone(self.music, "Good")
        self.library.remove(self.music, [good["id"]])
        root = self.config.directory / "Import"
        (root / "bad").mkdir(parents=True)
        shutil.copy(good["path"], root / "good.wav")
        (root / "notes.txt").write_text("Not media")
        original = Path.iterdir
        def listing(path):
            if path.name == "bad":
                raise PermissionError("Folder is not readable")
            return original(path)
        self.importer = PlaylistImporter(self.library, self.config.values)
        with patch.object(Path, "iterdir", listing):
            self.importer.submit(self.music, [str(root)])
            self.wait(lambda: not self.importer.status()["active"])
        status = self.importer.status()
        self.assertEqual((status["added"], status["failed"], status["unsupported"]), (1, 1, 1))
        self.assertIn("Folder is not readable", status["error"])

    def test_import_publishes_first_track_before_completion_and_cancels(self):
        paths = [self.add_tone(self.music, f"Song {i}")["path"] for i in range(3)]
        self.library.remove(self.music, [entry["id"] for entry in self.library.entries(self.music)])
        self.importer = PlaylistImporter(self.library, self.config.values)
        from ubuncast.media.pad_timing import probe_pad_media
        entered, release = threading.Event(), threading.Event()
        def probe(path, config):
            if path == paths[1]:
                entered.set()
                release.wait(3)
            return probe_pad_media(path, config)
        try:
            with patch("ubuncast.media.playlist.probe_pad_media", probe):
                self.importer.submit(self.music, paths)
                self.assertTrue(entered.wait(2))
                self.assertTrue(self.importer.status()["active"])
                self.assertEqual(len(self.library.entries(self.music)), 1)
                self.assertFalse(self.importer.events.empty())
                self.importer.cancelled.set()
                release.set()
                self.wait(lambda: not self.importer.status()["active"])
            self.assertEqual(self.importer.status()["name"], "Import cancelled")
            self.assertEqual(len(self.library.entries(self.music)), 2)
        finally:
            release.set()

    def test_library_reload_during_play_does_not_finish_using_stale_empty_catalog(self):
        values = self.config.snapshot()
        values["playlists"].update(primary=self.music, local_output=False)
        original = self.library.entries
        entered, release = threading.Event(), threading.Event()
        def entries(identifier, search=""):
            rows = original(identifier, search)
            if identifier == self.music and not entered.is_set():
                entered.set()
                release.wait(3)
            return rows
        try:
            with patch.object(self.library, "entries", entries):
                self.player = PlaylistPlayer(self.library, values)
                self.assertTrue(entered.wait(2))
                self.add_tone(self.music, "Just imported")
                self.player.reload()
                self.player.command("play")
                release.set()
                self.wait(lambda: self.player.status()["state"] == "playing")
            self.assertEqual(self.player.status()["current"]["title"], "Just imported")
        finally:
            release.set()

    def test_track_selection_while_reload_pending_uses_new_entry(self):
        self.add_tone(self.music, "Old")
        self.start()
        original = self.library.entries
        entered, release = threading.Event(), threading.Event()
        def entries(identifier, search=""):
            rows = original(identifier, search)
            if identifier == self.music and not entered.is_set():
                entered.set()
                release.wait(3)
            return rows
        try:
            with patch.object(self.library, "entries", entries):
                self.player.reload()
                self.assertTrue(entered.wait(2))
                new = self.add_tone(self.music, "New")
                self.player.reload()
                self.player.command("track", entry_id=new["id"])
                release.set()
                self.wait(lambda: (self.player.status()["current"] or {}).get("id") == new["id"])
        finally:
            release.set()

    def test_previous_skips_deleted_history_instead_of_going_forward(self):
        tracks = [self.add_tone(self.music, title, seconds=1) for title in ("A", "B", "C")]
        self.start()
        for track in tracks[1:]:
            self.player.command("next")
            self.wait(lambda: (self.player.status()["current"] or {}).get("id") == track["id"])
        self.library.remove(self.music, [tracks[0]["id"]])
        self.player.reload()
        self.wait(lambda: tracks[0]["id"] not in self.player.catalog[self.music]["by_id"])
        self.player.command("previous")
        self.wait(lambda: (self.player.status()["current"] or {}).get("id") == tracks[1]["id"])
        self.player.command("previous")
        self.wait(lambda: not self.player.status()["loading"])
        self.assertEqual(self.player.status()["current"]["id"], tracks[1]["id"])


class PlaylistMetadataTests(unittest.TestCase):
    def test_follow_playlist_titles_respects_radio_mute_pause_and_manual_override(self):
        values = copy.deepcopy(DEFAULTS)
        values["metadata"].update(mode="playlist", idle_title="Our show")
        source = playlist_source(values)
        status = {"state": "playing", "playing": True, "current": {"title": "Orbit", "artist": "Ty"}, "started": 10}
        self.assertEqual(selected_title(values["metadata"], [source], {}, status)[0], "Ty - Orbit")
        for key, value in (("muted", True), ("radio", False)):
            changed = copy.deepcopy(source)
            changed[key] = value if key == "muted" else changed.get(key)
            if key == "radio":
                changed["settings"][key] = value
            self.assertEqual(selected_title(values["metadata"], [changed], {}, status)[0], "Our show")
        status["playing"] = False
        self.assertEqual(selected_title(values["metadata"], [source], {}, status)[0], "Our show")
        values["metadata"].update(mode="manual", manual_title="Live with Ty")
        self.assertEqual(selected_title(values["metadata"], [source], {}, status)[0], "Live with Ty")


if __name__ == "__main__":
    unittest.main()
