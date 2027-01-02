"""Install-time setup and service entry point."""

import argparse
import fcntl
import getpass
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
from urllib import request

from . import __version__
from .config import Config, atomic_write
from .http import ROOT, WebServer, viewer_archive
from .runtime import Relay
from .security import hash_password
from .whisper_api import NoRedirects


def vendor_player():
    sources = {"video.min.js": "https://vjs.zencdn.net/8.24.2/video.min.js",
               "video-js.min.css": "https://vjs.zencdn.net/8.24.2/video-js.min.css",
               "LICENSE.txt": "https://cdn.jsdelivr.net/npm/video.js@8.24.2/LICENSE"}
    target = ROOT / "viewer" / "vendor"
    files = {}
    # Only the pinned HTTPS distribution URLs above are requested. Do not
    # follow redirects or route an install-time fetch through an implicit proxy.
    opener = request.build_opener(request.ProxyHandler({}), NoRedirects())
    for filename, url in sources.items():
        with opener.open(url, timeout=25) as response:
            body = response.read(4 * 1024 * 1024 + 1)
            if not body or len(body) > 4 * 1024 * 1024 or body.lstrip().startswith(b"<!DOCTYPE"):
                raise ValueError("The Video.js download was not a valid distribution file.")
            files[filename] = body
    for filename, body in files.items():
        atomic_write(target / filename, body, private=False)
    print("Video.js 8.24.2 and its license are installed locally for the viewer and future exports.")


def diagnostics():
    ffmpeg = shutil.which("ffmpeg")
    encoders = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=10).stdout if ffmpeg else ""
    return {"version": __version__, "python": sys.version.split()[0], "ffmpeg": bool(ffmpeg),
            "ffprobe": bool(shutil.which("ffprobe")), "h264_encoder": "libx264" in encoders,
            "aac_encoder": " aac " in encoders, "local_videojs": (ROOT / "viewer" / "vendor" / "video.min.js").exists()}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0].startswith("--data-dir"):
        argv.insert(0, "serve")
    parser = argparse.ArgumentParser(description="UbunCast Relay: independent RTMP → HLS / S3 server")
    parser.add_argument("--version", action="version", version=__version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent.parent / "data")
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("init", parents=[common], help="Create or reset the administrator password")
    setup.add_argument("--password-stdin", action="store_true", help="Read one password line from standard input")
    serve = commands.add_parser("serve", parents=[common], help="Run the RTMP receiver and administrator dashboard")
    serve.add_argument("--host", help="HTTP bind address, default 127.0.0.1")
    serve.add_argument("--port", type=int, help="HTTP port, default 8788")
    serve.add_argument("--public-url", help="Public dashboard origin, such as https://relay.example.com")
    commands.add_parser("diagnose", parents=[common], help="Check local media prerequisites")
    commands.add_parser("caption-probe", parents=[common], help="Test recent live audio with the configured recognizer (cached models only in local mode); report counts only")
    commands.add_parser("vendor-player", parents=[common], help="Download the pinned Video.js player and license")
    export = commands.add_parser("export-viewer", parents=[common], help="Export the standalone static viewer")
    export.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "diagnose":
        result = diagnostics()
        print(json.dumps(result, indent=2))
        return 0 if result["ffmpeg"] and result["h264_encoder"] and result["aac_encoder"] else 1
    if args.command == "caption-probe":
        from .audience_captions import probe_capture
        try:
            print(json.dumps(probe_capture(args.data_dir), indent=2))
            return 0
        except Exception as exc:
            print(json.dumps({"stage": "probe-error", "error_type": type(exc).__name__,
                              "help": "Check that captions are enabled, mobile is live, and the selected model is installed and cached."}, indent=2))
            return 1
    if args.command == "vendor-player":
        try:
            vendor_player()
            return 0
        except (OSError, ValueError) as exc:
            print("Could not download local Video.js assets. Check network access and run vendor-player again.\n" + str(exc), file=sys.stderr)
            return 1
    config = Config(args.data_dir)
    if args.command == "init":
        if args.password_stdin:
            password = sys.stdin.readline(258).rstrip("\r\n")
        else:
            password = getpass.getpass("Administrator password (12+ characters): ")
            if password != getpass.getpass("Confirm password: "):
                parser.error("Passwords do not match.")
        values = config.snapshot()
        try:
            values["security"]["password_hash"] = hash_password(password)
            config.save(values)
        except ValueError as exc:
            parser.error(str(exc))
        print("Administrator password saved. Start with ./run.sh serve, then open http://127.0.0.1:8788/")
        return 0
    if not config.values["security"]["password_hash"]:
        parser.error("Set an administrator password first: ./run.sh init")
    # One process owns a data directory, including exports, settings and its upload ledger.
    with (config.directory / "relay.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            parser.error("Another relay process is using this data directory. Use the dashboard to export its viewer.")
        if args.command == "serve":
            values = config.snapshot()
            old_port = values["server"]["port"]
            for key in ("host", "port", "public_url"):
                value = getattr(args, key)
                if value is not None:
                    values["server"][key] = value
            if args.port is not None and args.public_url is None and values["server"]["public_url"] == f"http://127.0.0.1:{old_port}":
                values["server"]["public_url"] = f"http://127.0.0.1:{args.port}"
            try:
                config.save(values)
            except ValueError as exc:
                parser.error(str(exc))
        relay = Relay(config)
        if args.command == "export-viewer":
            try:
                atomic_write(args.output, viewer_archive(relay), private=False)
                print("Viewer exported to " + str(args.output.resolve()))
            finally:
                relay.store.close()
            return 0
        server = None
        try:
            server = WebServer((config.values["server"]["host"], config.values["server"]["port"]), relay)
            relay.start()
            def shutdown(*_):
                threading.Thread(target=server.shutdown, daemon=True).start()
            signal.signal(signal.SIGTERM, shutdown)
            signal.signal(signal.SIGINT, shutdown)
            print(f"UbunCast Relay {__version__}: {config.values['server']['public_url']}/", flush=True)
            server.serve_forever(poll_interval=.3)
        except (OSError, ValueError) as exc:
            print(config.redact(exc), file=sys.stderr)
            return 1
        finally:
            if server:
                server.server_close()
            relay.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
