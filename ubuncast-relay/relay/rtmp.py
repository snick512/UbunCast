"""Bounded RTMP publishing receiver for classic H.264/AAC broadcasters.

Implements the simple RTMP handshake, AMF0 commands, chunk headers 0–3,
extended timestamps, acknowledgements and ping replies. Only authenticated
publishers may open the FLV pipe to FFmpeg; playback uses HLS over HTTP.
"""

from dataclasses import dataclass, field
import hmac
import os
import socket
import socketserver
import struct
import threading
import time

from .mobile_access import check_address


MAX_MESSAGE = 8 * 1024 * 1024


def amf(value):
    if value is None:
        return b"\x05"
    if isinstance(value, bool):
        return b"\x01" + bytes([value])
    if isinstance(value, (int, float)):
        return b"\x00" + struct.pack(">d", value)
    if isinstance(value, str):
        data = value.encode()
        return b"\x02" + struct.pack(">H", len(data)) + data
    if isinstance(value, dict):
        result = b"\x03"
        for key, item in value.items():
            data = key.encode()
            result += struct.pack(">H", len(data)) + data + amf(item)
        return result + b"\x00\x00\x09"
    raise ValueError("Unsupported AMF value.")


def decode_amf(data):
    offset, count = 0, 0

    def read(size):
        nonlocal offset
        if size < 0 or offset + size > len(data):
            raise ValueError("Truncated AMF command.")
        result = data[offset:offset + size]
        offset += size
        return result

    def value(depth=0):
        nonlocal count
        count += 1
        if depth > 12 or count > 256:
            raise ValueError("AMF command exceeds its limits.")
        kind = read(1)[0]
        if kind == 0:
            return struct.unpack(">d", read(8))[0]
        if kind == 1:
            return bool(read(1)[0])
        if kind in {2, 12}:
            size = int.from_bytes(read(2 if kind == 2 else 4), "big")
            if size > 65536:
                raise ValueError("AMF string is too long.")
            return read(size).decode("utf-8", "replace")
        if kind in {5, 6}:
            return None
        if kind in {3, 8}:
            if kind == 8:
                read(4)  # ECMA array count; the object-end marker is authoritative.
            result = {}
            while True:
                size = int.from_bytes(read(2), "big")
                if size == 0 and data[offset:offset + 1] == b"\x09":
                    read(1)
                    return result
                key = read(size).decode("utf-8", "replace")
                result[key] = value(depth + 1)
        if kind == 10:
            size = int.from_bytes(read(4), "big")
            if size > 256:
                raise ValueError("AMF array is too long.")
            return [value(depth + 1) for _ in range(size)]
        raise ValueError("Unsupported AMF command encoding.")

    result = []
    while offset < len(data):
        result.append(value())
    return result


@dataclass
class Chunk:
    timestamp: int = 0
    delta: int = 0
    length: int = 0
    kind: int = 0
    stream: int = 0
    extended: bool = False
    data: bytearray = field(default_factory=bytearray)


