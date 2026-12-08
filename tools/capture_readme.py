#!/usr/bin/env python3
"""Capture the real Qt studio with disposable, locally generated demo media.

Run with .venv/bin/python tools/capture_readme.py. No live inputs, speakers,
network destinations, or existing user settings are used. Only screenshots
are retained; media, recording files, databases and preferences are temporary.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ubuncast import __version__
from ubuncast.config import Config, RADIO_READY, source_defaults
from ubuncast.controller import Controller
from ubuncast.media.engine import Engine
from ubuncast.media.starter_sounds import AUDIO_ASSETS, add_starter_sounds
from ubuncast.qt import QtCore, QtGui, QtWidgets as W
from ubuncast.storage import Store
from ubuncast.ui.mixing import MixingDialog
from ubuncast.ui.production import ProductionDialog
from ubuncast.ui.settings import SettingsDialog
from ubuncast.ui.source_dialog import SourceDialog
from ubuncast.ui.window import Window


def ffmpeg(*arguments):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, arguments)],
                   capture_output=True, check=True, timeout=45)


def artwork(path, *, clip=False):
    """Make an original graphic to display *inside* the demo scene/video."""
    canvas = QtGui.QImage(1280, 720, QtGui.QImage.Format.Format_RGB32)
    painter = QtGui.QPainter(canvas)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    gradient = QtGui.QLinearGradient(0, 0, 1280, 720)
    gradient.setColorAt(0, QtGui.QColor("#131025"))
    gradient.setColorAt(1, QtGui.QColor("#080e1c"))
    painter.fillRect(canvas.rect(), gradient)
    painter.setPen(QtGui.QPen(QtGui.QColor("#25233c"), 1))
    for x in range(0, 1281, 64):
        painter.drawLine(x, 0, x, 720)
    for y in range(0, 721, 60):
        painter.drawLine(0, y, 1280, y)
    painter.setPen(QtGui.QPen(QtGui.QColor("#ae83ff"), 2))
    painter.drawEllipse(QtCore.QPointF(1090, 210), 170, 170)
    painter.setPen(QtGui.QPen(QtGui.QColor("#51b8ff"), 2))
    painter.drawEllipse(QtCore.QPointF(1090, 210), 128, 128)
    painter.setPen(QtGui.QPen(QtGui.QColor("#ff4da6"), 2))
    painter.drawEllipse(QtCore.QPointF(1090, 210), 86, 86)
    for i in range(75):
        height = 10 + 90 * abs(math.sin(i * .28)) * (.35 + .65 * abs(math.cos(i * .12)))
        painter.setPen(QtGui.QPen(QtGui.QColor("#ff4da6" if i < 36 else "#ae83ff" if i < 55 else "#51b8ff"), 7))
        painter.drawLine(QtCore.QPointF(80 + i * 15, 544 - height), QtCore.QPointF(80 + i * 15, 544 + height))
    for text, x, y, size, color in (
        ("UBUNCAST  /  DEMO SESSION", 78, 100, 18, "#ff4da6"),
        ("STATION BREAK" if clip else "THE NIGHT SHIFT", 72, 285, 64, "#f1eff8"),
        ("Back to the music." if clip else "Music. Conversation. Your frequency.", 80, 352, 23, "#b6b4cb"),
        ("VIDEO PAD  /  ORIGINAL DEMO CLIP" if clip else "INDEPENDENT RADIO  /  ORIGINAL DEMO MEDIA", 80, 668, 13, "#51b8ff"),
    ):
        font = QtGui.QFont("DejaVu Sans", size)
        font.setBold(size in (18, 64))
        painter.setFont(font)
        painter.setPen(QtGui.QColor(color))
        painter.drawText(x, y, text)
    painter.end()
    if not canvas.save(str(path), "PNG"):
        raise RuntimeError(f"Could not save demo artwork: {path}")


def prepare_media(directory):
    artwork(directory / "night-shift.png")
    artwork(directory / "station-break.png", clip=True)
    # Real, tagged FLAC files; no placeholder rows or invented playback times.
    music = []
    for index, (title, frequency, seconds) in enumerate((
        ("Midnight Signal", 220, 82), ("Afterglow", 277, 74),
        ("Digital Horizon", 330, 96), ("Night Drive", 196, 88),
        ("Satellite Dreams", 247, 68), ("Last Transmission", 294, 92),
    )):
        path = directory / (title.lower().replace(" ", "-") + ".flac")
        ffmpeg("-f", "lavfi", "-i", f"sine=frequency={frequency}:sample_rate=48000:duration={seconds}",
               "-af", "tremolo=f=3:d=0.7,aecho=0.7:0.4:180:0.25,afade=t=in:d=0.5,volume=0.7",
               "-t", seconds, "-ac", 2, "-metadata", f"title={title}",
               "-metadata", "artist=UbunCast Demo", "-c:a", "flac", path)
        music.append(path)
    clip = directory / "station-break.mp4"
    ffmpeg("-loop", 1, "-framerate", 15, "-i", directory / "station-break.png",
           "-i", AUDIO_ASSETS / "quantum-quiz.flac", "-t", 30,
           "-vf", "scale=640:360,eq=brightness=0.025*sin(2*PI*t):eval=frame",
           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-metadata", "title=Station Break", clip)
    return music, clip


class Capture:
    def __init__(self, app, directory, output):
        self.app, self.output = app, output
        self.config = Config(directory)
        values = self.config.snapshot()
        values["video"]["fps"] = 15
        values["appearance"]["font_family"] = "DejaVu Sans"
        values["recording"].update(directory=str(directory / "recordings"), audio_only=True, multitrack=True)
        values["replay"].update(audio_only=True, seconds=30, megabytes=16)
        values["playlists"].update(local_output=False, gain_db=-9)
        values["metadata"].update(enabled=True, mode="automatic", idle_title="The Night Shift · UbunCast Demo")
        self.config.save(values)
        self.store = Store(directory, values["database"])
        self.engine = Engine(values, directory)
        self.controller = Controller(self.config, self.store, self.engine)
        self.window = None
        self.screenshots = []

    def wait(self, predicate=lambda: True, *, seconds=.25, timeout=15):
        deadline = time.monotonic() + timeout
        earliest = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.controller.tick()
            self.app.processEvents()
            if time.monotonic() >= earliest and predicate():
                return
            time.sleep(.01)
        raise RuntimeError("Timed out waiting for demo playback: " + json.dumps(self.controller.status(), default=str))

    def source(self, name, kind, *, gain=0, tracks=(), order=None, **overrides):
        settings = source_defaults(kind)
        settings.update(overrides)
        settings["recording_tracks"].update({str(n): n in tracks for n in range(2, 7)})
        source = {"scene_id": self.controller.scene_id, "name": name,
                  "kind": kind, "settings": settings, "gain_db": gain}
        if order is not None:
            source["sort_order"] = order
        return self.store.save_source(source)

    @staticmethod
    def tab(tabs, title):
        for index in range(tabs.count()):
            if tabs.tabText(index) == title:
                tabs.setCurrentIndex(index)
                return
        raise ValueError(f"Missing tab: {title}")

    def shot(self, filename, widget):
        if widget is self.window:
            # Refresh the full themed layout after changing workspace or mode.
            # This avoids stale offscreen paint regions around the header.
            self.window.apply_appearance()
        self.wait()
        widget.clearFocus()
        widget.repaint()
        # Render the complete widget tree, including unchanged header widgets
        # after a workspace switch, rather than reusing the screen backing store.
        pixmap = QtGui.QPixmap(widget.size())
        pixmap.fill(widget.palette().color(QtGui.QPalette.ColorRole.Window))
        widget.render(pixmap)
        path = self.output / filename
        if pixmap.isNull() or not pixmap.save(str(path), "PNG"):
            raise RuntimeError(f"Could not capture {filename}")
        self.screenshots.append({"file": filename, "width": pixmap.width(), "height": pixmap.height()})
        print(f"Captured {filename} ({pixmap.width()} × {pixmap.height()})", flush=True)

    def dialog(self, filename, dialog, tab=None):
        try:
            if tab:
                self.tab(dialog.tabs, tab)
            dialog.show()
            # The offscreen plugin reports a small virtual screen; restore the
            # capture size after the application's normal centering has run.
            dialog.resize(1080, 860)
            self.shot(filename, dialog)
        finally:
            dialog.reject()
            dialog.deleteLater()
            self.app.processEvents()

    def run(self, music, clip):
        c = self.controller
        self.store.rename_scene(c.scene_id, "The Night Shift · Demo")
        self.store.add_scene("Interview")
        self.store.add_scene("Music break")
        pads = source_defaults("sample_pad")["pads"]
        add_starter_sounds(pads)
        pads["4"]["loop"] = True
        audio = self.source("Show jingles", "sample_pad", gain=-12, tracks=(4,), pads=pads)
        clips = source_defaults("video_pad")["pads"]
        clips["1"].update(path=str(clip), label="Station Break · 30s")
        self.source("Show artwork", "image", path=str(self.config.directory / "night-shift.png"))
        # A quiet, synthetic signal demonstrates real meters without opening a mic.
        self.source("Voice signal · demo", "tone", gain=-15, tracks=(2,), frequency=165,
                    processing={**RADIO_READY, "denoise": False})
        c.refresh_sources()
        primary = c.library.save("Night Shift · Music", mode="shuffle", memory=100)
        secondary = c.library.save("Station IDs & Breaks")
        c.engine.playlist_importer.submit(primary, music)
        self.wait(lambda: not c.engine.playlist_importer.status()["active"], timeout=30)
        c.engine.playlist_importer.submit(secondary, [AUDIO_ASSETS / name for name in
                                                    ("packet-shift.flac", "orbit-offline.flac", "quantum-quiz.flac")])
        self.wait(lambda: not c.engine.playlist_importer.status()["active"], timeout=30)
        if len(c.library.entries(primary)) != len(music) or len(c.library.entries(secondary)) != 3:
            raise RuntimeError("The demo library did not import every expected track.")
        c.perform("playlist.configure", {"settings": {"primary": primary, "secondary": secondary,
                                                       "rotation": True, "local_output": False,
                                                       "recording_tracks": {str(n): n == 3 for n in range(2, 7)}}})
        self.engine.start()
        self.window = w = Window(c)
        w.resize(1780, 1120)
        w.show()
        self.wait(lambda: audio in self.engine.decoders)
        w.splitter.setSizes([355, 1090, 285])
        w.sources_splitter.setSizes([285, 650])
        w.center_splitter.setSizes([560, 430])
        # Force the first demo track for repeatable captures; Real Shuffle remains on.
        first = c.library.entries(primary)[0]
        c.perform("playlist.track", {"entry": first["id"]})
        self.wait(lambda: self.engine.playlist.status()["position"] > .3)
        c.perform("playlist.seek", {"seconds": 18})
        c.perform("sample.trigger", {"id": audio, "number": 4})
        c.perform("record.start")
        c.perform("replay.start")
        self.wait(lambda: c.status()["outputs"]["record"]["state"] == "active" and c.status()["replay"]["segments"] > 1,
                  seconds=3)
        self.shot("studio.png", w)
        w.toggle_theme()
        self.shot("studio-light.png", w)
        w.toggle_theme()

        w.workspace.setCurrentIndex(1)
        w.playlist_page.tracks.setColumnWidth(0, 440)
        w.playlist_page.tracks.setColumnWidth(1, 230)
        self.shot("playlists.png", w)
        w.workspace.setCurrentIndex(0)

        video = self.source("On-screen clips", "video_pad", gain=-15, tracks=(5,), order=0, pads=clips)
        c.refresh_sources()
        self.wait(lambda: video in self.engine.decoders)
        c.perform("sample.trigger", {"id": video, "number": 1})
        self.wait(lambda: self.engine.decoders[video].video_frame() is not None, seconds=.7)
        self.shot("video-pad.png", w)
        self.dialog("mixing.png", MixingDialog(c, parent=w))
        c.perform("sample.stop_all", {"id": video})
        self.store.delete_source(video)
        c.refresh_sources()
        self.wait(lambda: video not in self.engine.decoders)

        # Microphone settings are shown as an unsaved source editor. No physical
        # microphone is opened and no capture permission is requested.
        microphone = SourceDialog(c.scene_id, self.config.values["video"], parent=w)
        microphone.name.setText("Presenter microphone · setup demo")
        self.dialog("voice-isolation.png", microphone, "Voice isolation")
        microphone = SourceDialog(c.scene_id, self.config.values["video"], parent=w)
        microphone.name.setText("Presenter microphone · setup demo")
        self.dialog("production-tone.png", microphone, "Production tone")

        self.tab(w.tabs, "Metadata")
        w.center_splitter.setSizes([300, 690])
        self.shot("metadata.png", w.metadata_page)
        self.tab(w.tabs, "Broadcast destinations")
        self.tab(w.destinations.tabs, "Icecast servers")
        self.shot("destinations.png", w.destinations)
        self.dialog("recording-settings.png", SettingsDialog(c, w), "Recording & replay")

        c.perform("record.stop")
        c.perform("replay.stop")
        self.wait(lambda: not self.engine.finalizing)
        recordings = self.store.recordings()
        if not recordings:
            raise RuntimeError("The demo recording was not cataloged.")
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", recordings[0]["path"]],
                               capture_output=True, check=True, timeout=15)
        streams = json.loads(probe.stdout)["streams"]
        if len(streams) != 6 or any(stream["codec_name"] != "flac" for stream in streams):
            raise RuntimeError("The demo recording did not contain six FLAC tracks.")
        print("Verified demo recording: six real FLAC audio tracks.", flush=True)
        self.dialog("production-copy.png", ProductionDialog(c, recordings[0]["path"], w))
        self.dialog("appearance.png", SettingsDialog(c, w), "Appearance")

        manifest = {"version": __version__, "capture": "Real Qt widgets and FFmpeg playback; isolated temporary profile",
                    "media": "Bundled sounds and original synthetic demo media; no network destinations started",
                    "screenshots": self.screenshots}
        (self.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print("Demo completed. Screenshots retained; temporary profile will be removed.", flush=True)

    def close(self):
        if self.window:
            self.window.closing = True
            self.window.timer.stop()
            self.window.captures.stop()
            self.window.close()
        self.engine.shutdown()
        self.controller.collect_completions()
        self.store.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "screenshots")
    args = parser.parse_args()
    for executable in ("ffmpeg", "ffprobe"):
        if not shutil.which(executable):
            parser.error(f"{executable} is required")
    args.output.mkdir(parents=True, exist_ok=True)
    app = W.QApplication([])
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="ubuncast-readme-") as temporary:
        directory = Path(temporary)
        music, clip = prepare_media(directory)
        capture = Capture(app, directory, args.output)
        try:
            capture.run(music, clip)
        finally:
            capture.close()


if __name__ == "__main__":
    main()
