"""Disposable loopback HTTP surfaces for passive security scans.

Uses the real HTTP handlers and relay state with an inert desktop controller.
Never starts ingest, capture, inference, encoders, or cloud delivery.
"""

from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from pathlib import Path
import secrets
import sys
import tempfile
import threading
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "ubuncast-relay")]

from ubuncast.console import ConsoleServer, Handler as ConsoleHandler
from ubuncast.security import Sessions, hash_password as desktop_password
from relay.config import Config
from relay.http import WebServer, Handler as WebServerHandler
from relay.runtime import Relay
from relay.security import hash_password as relay_password


@dataclass
class Site:
    name: str
    origin: str
    password: str
    login: str
    public: tuple
    protected: tuple
    forbidden: tuple = ()


def start_server(stack, server):
    def stop():
        server.shutdown()
        server.server_close()
        thread.join(3)

    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .1}, daemon=True)
    thread.start()
    stack.callback(stop)
    return f"http://127.0.0.1:{server.server_port}"


@contextmanager
def surfaces():
    with ExitStack() as stack:
        directory = stack.enter_context(tempfile.TemporaryDirectory(prefix="ubuncast-web-security-"))
        admin_secret, mobile_secret, console_secret = (secrets.token_urlsafe(32) for _ in range(3))
        config = Config(directory)
        settings = config.snapshot()
        settings["ingest"]["enabled"] = False
        settings["security"]["password_hash"] = relay_password(admin_secret)
        settings["mobile"].update(enabled=True, network_mode="allowlist", allowed_networks="127.0.0.1/32",
                                  password_hash=relay_password(mobile_secret))
        config.save(settings)
        relay = Relay(config)
        stack.callback(relay.close)
        relay_server = WebServer(("127.0.0.1", 0), relay)
        origin = f"http://127.0.0.1:{relay_server.server_port}"
        settings["server"].update(host="127.0.0.1", port=relay_server.server_port, public_url=origin)
        config.save(settings)
        start_server(stack, relay_server)

        def refuse_action(*args, **kwargs):
            raise RuntimeError("The security fixture only permits status reads.")

        desktop = ConsoleServer(("127.0.0.1", 0), ConsoleHandler)
        desktop.controller = SimpleNamespace(status=lambda: {"sources": [], "outputs": {}}, request=refuse_action)
        desktop.sessions = Sessions(desktop_password(console_secret))
        console_origin = start_server(stack, desktop)
        yield (
            Site("relay-admin", origin, admin_secret, "/api/login",
                 ("/", "/assets/dashboard.css", "/assets/dashboard.js", "/watch/", "/watch/viewer.js",
                  "/watch/viewer.css", "/watch/videojs-loader.js", "/watch/viewer-config.json", "/health", "/api/session"),
                 ("/api/state", "/api/settings", "/api/recordings"), ("/api/mobile/state",)),
            Site("relay-mobile", origin, mobile_secret, "/api/mobile/login",
                 ("/broadcast/", "/broadcast/broadcast.css", "/broadcast/broadcast.js", "/api/mobile/session"),
                 ("/api/mobile/state",), ("/api/state", "/api/settings", "/api/recordings")),
            Site("desktop-console", console_origin, console_secret, "/api/login",
                 ("/", "/console.css", "/console.js", "/api/session"), ("/api/status",)),
        )
