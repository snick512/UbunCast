from email.message import Message
import io
import struct
import unittest

from relay.websocket import MAX_MESSAGE, PROTOCOL, WebSocket, WebSocketError, handshake


def frame(data, opcode=2, final=True, masked=True):
    first = (0x80 if final else 0) | opcode
    mask = b"mask"
    size = len(data)
    second = 0x80 if masked else 0
    header = bytes([first, second | size]) if size < 126 else bytes([first, second | 126]) + struct.pack(">H", size) if size < 65536 else bytes([first, second | 127]) + struct.pack(">Q", size)
    return header + (mask + bytes(value ^ mask[index % 4] for index, value in enumerate(data)) if masked else data)


class WebSocketTests(unittest.TestCase):
    def headers(self):
        headers = Message()
        for key, value in {"Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Version": "13",
                "Sec-WebSocket-Protocol": PROTOCOL, "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ=="}.items():
            headers[key] = value
        return headers

    def test_proxy_can_explicitly_mark_an_upgrade_as_having_no_body(self):
        headers = self.headers()
        headers["Content-Length"] = "0"
        self.assertEqual(handshake(headers), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")

    def test_upgrade_still_rejects_a_body_and_ambiguous_request_framing(self):
        for fields in ((('Content-Length', '1'),), (('Content-Length', '0'), ('Content-Length', '0')),
                       (('Content-Length', '0, 0'),), (('Transfer-Encoding', 'chunked'),),
                       (('Content-Length', '-1'),), (('Content-Length', 'invalid'),)):
            headers = self.headers()
            for key, value in fields:
                headers[key] = value
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                handshake(headers)

    def test_standard_handshake_and_ambiguous_headers(self):
        headers = Message()
        for key, value in {"Upgrade": "websocket", "Connection": "keep-alive, Upgrade", "Sec-WebSocket-Version": "13",
                "Sec-WebSocket-Protocol": PROTOCOL, "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ=="}.items():
            headers[key] = value
        self.assertEqual(handshake(headers), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")
        headers["Sec-WebSocket-Key"] = "another"
        with self.assertRaises(ValueError):
            handshake(headers)

    def test_fragmented_media_interleaved_ping_and_utf8_control(self):
        output = io.BytesIO()
        wire = frame(b"media-", final=False) + frame(b"hello", opcode=9) + frame(b"tail", opcode=0)
        wire += frame('{"event":"ping"}'.encode(), opcode=1) + frame(b"", opcode=8)
        ws = WebSocket(io.BytesIO(wire), output)
        self.assertEqual(ws.receive(), b"media-tail")
        self.assertEqual(output.getvalue(), b"\x8a\x05hello")
        self.assertEqual(ws.receive(), '{"event":"ping"}')
        self.assertIsNone(ws.receive())

    def test_protocol_violations_are_rejected_before_large_allocations(self):
        samples = [frame(b"abc", masked=False), frame(b"abc", opcode=0), frame(b"ping", opcode=9, final=False),
                   frame(b"x" * 126, opcode=9), frame(b"\xff", opcode=1), frame(b"x", opcode=8),
                   b"\x82\xff" + struct.pack(">Q", MAX_MESSAGE + 1),
                   b"\x82\xfe\0\x03", frame(b"a", final=False) + frame(b"b", opcode=2)]
        for wire in samples:
            with self.subTest(wire=wire[:10]), self.assertRaises(WebSocketError):
                WebSocket(io.BytesIO(wire), io.BytesIO()).receive()

    def test_final_server_frames_have_no_client_mask(self):
        output = io.BytesIO()
        ws = WebSocket(io.BytesIO(), output)
        ws.json({"event": "ready"})
        ws.close()
        data = output.getvalue()
        self.assertEqual(data[:2], b"\x81\x11")
        self.assertTrue(data.endswith(b"\x88\x02\x03\xe8"))
