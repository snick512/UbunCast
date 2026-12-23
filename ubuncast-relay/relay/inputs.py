"""Live input slots: consume standby publishers and resume at their live edge."""

import time
import uuid


FLV_HEADER = b"FLV\x01\x05\0\0\0\x09\0\0\0\0"


class Input:
    def __init__(self, relay, role, disconnect=None, owner=None):
        self.relay, self.role, self.disconnect = relay, role, disconnect
        self.id = uuid.uuid4().hex
        self.owner = owner  # Browser session only; native RTMP has no browser owner.
        self.started = self.last_media = time.monotonic()
        self.headers, self.origin, self.ended = {}, None, False
        self.expect_video = False
        self.orientation = "auto"
        self.desktop_subscribers = set()
        self.desktop_recording_requested = None

    def write(self, data):
        if self.ended:
            raise RuntimeError("This publisher has been disconnected.")
        if data.startswith(b"FLV"):
            return
        if len(data) < 17 or data[0] not in {8, 9}:
            return  # Metadata is not needed for decoding; do not retain arbitrary script data.
        kind, body = data[0], data[11:-4]
        if not (kind == 8 and body[0] >> 4 == 10 or kind == 9 and body[0] & 15 == 7):
            raise ValueError("Publish AAC audio and H.264 video to the relay.")
        timestamp = int.from_bytes(data[4:7], "big") | data[7] << 24
        config = body[1] == 0 and (kind == 9 and body[0] & 15 == 7 or kind == 8 and body[0] >> 4 == 10)
        with self.relay.route_lock:
            if self.ended or not self.relay.receiver:
                raise RuntimeError("This publisher has been disconnected.")
            if config:
                if len(data) > 65536:
                    raise ValueError("Publisher codec configuration exceeds 64 KiB.")
                self.headers[kind] = body
            payload = not config and body[1] == 1 and kind in self.headers and len(body) > (5 if kind == 9 else 2)
            if payload:
                self.last_media = time.monotonic()
            ready = payload and (not (9 in self.headers or self.expect_video) or kind == 9 and body[0] >> 4 == 1)
            if ready and self.relay.active_input is not self:
                if self.role == "mobile" or self.relay.active_input is None:
                    if (self.role == "mobile" and self.relay.active_input and self.relay.active_input.role == "desktop"
                            and not self.relay.config.values["mobile"]["priority"]):
                        raise RuntimeError("Mobile takeover is disabled for the current desktop broadcast.")
                    self.relay.activate_input(self)
            if self.relay.active_input is not self:
                return  # Continue reading / acknowledging the standby RTMP connection.
            job = self.relay.job
            if not job:
                return
            if self.origin is None:
                if config:
                    job.write(tag(kind, 0, body))
                    return
                if not ready:
                    return
                self.origin = timestamp
            relative = (timestamp - self.origin) & 0xffffffff
            relative = relative if relative < 0x80000000 else 0
            job.write(tag(kind, relative, body))
            if self.role == "mobile" and (config or payload):
                for subscriber in tuple(self.desktop_subscribers):
                    subscriber.offer(self, kind, timestamp, body, config, ready)


def tag(kind, timestamp, body):
    return (bytes([kind]) + len(body).to_bytes(3, "big") + (timestamp & 0xffffff).to_bytes(3, "big")
            + bytes([timestamp >> 24]) + b"\0\0\0" + body + (11 + len(body)).to_bytes(4, "big"))
