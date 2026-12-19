"""Bounded RFC 6455 transport for the same-origin mobile publishing endpoint."""

import base64
import hashlib
import json
import struct


MAX_MESSAGE = 2 * 1024 * 1024
PROTOCOL = "ubuncast.broadcast.v1"


class WebSocketError(ValueError):
    def __init__(self, message, code=1002):
        super().__init__(message)
        self.code = code


def handshake(headers):
    def single(name):
        values = headers.get_all(name, [])
        if len(values) != 1:
            raise ValueError("Use one " + name + " header.")
        return values[0]
    if single("Upgrade").lower() != "websocket" or "upgrade" not in [part.strip() for part in single("Connection").lower().split(",")]:
        raise ValueError("A WebSocket upgrade is required.")
    if single("Sec-WebSocket-Version") != "13" or single("Sec-WebSocket-Protocol") != PROTOCOL:
        raise ValueError("Unsupported mobile WebSocket protocol.")
    lengths = headers.get_all("Content-Length", [])
    # Some HTTP proxies explicitly forward an empty GET body. Permit that one
    # unambiguous form while rejecting bodies and conflicting framing.
    if headers.get_all("Transfer-Encoding") or lengths and (len(lengths) != 1 or lengths[0].strip() != "0"):
        raise ValueError("A WebSocket upgrade must not have a request body.")
    key = single("Sec-WebSocket-Key")
    try:
        if len(base64.b64decode(key, validate=True)) != 16:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError("Invalid WebSocket key.") from None
    # This digest is the standardized WebSocket upgrade token, not authentication.
    return base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()


class WebSocket:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.closed = False

    def exact(self, size):
        data = bytearray()
        while len(data) < size:
            chunk = self.reader.read(size - len(data))
            if not chunk:
                raise EOFError
            data.extend(chunk)
        return bytes(data)

    def send(self, opcode, data):
        if self.closed:
            return
        size = len(data)
        header = bytes([0x80 | opcode, size]) if size < 126 else bytes([0x80 | opcode, 126]) + struct.pack(">H", size)
        self.writer.write(header + data)
        self.writer.flush()

    def json(self, value):
        self.send(1, json.dumps(value, separators=(",", ":")).encode())

    def close(self, code=1000):
        if not self.closed:
            try:
                self.send(8, struct.pack(">H", code))
            except OSError:
                pass
            self.closed = True

    def receive(self):
        opcode, result, fragments = None, bytearray(), 0
        while True:
            fragments += 1
            if fragments > 4096:
                raise WebSocketError("Too many fragments in one mobile message.", 1009)
            first, second = self.exact(2)
            final, current = bool(first & 0x80), first & 15
            if first & 0x70 or not second & 0x80 or current not in {0, 1, 2, 8, 9, 10}:
                raise WebSocketError("Invalid or unmasked WebSocket frame.")
            size = second & 127
            if size == 126:
                size = struct.unpack(">H", self.exact(2))[0]
                if size < 126:
                    raise WebSocketError("Noncanonical WebSocket frame length.")
            elif size == 127:
                size = struct.unpack(">Q", self.exact(8))[0]
                if size < 65536 or size >= 2 ** 63:
                    raise WebSocketError("Invalid WebSocket frame length.")
            if current >= 8 and (not final or size > 125):
                raise WebSocketError("Invalid WebSocket control frame.")
            if current < 8 and len(result) + size > MAX_MESSAGE:
                raise WebSocketError("Mobile media chunk exceeds 2 MiB.", 1009)
            mask = self.exact(4)
            body = bytes(value ^ mask[index % 4] for index, value in enumerate(self.exact(size)))
            if current == 8:
                if len(body) == 1:
                    raise WebSocketError("Invalid WebSocket close frame.")
                if body:
                    code = struct.unpack(">H", body[:2])[0]
                    if code < 1000 or code >= 5000 or code in {1004, 1005, 1006, 1015} or 1016 <= code < 3000:
                        raise WebSocketError("Invalid WebSocket close code.")
                    try:
                        body[2:].decode("utf-8")
                    except UnicodeError:
                        raise WebSocketError("Invalid close text.", 1007) from None
                return None
            if current == 9:
                self.send(10, body)
                continue
            if current == 10:
                continue
            if current == 0:
                if opcode is None:
                    raise WebSocketError("Unexpected WebSocket continuation.")
            else:
                if opcode is not None:
                    raise WebSocketError("A fragmented message was interrupted.")
                opcode = current
            result.extend(body)
            if opcode == 1 and len(result) > 4096:
                raise WebSocketError("Mobile control message exceeds 4 KiB.", 1009)
            if final:
                if opcode == 1:
                    try:
                        return result.decode("utf-8")
                    except UnicodeError:
                        raise WebSocketError("Invalid WebSocket text.", 1007) from None
                return bytes(result)