class Connection:
    def __init__(self, sock, relay, address="127.0.0.1"):
        self.socket, self.relay = sock, relay
        self.address, self.role = address, "desktop"
        self.chunk_size, self.out_chunk_size = 128, 128
        self.channels = {}
        self.received, self.acknowledged, self.window = 0, 0, 2500000
        self.job = None
        self.connected = False
        self.deadline = time.monotonic() + 15
        self.pending = 0

    def read(self, size):
        data = bytearray()
        while len(data) < size:
            if self.job is None and time.monotonic() > self.deadline:
                raise TimeoutError("Publisher authentication timed out.")
            part = self.socket.recv(size - len(data))
            if not part:
                raise EOFError
            data.extend(part)
            self.received += len(part)
        return bytes(data)

    def send(self, kind, body, stream=0, channel=2):
        header = bytes([channel]) + b"\0\0\0" + len(body).to_bytes(3, "big") + bytes([kind]) + stream.to_bytes(4, "little")
        result = bytearray(header)
        for position in range(0, len(body), self.out_chunk_size):
            if position:
                result.append(0xc0 | channel)
            result.extend(body[position:position + self.out_chunk_size])
        self.socket.sendall(result)

    def command(self, *values, stream=0):
        self.send(20, b"".join(amf(v) for v in values), stream, 3)

    def status(self, code, description, error=False):
        self.command("onStatus", 0, None, {"level": "error" if error else "status", "code": code,
                     "description": description}, stream=1)

    def handshake(self):
        self.socket.settimeout(10)
        hello = self.read(1537)
        if hello[0] != 3:
            raise ValueError("Only unencrypted RTMP version 3 is supported.")
        server = struct.pack(">II", int(time.time()) & 0xffffffff, 0) + os.urandom(1528)
        self.socket.sendall(b"\x03" + server + hello[1:])
        self.read(1536)

    def message(self):
        while True:
            first = self.read(1)[0]
            fmt, channel = first >> 6, first & 63
            if channel == 0:
                channel = self.read(1)[0] + 64
            elif channel == 1:
                channel = int.from_bytes(self.read(2), "little") + 64
            previous = self.channels.get(channel)
            if previous is None:
                if fmt != 0 or len(self.channels) >= 64:
                    raise ValueError("Invalid RTMP chunk history.")
                previous = self.channels[channel] = Chunk()
            if fmt != 3 and previous.data:
                raise ValueError("An RTMP message was interrupted on the same channel.")
            continued = bool(previous.data)
            if fmt != 3:
                timestamp = int.from_bytes(self.read(3), "big")
                previous.extended = timestamp == 0xffffff
                if fmt in {0, 1}:
                    previous.length = int.from_bytes(self.read(3), "big")
                    previous.kind = self.read(1)[0]
                if fmt == 0:
                    previous.stream = int.from_bytes(self.read(4), "little")
                if previous.extended:
                    timestamp = int.from_bytes(self.read(4), "big")
                if fmt == 0:
                    previous.timestamp, previous.delta = timestamp, 0
                else:
                    previous.delta = timestamp
                    previous.timestamp = (previous.timestamp + timestamp) & 0xffffffff
            else:
                if previous.extended:
                    self.read(4)
                if not continued:
                    previous.timestamp = (previous.timestamp + previous.delta) & 0xffffffff
            if previous.length > MAX_MESSAGE:
                raise ValueError("RTMP message exceeds 8 MB.")
            amount = min(self.chunk_size, previous.length - len(previous.data))
            self.pending += amount
            if self.pending > MAX_MESSAGE:
                raise ValueError("RTMP pending messages exceed 8 MB.")
            previous.data.extend(self.read(amount))
            if self.received - self.acknowledged >= self.window:
                self.send(3, struct.pack(">I", self.received & 0xffffffff))
                self.acknowledged = self.received
            if len(previous.data) == previous.length:
                body = bytes(previous.data)
                self.pending -= len(body)
                previous.data.clear()
                return previous.kind, previous.stream, previous.timestamp, body

    def authenticate(self, name):
        expected = self.relay.config.snapshot()["mobile" if self.role == "mobile" else "ingest"]["stream_key"]
        return isinstance(name, str) and hmac.compare_digest(name.encode(), expected.encode())

    def invoke(self, body):
        if len(body) > 65536:
            raise ValueError("RTMP command is too large.")
        values = decode_amf(body)
        if len(values) < 2 or not isinstance(values[0], str) or not isinstance(values[1], (float, int)):
            raise ValueError("Invalid RTMP command.")
        command, transaction = values[:2]
        if command == "connect":
            properties = values[2] if len(values) > 2 and isinstance(values[2], dict) else {}
            settings = self.relay.config.snapshot()
            application = properties.get("app")
            if application == settings["mobile"]["application"]:
                check_address(settings["mobile"], self.address)
                self.role = "mobile"
            if self.connected or application not in {settings["ingest"]["application"], settings["mobile"]["application"]}:
                self.command("_error", transaction, None, {"level": "error", "code": "NetConnection.Connect.Rejected", "description": "Unknown application."})
                raise PermissionError("Rejected an unknown RTMP application.")
            self.connected = True
            self.send(5, struct.pack(">I", self.window))
            self.send(6, struct.pack(">IB", self.window, 2))
            self.send(1, struct.pack(">I", 4096))
            self.out_chunk_size = 4096
            self.command("_result", transaction, {"fmsVer": "FMS/3,5,7,7009", "capabilities": 31},
                         {"level": "status", "code": "NetConnection.Connect.Success", "description": "Connected.", "objectEncoding": 0})
        elif not self.connected:
            raise PermissionError("Connect before publishing.")
        elif command == "createStream":
            self.command("_result", transaction, None, 1)
        elif command in {"releaseStream", "FCPublish"}:
            if len(values) < 4 or not self.authenticate(values[3]):
                self.status("NetStream.Publish.BadName", "Incorrect stream key.", True)
                raise PermissionError("Rejected an incorrect RTMP stream key.")
            self.command("_result", transaction, None, None)
            if command == "FCPublish":
                self.command("onFCPublish", 0, None, {"level": "status", "code": "NetStream.Publish.Start",
                             "description": "Stream key accepted."}, stream=1)
        elif command == "publish":
            if self.role == "mobile":
                check_address(self.relay.config.snapshot()["mobile"], self.address)
            if len(values) < 4 or not self.authenticate(values[3]):
                self.status("NetStream.Publish.BadName", "Incorrect stream key.", True)
                raise PermissionError("Rejected an incorrect RTMP stream key.")
            if self.job:
                raise ValueError("A connection may publish only one stream.")
            try:
                self.job = self.relay.begin(self.role, self.disconnect)
            except RuntimeError:
                self.status("NetStream.Publish.BadName", "Another broadcaster is already connected to this input, or mobile takeover is disabled.", True)
                raise PermissionError("Rejected a second simultaneous publisher.") from None
            self.socket.settimeout(self.relay.config.snapshot()["ingest"]["idle_timeout"])
            self.job.write(b"FLV\x01\x05\0\0\0\x09\0\0\0\0")
            self.send(4, struct.pack(">HI", 0, 1))
            self.status("NetStream.Publish.Start", "Publishing accepted.")
        elif command in {"deleteStream", "closeStream", "FCUnpublish"}:
            raise EOFError
        elif transaction:
            self.command("_result", transaction, None, None)

    def media(self, kind, timestamp, body):
        if not self.job:
            raise PermissionError("Authenticate before sending media.")
        if kind == 18 and body.startswith(amf("@setDataFrame")):
            body = body[len(amf("@setDataFrame")):]
        timestamp &= 0xffffffff
        tag = (bytes([kind]) + len(body).to_bytes(3, "big") + (timestamp & 0xffffff).to_bytes(3, "big")
               + bytes([timestamp >> 24]) + b"\0\0\0" + body + (11 + len(body)).to_bytes(4, "big"))
        self.job.write(tag)

    def disconnect(self):
        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass

    def run(self):
        try:
            self.handshake()
            while True:
                kind, stream, timestamp, body = self.message()
                if kind == 1:
                    if len(body) != 4 or not 1 <= int.from_bytes(body, "big") <= 65536:
                        raise ValueError("Invalid RTMP chunk size.")
                    self.chunk_size = int.from_bytes(body, "big")
                elif kind == 2 and len(body) == 4:
                    aborted = self.channels.get(int.from_bytes(body, "big"))
                    if aborted:
                        self.pending -= len(aborted.data)
                        aborted.data.clear()
                elif kind == 5 and len(body) == 4:
                    self.window = max(262144, min(16000000, int.from_bytes(body, "big")))
                elif kind == 4 and len(body) >= 6 and body[:2] == b"\0\x06":
                    self.send(4, b"\0\x07" + body[2:6])
                elif kind in {20, 17}:
                    self.invoke(body[1:] if kind == 17 and body[:1] == b"\0" else body)
                elif kind in {8, 9, 18} and stream == 1:
                    self.media(kind, timestamp, body)
                elif kind == 22:
                    raise ValueError("RTMP aggregate packets are unsupported; use standard AVC/AAC publishing.")
        except EOFError:
            pass
        except (OSError, ValueError, RuntimeError, PermissionError) as exc:
            self.relay.event(str(exc) or "RTMP connection closed.", "warning")
        finally:
            if self.job:
                self.relay.end(self.job)


class Receiver(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    block_on_close = False
    request_queue_size = 16

    def __init__(self, address, relay):
        self.relay = relay
        self.slots = threading.BoundedSemaphore(16)
        self.clients, self.client_lock = set(), threading.RLock()
        super().__init__(address, Handler)

    def verify_request(self, request, address):
        return self.slots.acquire(blocking=False)

    def process_request_thread(self, request, address):
        with self.client_lock:
            self.clients.add(request)
        try:
            super().process_request_thread(request, address)
        finally:
            with self.client_lock:
                self.clients.discard(request)
            self.slots.release()

    def close_clients(self):
        with self.client_lock:
            for client in list(self.clients):
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        Connection(self.request, self.server.relay, self.client_address[0]).run()
