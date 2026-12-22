"""Bounded, source-specific FLV tap for an authenticated desktop recorder.

This capability does not start or stop Relay's own recordings or public output.
"""
from collections import deque
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

from .inputs import FLV_HEADER, tag


class Subscription:
    LIMIT = 8 * 1024 * 1024

    def __init__(self):
        self.condition = threading.Condition()
        self.items = deque()
        self.size = 0
        self.closed = False
        self.origin = None

    def offer(self, source, kind, timestamp, body, config, ready):
        with self.condition:
            if self.closed:
                return
            if self.origin is None:
                if not ready:
                    return
                self.origin = timestamp
                packets = [FLV_HEADER, *(tag(k, 0, v) for k, v in sorted(source.headers.items()))]
            else:
                packets = []
            relative = (timestamp - self.origin) & 0xffffffff
            packets.append(tag(kind, 0 if relative >= 0x80000000 else relative, body))
            size = sum(map(len, packets))
            if self.size + size > self.LIMIT or len(self.items) + len(packets) > 4096:
                # Never stall a publisher or silently drop packets mid-GOP.
                self.closed = True
                self.condition.notify_all()
                return
            self.items.extend(packets)
            self.size += size
            self.condition.notify()

    def read(self, timeout=1):
        with self.condition:
            self.condition.wait_for(lambda: self.items or self.closed, timeout)
            if self.items:
                data = self.items.popleft()
                self.size -= len(data)
                return data
            return None if self.closed else b""

    def close(self, discard=False):
        with self.condition:
            self.closed = True
            if discard:
                self.items.clear()
                self.size = 0
            self.condition.notify_all()


def revoke(relay):
    """Invalidate the current phone request and discard queued mobile media."""
    with relay.route_lock, relay.lock:
        source = relay.inputs.get("mobile")
        if source:
            source.desktop_recording_requested = None
            for tap in source.desktop_subscribers:
                tap.close(discard=True)


def state(relay):
    with relay.lock:
        source = relay.inputs.get("mobile")
        return {"enabled": bool(relay.config.values["mobile"]["desktop_recording_key"]),
                "session": source.id if source else "",
                "ready": bool(source and relay.active_input is source and source.origin is not None and not source.ended),
                "requested": source.desktop_recording_requested if source else None}


def authorized(handler):
    configured = handler.relay.config.values["mobile"]["desktop_recording_key"]
    headers = handler.headers.get_all("Authorization", [])
    # No token in a URL, no admin or mobile publisher credentials.
    return bool(configured and len(headers) == 1 and headers[0].isascii()
                and secrets.compare_digest(headers[0], "Bearer " + configured))


def get(handler, path):
    if urlsplit(handler.path).query or not authorized(handler):
        raise PermissionError("A valid desktop recording key is required.")
    relay = handler.relay
    if path == "/api/desktop-recording/state":
        return handler.reply(200, state(relay))
    prefix = "/api/desktop-recording/stream/"
    if not path.startswith(prefix) or handler.command != "GET":
        return handler.reply(404, {"error": "Unknown desktop recording endpoint."})
    session = path[len(prefix):]
    if not re.fullmatch(r"[a-f0-9]{32}", session):
        return handler.reply(404, {"error": "Unknown mobile recording session."})
    error = None
    with relay.route_lock:
        source = relay.inputs.get("mobile")
        if not authorized(handler):
            error = (401, {"error": "A valid desktop recording key is required."})
        elif not source or source.id != session or relay.active_input is not source or source.origin is None or source.ended:
            error = (409, {"error": "Mobile session is no longer ready."})
        elif len(source.desktop_subscribers) >= 2:
            error = (429, {"error": "Too many desktop recordings."})
        else:
            tap = Subscription()
            source.desktop_subscribers.add(tap)
    if error:
        return handler.reply(*error)  # Never write to a socket while holding the routing lock.
    try:
        handler.close_connection = True
        handler.send_response(200)
        handler.send_header("Content-Type", "video/x-flv")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("X-Accel-Buffering", "no")
        handler.send_header("Connection", "close")
        handler.end_headers()
        deadline = time.monotonic() + 12
        while authorized(handler):
            data = tap.read()
            if data is None or not authorized(handler):
                break
            if data:
                handler.wfile.write(data)
                handler.wfile.flush()
                deadline = time.monotonic() + 12
            elif time.monotonic() >= deadline:
                break
    except OSError:
        pass
    finally:
        tap.close(discard=True)
        with relay.route_lock:
            source.desktop_subscribers.discard(tap)
