"""Application lifecycle and CLI entry point."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import sys

from .config import Config, source_defaults, DEFAULTS, validate, data_directory
from .console import Console
from .controller import Controller
from .devices import capabilities
from .media.engine import Engine
from .qt import QtCore, QtGui, QtWidgets as W
from .security import redact
from .storage import Store
from . import __version__


def demo(store, scene_id, video):
    if store.sources(scene_id):
        return
    # Explicit --demo only. Synthetic sources let users test without live devices.
    for name, kind, overrides in (
        ("Studio title", "text", {"text": "Your voice.\nYour picture.\nYour broadcast.", "x": 70, "y": 90, "width": video["width"] - 100, "font_size": 48, "color": "#ffffff"}),
        ("Signal check", "tone", {}),
        ("Studio background", "color", {"color": "#19152b"}),
    ):
        settings = source_defaults(kind)
        settings.update(width=video["width"], height=video["height"])
        settings.update(overrides)
        store.save_source({"scene_id": scene_id, "name": name, "kind": kind, "settings": settings,
                           "gain_db": -12 if kind == "tone" else 0, "muted": False, "visible": True})


def main(argv=None):
    parser = argparse.ArgumentParser(description="UbunCast desktop video and radio studio")
    parser.add_argument("--version", action="version", version=f"UbunCast {__version__}")
    parser.add_argument("--benchmark-audio", action="store_true", help="Measure CPU cost of the three live voice processing modes")
    parser.add_argument("--master-file", type=Path, help="Create a Radio Ready Production copy of a completed file")
    parser.add_argument("--master-output", type=Path, help="New production output filename; never overwrites")
    parser.add_argument("--apply-voice-chain", action="store_true", help="Apply Radio Ready Production isolation / EQ / compression to a raw file")
    parser.add_argument("--data-dir", type=Path, help="Override the private configuration and database directory")
    parser.add_argument("--demo", action="store_true", help="Add a demo scene on an empty installation")
    parser.add_argument("--diagnose", action="store_true", help="Print FFmpeg / capture capabilities and exit")
    parser.add_argument("--headless", action="store_true", help="Run saved sources and the configured web console without a window")
    args = parser.parse_args(argv)
    if args.headless and not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    lock = None
    store = engine = controller = console = window = None
    try:
        if args.benchmark_audio or args.master_file:
            from .media.production import benchmark_audio, master_file, suggested_suffix
            path = (args.data_dir or data_directory()) / "config.json"
            values = validate(json.loads(path.read_text()) if path.exists() else {})
            if args.benchmark_audio:
                print(json.dumps(benchmark_audio(ffmpeg=values["encoder"]["ffmpeg"]), indent=2))
            else:
                if args.apply_voice_chain:
                    values["production"]["apply_voice_chain"] = True
                target = args.master_output or args.master_file.with_name(args.master_file.stem + "-RadioReady" + suggested_suffix(args.master_file))
                print(json.dumps(master_file(args.master_file, target, values), indent=2))
            return 0
        if args.diagnose:
            path = (args.data_dir or data_directory()) / "config.json"
            values = validate(json.loads(path.read_text()) if path.exists() else DEFAULTS)
            print(json.dumps(capabilities(values), indent=2))
            return 0
        config = Config(args.data_dir)
        lock = (config.directory / "studio.lock").open("w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("UbunCast is already running for this data directory.", file=sys.stderr)
            return 1
        app = W.QApplication([sys.argv[0]])
        app.setApplicationName("UbunCast")
        app.setApplicationVersion(__version__)
        app.setOrganizationName("Clifford")
        app.setStyle("Fusion")
        app.setQuitOnLastWindowClosed(not args.headless)
        store = Store(config.directory, config.values["database"])
        engine = Engine(config.values, config.directory)
        controller = Controller(config, store, engine)
        if args.demo:
            demo(store, controller.scene_id, config.values["video"])
            controller.refresh_sources()
        engine.start()
        console = Console(controller)
        controller.console = console
        try:
            console.configure(config.values)
        except ValueError as exc:
            controller.notices.put(("error", str(exc)))
            if args.headless:
                raise
        if args.headless:
            if not console.server:
                raise ValueError("Enable the mobile console in desktop Settings before using --headless.")
            timer = QtCore.QTimer()
            timer.timeout.connect(controller.tick)
            timer.start(100)
            print("UbunCast console: " + ", ".join(console.urls()), flush=True)
        else:
            from .ui.window import Window
            window = Window(controller)
            window.show()
        signal.signal(signal.SIGINT, lambda *_: app.quit())
        signal.signal(signal.SIGTERM, lambda *_: app.quit())
        pulse = QtCore.QTimer()
        pulse.timeout.connect(lambda: None)
        pulse.start(250)  # Give Python opportunities to handle SIGINT during Qt's loop.
        return app.exec()
    except Exception as exc:
        values = config.values if "config" in locals() else {}
        print("UbunCast: " + redact(exc, values), file=sys.stderr)
        return 1
    finally:
        if window:
            window.captures.stop()
        if console:
            console.stop()
        if engine:
            engine.shutdown()
        if controller:
            controller.collect_completions()
            controller.store.close()
        elif store:
            store.close()
        if lock:
            lock.close()
