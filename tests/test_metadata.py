"""Icecast request encoding, nonblocking title publication, policy and native UI."""

import base64
import copy
import io
import json
import os
import subprocess
import threading
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import urlsplit, parse_qs

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ubuncast.config import DEFAULTS, Config, validate
from ubuncast.media.metadata import IcecastMetadata, MetadataError, NoRedirect, selected_title, send_title
from ubuncast.media.pad_timing import clean_tag, probe_pad_media
from ubuncast.media.starter_sounds import pad_media_path
from ubuncast.config import source_defaults
from ubuncast.media.output import build_output_command
from tests import test_desktop as desktop_tests, test_media as media_tests, test_sample_pad as pad_tests

if media_tests.QT_AVAILABLE:
    from ubuncast.qt import QtCore, QtWidgets as W
    from ubuncast.ui.window import Window


def config():
    value = copy.deepcopy(DEFAULTS)
    value["metadata"].update(enabled=True, manual_title="Artist - First song")
    for key, host in (("icecast", "first.invalid"), ("icecast_2", "second.invalid")):
        value[key].update(host=host, password="private-password", username="source", mount="/live.mp3")
    return value


def source(identifier="bed", kind="sample_pad", muted=False, radio=True, media_audio=True):
    return {"id": identifier, "name": identifier, "kind": kind, "muted": muted,
            "settings": {"radio": radio, "media_audio": media_audio,
                         "pads": {"1": {"path": "/private/music.wav", "label": identifier}}}}


def playing(started=1, title="Bed", **values):
    return {"number": 1, "state": "playing", "has_audio": True, "started": started,
            "touched": started, "title": title, "artist": "Artist", **values}


class MetadataRequestTests(unittest.TestCase):
    def test_unicode_title_mount_and_credentials_are_encoded_without_credentials_in_url(self):
        values = config()["icecast"]
        values.update(tls=True, mount="/Ty's show & live.aac", codec="aac", password="sëcret: &+")
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b"<iceresponse><message>Metadata update successful</message><return>1</return></iceresponse>"
        opener = Mock()
        opener.open.return_value = response
        title = "Bj\u00f6rk & Guest - + #1 / \u65e5\u672c"
        with patch("ubuncast.media.metadata.build_opener", return_value=opener) as build:
            send_title(values, title)
        request = opener.open.call_args.args[0]
        parsed = urlsplit(request.full_url)
        self.assertEqual((parsed.scheme, parsed.hostname, parsed.path), ("https", "first.invalid", "/admin/metadata"))
        self.assertEqual(parse_qs(parsed.query), {"mount": [values["mount"]], "mode": ["updinfo"], "charset": ["UTF-8"], "song": [title]})
        self.assertNotIn(values["password"], request.full_url)
        self.assertEqual(request.get_header("Authorization"), "Basic " + base64.b64encode(("source:" + values["password"]).encode()).decode())
        self.assertEqual(opener.open.call_args.kwargs["timeout"], 3)
        self.assertTrue(any(isinstance(item, NoRedirect) for item in build.call_args.args))
        response.read.assert_called_once_with(32769)

    def test_http_and_xml_errors_are_reported_and_opus_does_not_send(self):
        values = config()["icecast"]
        for status in (401, 403, 404, 500):
            with self.subTest(status=status), patch("ubuncast.media.metadata.build_opener") as build:
                build.return_value.open.side_effect = HTTPError("http://private.invalid", status, "failed", {}, io.BytesIO())
                with self.assertRaises(MetadataError):
                    send_title(values, "Title")
        for body in (b"<iceresponse><return>0</return><message>denied</message></iceresponse>", b"<html>Not a confirmation</html>",
                     b"not XML", b"x" * 32769, b'<!DOCTYPE x [<!ENTITY a "secret">]><x><return>1</return></x>'):
            response = Mock()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            response.read.return_value = body
            with self.subTest(body=body[:40]), patch("ubuncast.media.metadata.build_opener") as build:
                build.return_value.open.return_value = response
                with self.assertRaises(MetadataError):
                    send_title(values, "Title")
        values["codec"] = "opus"
        with patch("ubuncast.media.metadata.build_opener") as build, self.assertRaisesRegex(MetadataError, "MP3 or AAC"):
            send_title(values, "Title")
        build.assert_not_called()
        with self.assertRaises(MetadataError):
            NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://other.invalid/")


class MetadataPolicyTests(unittest.TestCase):
    @unittest.skipUnless(media_tests.FFMPEG_AVAILABLE, "FFprobe required")
    def test_bundled_sound_artist_and_title_are_read_from_real_media_tags(self):
        info = probe_pad_media(pad_media_path("builtin:neon-boot.flac"), DEFAULTS)
        self.assertEqual(info["title"], "Neon Boot")
        self.assertEqual(info["artist"], "Tyeme Clifford")
        self.assertTrue(info["has_audio"])

    def test_auto_uses_tags_then_labels_and_eligible_foreground_then_background_and_idle(self):
        settings = copy.deepcopy(DEFAULTS["metadata"])
        settings.update(mode="pads", idle_title="Live with Ty")
        sources = [source(), source("foreground", "video_pad"), source("muted", muted=True), source("offradio", radio=False), source("silent", "video_pad", media_audio=False)]
        pads = {"bed": [playing(1)], "foreground": [playing(2, "Foreground")], "muted": [playing(10, "Muted")],
                "offradio": [playing(11)], "silent": [playing(12)]}
        self.assertEqual(selected_title(settings, sources, pads)[0], "Artist - Foreground")
        pads["bed"][0]["touched"] = 30  # Seeking or repeating a bed does not steal song focus.
        self.assertEqual(selected_title(settings, sources, pads)[0], "Artist - Foreground")
        pads["foreground"][0]["state"] = "paused"
        self.assertEqual(selected_title(settings, sources, pads)[0], "Artist - Bed")
        pads["bed"][0].update(title="", artist="")
        self.assertEqual(selected_title(settings, sources, pads)[0], "bed")
        sources[0]["settings"]["pads"]["1"]["label"] = ""
        self.assertEqual(selected_title(settings, sources, pads)[0], "music")
        settings["mode"] = "video_pad"
        self.assertEqual(selected_title(settings, sources, pads)[0], "Live with Ty")
        settings.update(mode="manual", manual_title="Manual show")
        self.assertEqual(selected_title(settings, sources, pads), ("Manual show", "Manual title"))
        self.assertEqual(clean_tag("Title\nwith\x00controls\tand spacing"), "Title with controls and spacing")

    def test_legacy_default_is_disabled_and_saved_values_validate(self):
        self.assertFalse(validate({})["metadata"]["enabled"])
        for values in ({"mode": "bad"}, {"enabled": 1}, {"manual_title": "line\nbreak"}, {"idle_title": "x" * 513},
                       {"destinations": {"icecast": "yes"}}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                validate({"metadata": values})


class MetadataPublisherTests(unittest.TestCase):
    def setUp(self):
        self.publisher = IcecastMetadata()
        self.config = config()
        self.outputs = {"icecast": {"state": "active", "session": 1}, "icecast_2": {"state": "active", "session": 2}}

    def tearDown(self):
        self.publisher.close()

    def update(self, now):
        with patch("ubuncast.media.metadata.time.monotonic", return_value=now):
            return self.publisher.reconcile(self.config, [], {}, self.outputs)

    def finish(self):
        for target in self.publisher.targets.values():
            if target["future"] is not None:
                try:
                    target["future"].result(timeout=2)
                except MetadataError:
                    pass

    def test_both_servers_publish_once_resend_on_reconnect_and_keep_status_private(self):
        with patch("ubuncast.media.metadata.send_title") as send:
            self.update(10)
            self.finish()
            state = self.update(11)
            self.assertEqual(send.call_count, 2)
            self.assertTrue(all(destination["state"] == "updated" for destination in state["destinations"]))
            self.update(50)
            self.assertEqual(send.call_count, 2)
            self.outputs["icecast"]["session"] = 3
            self.update(51)
            self.finish()
            self.update(52)
            self.assertEqual(send.call_count, 3)
            text = json.dumps(state)
            for private in ("private-password", "first.invalid", "second.invalid", "username", "mount"):
                self.assertNotIn(private, text)

    def test_failure_retries_independently_and_new_titles_replace_retry_and_inflight_work(self):
        def send(profile, title):
            if profile["host"] == "first.invalid":
                raise MetadataError("private-password failed at http://private.invalid")
        with patch("ubuncast.media.metadata.send_title", side_effect=send) as sender:
            self.update(10)
            self.finish()
            state = self.update(10.2)
            first, second = state["destinations"]
            self.assertEqual((first["state"], second["state"]), ("retrying", "updated"))
            self.assertNotIn("private-password", first["error"])
            self.assertNotIn("private.invalid", first["error"])
            self.update(10.5)
            self.assertEqual(sender.call_count, 2)
            self.update(11.3)
            self.finish()
            self.update(11.4)
            self.assertEqual(sender.call_count, 3)
            self.config["metadata"]["manual_title"] = "Latest"
            self.update(12.5)
            self.finish()
            self.update(12.6)
            self.assertEqual(sender.call_count, 5)

    def test_coalescing_restores_latest_title_even_when_it_matches_an_earlier_accepted_title(self):
        self.config["metadata"]["destinations"]["icecast_2"] = False
        entered, release = threading.Event(), threading.Event()
        sent = []
        def send(profile, title):
            sent.append(title)
            if title == "Intermediate":
                entered.set()
                release.wait(2)
        try:
            with patch("ubuncast.media.metadata.send_title", side_effect=send):
                self.update(10); self.finish(); self.update(11)
                self.config["metadata"]["manual_title"] = "Intermediate"
                self.update(12)
                self.assertTrue(entered.wait(1))
                self.config["metadata"]["manual_title"] = "Skipped draft"
                self.update(13)
                self.config["metadata"]["manual_title"] = "Artist - First song"
                state = self.update(14)
                self.assertNotEqual(state["destinations"][0]["state"], "updated")
                release.set()
                self.finish()
                self.update(15); self.finish(); state = self.update(16)
                self.assertEqual(sent, ["Artist - First song", "Intermediate", "Artist - First song"])
                self.assertEqual(state["destinations"][0]["last_title"], "Artist - First song")
        finally:
            release.set()

    def test_disabled_offline_and_unsupported_destinations_never_make_requests(self):
        with patch("ubuncast.media.metadata.send_title") as send:
            self.config["metadata"]["enabled"] = False
            self.update(10)
            self.config["metadata"]["enabled"] = True
            self.outputs["icecast"]["state"] = "starting"
            self.config["icecast_2"]["codec"] = "opus"
            state = self.update(11)
            self.assertEqual([d["state"] for d in state["destinations"]], ["waiting", "unsupported"])
            send.assert_not_called()


@unittest.skipUnless(media_tests.QT_AVAILABLE, "Qt required")
class MetadataDesktopTests(unittest.TestCase):
    setUpClass = classmethod(desktop_tests.DesktopTests.setUpClass.__func__)
    setUp = desktop_tests.DesktopTests.setUp
    tearDown = desktop_tests.DesktopTests.tearDown

    def test_tab_location_manual_publish_auto_settings_and_drafts_preserve_focus(self):
        window = Window(self.controller)
        try:
            names = [window.tabs.tabText(index) for index in range(window.tabs.count())]
            self.assertEqual(names[:3], ["Audio mixer", "Recordings", "Metadata"])
            page = window.metadata_page
            for widget, _ in page.form.fields.values():
                self.assertTrue(widget.accessibleName())
                self.assertTrue(widget.accessibleDescription())
            page.manual.setText("Ty's show - Live & local")
            window.tick()
            self.assertEqual(page.manual.text(), "Ty's show - Live & local")
            with patch.object(self.engine, "is_busy", return_value=True):
                page.publish.click()
                window.tick()
                values = Config(self.directory).values["metadata"]
                self.assertTrue(values["enabled"])
                self.assertEqual((values["mode"], values["manual_title"]), ("manual", "Ty's show - Live & local"))
                page.mode.setCurrentIndex(page.mode.findData("pads"))
                page.idle.setText("Live with Ty")
                page.targets["icecast_2"].setChecked(False)
                page.apply.click()
                window.tick()
                saved = Config(self.directory).values["metadata"]
                self.assertEqual(saved["mode"], "pads")
                self.assertEqual(saved["idle_title"], "Live with Ty")
                self.assertFalse(saved["destinations"]["icecast_2"])
            page.manual.setText("Unsaved draft")
            for _ in range(3):
                window.tick()
            self.assertEqual(page.manual.text(), "Unsaved draft")
            self.assertEqual(page.preview.text(), "Live with Ty")
            self.assertIn("Waiting for stream", page.server_status["icecast"].text())
            window.resize(900, 600)
            window.show()
            window.tabs.setCurrentWidget(page)
            values = self.config.snapshot()
            values["appearance"].update(mode="light", font_size=13.5)
            self.controller.apply_settings(values)
            window.apply_appearance()
            for _ in range(6):
                self.app.processEvents()
            scroll = page.findChild(W.QScrollArea)
            self.assertLessEqual(scroll.widget().width(), scroll.viewport().width())
            for widget in (page.manual, page.idle, page.mode, page.publish):
                scroll.ensureWidgetVisible(widget)
                self.app.processEvents()
                point = widget.mapTo(scroll.viewport(), QtCore.QPoint(0, 0))
                self.assertGreaterEqual(point.x(), 0)
                self.assertLessEqual(point.x() + widget.width(), scroll.viewport().width())
            for args in ({"title": True}, {"title": "line\nbreak"}, {"title": "x" * 513}):
                with self.assertRaises(ValueError):
                    self.controller.perform("metadata.publish", args)
        finally:
            window.close()


@unittest.skipUnless(media_tests.QT_AVAILABLE and media_tests.FFMPEG_AVAILABLE, "Qt and FFmpeg required")
class LiveMetadataTests(unittest.TestCase):
    setUpClass = classmethod(media_tests.StudioIntegrationTests.setUpClass.__func__)
    setUp = media_tests.StudioIntegrationTests.setUp
    tearDown = media_tests.StudioIntegrationTests.tearDown
    add_source = media_tests.StudioIntegrationTests.add_source
    wait_for = media_tests.StudioIntegrationTests.wait_for
    run_for = media_tests.StudioIntegrationTests.run_for

    def test_real_radio_outputs_follow_foreground_over_looping_bed_and_allow_live_manual_override(self):
        for item in self.store.sources(self.scene_id):
            self.store.delete_source(item["id"])
        settings = source_defaults("sample_pad")
        for number, title, seconds in ((1, "Background", .63), (2, "Foreground", 2)):
            raw = self.directory / f"{number}.wav"
            path = self.directory / f"{number}.flac"
            pad_tests.write_wav(raw, seconds=seconds)
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw), "-metadata", "artist=Performer", "-metadata", "title=" + title, str(path)],
                           capture_output=True, check=True, timeout=10)
            settings["pads"][str(number)].update(path=str(path), loop=number == 1)
        identifier = self.store.save_source({"scene_id": self.scene_id, "kind": "sample_pad", "name": "Show beds", "settings": settings})
        values = self.config.snapshot()
        for key, name in (("icecast", "First"), ("icecast_2", "Second")):
            values[key].update(host="radio.invalid", password="private-test-password", label=name, selected=True)
        values["metadata"].update(enabled=True, mode="pads", idle_title="Live with Ty")
        self.controller.apply_settings(values)
        self.engine.set_sources(self.store.sources(self.scene_id)).result(timeout=5)
        def local_output(*args, **kwargs):
            command = build_output_command(*args, **kwargs)
            if args[0] == "icecast":
                command[-1] = str(self.directory / (args[1]["icecast"]["label"] + ".mp3"))
            return command
        def accepted(title):
            state = self.controller.status()["metadata"]
            return state["title"] == title and all(item["state"] == "updated" and item["last_title"] == title for item in state["destinations"])
        with patch("ubuncast.media.metadata.send_title") as sender, patch("ubuncast.media.output.build_output_command", side_effect=local_output):
            self.controller.perform("icecast.start")
            self.wait_for(lambda: all(item.state == "active" for item in self.engine.outputs.values()))
            self.controller.perform("sample.trigger", {"id": identifier, "number": 1})
            self.wait_for(lambda: accepted("Performer - Background"))
            self.controller.perform("sample.trigger", {"id": identifier, "number": 2})
            self.wait_for(lambda: accepted("Performer - Foreground"))
            bank = self.engine.decoders[identifier]
            background = bank.voices[1][1]
            self.wait_for(lambda: bank.voices[1][1] is not background)
            self.assertEqual(self.controller.status()["metadata"]["title"], "Performer - Foreground")
            self.controller.perform("sample.stop", {"id": identifier, "number": 2})
            self.wait_for(lambda: accepted("Performer - Background"))
            self.controller.perform("metadata.publish", {"title": "Ty is talking"})
            self.wait_for(lambda: accepted("Ty is talking"))
            self.run_for(.7)
            self.assertEqual(self.controller.status()["metadata"]["title"], "Ty is talking")
            self.assertTrue(all(output.state == "active" for output in self.engine.outputs.values()))
            self.assertEqual({call.args[0]["label"] for call in sender.call_args_list}, {"First", "Second"})
            self.controller.perform("icecast.stop")
            self.wait_for(lambda: not self.engine.finalizing)


if __name__ == "__main__":
    unittest.main()
