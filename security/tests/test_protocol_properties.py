"""Generated parser and session checks: bounded synthetic inputs, no listeners."""

from email.message import Message
import io
import json
import struct
import unittest
from unittest.mock import patch

from hypothesis import given, settings, strategies as st
from hypothesis.stateful import Bundle, RuleBasedStateMachine, invariant, rule

from ubuncast import http_security as desktop_json
from ubuncast.security import Sessions, hash_password
from relay import http_security as relay_json
from relay.rtmp import amf, decode_amf
from relay.websocket import MAX_MESSAGE, WebSocket, WebSocketError


settings.register_profile("ubuncast-security", max_examples=150, deadline=None,
                          derandomize=True, database=None)
settings.load_profile("ubuncast-security")

TEXT = st.text(st.characters(blacklist_categories=("Cs",)), max_size=24)
SCALAR = st.none() | st.booleans() | st.integers(-1000000, 1000000) | st.floats(
    allow_nan=False, allow_infinity=False, width=32) | TEXT
JSON_VALUE = SCALAR
AMF_VALUE = SCALAR
for _ in range(3):
    JSON_VALUE = SCALAR | st.lists(JSON_VALUE, max_size=2) | st.dictionaries(TEXT, JSON_VALUE, max_size=2)
    AMF_VALUE = SCALAR | st.dictionaries(TEXT, AMF_VALUE, max_size=2)
JSON_OBJECT = st.dictionaries(TEXT, JSON_VALUE, max_size=3)


def headers(raw):
    result = Message()
    result["Content-Type"] = "application/json"
    result["Content-Length"] = str(len(raw))
    return result


def frame(data, mask, opcode=2, final=True):
    size = len(data)
    head = bytes([(0x80 if final else 0) | opcode])
    head += bytes([0x80 | size]) if size < 126 else b"\xfe" + struct.pack(">H", size)
    return head + mask + bytes(byte ^ mask[i % 4] for i, byte in enumerate(data))


class JSONProperties(unittest.TestCase):
    @given(JSON_OBJECT)
    def test_valid_objects_round_trip_through_both_interfaces(self, value):
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        for parser in (desktop_json, relay_json):
            self.assertEqual(parser.read_json(headers(raw), io.BytesIO(raw), 65536), value)

    @given(key=TEXT, first=SCALAR, second=SCALAR)
    def test_duplicate_members_are_rejected_for_every_key(self, key, first, second):
        raw = ("{" + json.dumps(key) + ":" + json.dumps(first) + "," + json.dumps(key)
               + ":" + json.dumps(second) + "}").encode()
        for parser in (desktop_json, relay_json):
            with self.assertRaises(parser.RequestError):
                parser.read_json(headers(raw), io.BytesIO(raw), 65536)

    @given(st.binary(max_size=2048))
    def test_arbitrary_bodies_fail_with_a_controlled_error_or_return_an_object(self, raw):
        outcomes = []
        for parser in (desktop_json, relay_json):
            try:
                result = parser.read_json(headers(raw), io.BytesIO(raw), 2048)
            except parser.RequestError as error:
                self.assertIn(error.status, (400, 413, 415))
                outcomes.append(("error", error.status))
            else:
                self.assertIsInstance(result, dict)
                outcomes.append(("object", result))
        self.assertEqual(outcomes[0], outcomes[1])

    @given(st.integers(min_value=0, max_value=2 ** 32))
    def test_duplicate_lengths_are_always_rejected_before_reading(self, extra):
        raw = b"{}"
        for parser in (desktop_json, relay_json):
            fields, body = headers(raw), io.BytesIO(raw)
            fields["Content-Length"] = str(extra)
            with self.assertRaises(parser.RequestError):
                parser.read_json(fields, body, 65536)
            self.assertEqual(body.tell(), 0)


class WebSocketProperties(unittest.TestCase):
    @given(payload=st.binary(max_size=2048), mask=st.binary(min_size=4, max_size=4),
           split=st.integers(0, 2048), ping=st.binary(max_size=125))
    def test_fragmented_binary_messages_survive_masks_and_interleaved_pings(self, payload, mask, split, ping):
        boundary = min(split, len(payload))
        wire = frame(payload[:boundary], mask, final=False) + frame(ping, mask, opcode=9)
        wire += frame(payload[boundary:], mask, opcode=0)
        replies = io.BytesIO()
        websocket = WebSocket(io.BytesIO(wire), replies)
        self.assertEqual(websocket.receive(), payload)
        self.assertEqual(replies.getvalue(), bytes([0x8a, len(ping)]) + ping)

    @given(st.binary(max_size=2048))
    def test_arbitrary_frames_have_only_documented_outcomes(self, wire):
        try:
            result = WebSocket(io.BytesIO(wire), io.BytesIO()).receive()
        except (WebSocketError, EOFError):
            return
        self.assertTrue(result is None or isinstance(result, (bytes, str)))

    @given(st.integers(MAX_MESSAGE + 1, 2 ** 63 - 1))
    def test_oversized_advertised_payloads_are_rejected_without_reading_a_body(self, size):
        wire = io.BytesIO(b"\x82\xff" + struct.pack(">Q", size))
        with self.assertRaises(WebSocketError) as raised:
            WebSocket(wire, io.BytesIO()).receive()
        self.assertEqual(raised.exception.code, 1009)
        self.assertEqual(wire.tell(), 10)


class RTMPProperties(unittest.TestCase):
    @given(st.lists(AMF_VALUE, max_size=4))
    def test_supported_command_values_round_trip(self, values):
        self.assertEqual(decode_amf(b"".join(amf(value) for value in values)), values)

    @given(st.binary(max_size=2048))
    def test_arbitrary_amf_commands_are_bounded_or_rejected(self, wire):
        try:
            values = decode_amf(wire)
        except ValueError:
            return
        self.assertIsInstance(values, list)
        self.assertLessEqual(len(values), 256)


PASSWORD = "generated-session-test-password"
PASSWORD_HASH = hash_password(PASSWORD)


class SessionModel(RuleBasedStateMachine):
    """Compare real session login/logout/expiry against an independent model."""

    tokens = Bundle("tokens")

    def __init__(self):
        super().__init__()
        self.sessions = Sessions(PASSWORD_HASH, 1)
        self.clock = 1000
        self.expected = {}

    @rule(target=tokens)
    def login(self):
        with patch("ubuncast.security.time.monotonic", return_value=self.clock):
            token, csrf = self.sessions.login(PASSWORD, "127.0.0.1")
        self.expected[token] = (csrf, self.clock + 3600)
        return token

    @rule(token=tokens)
    def logout_only_this_session(self, token):
        self.sessions.logout(token)
        self.expected[token] = (None, 0)

    @rule(seconds=st.integers(0, 7200))
    def advance_clock(self, seconds):
        self.clock += seconds

    @invariant()
    def sessions_match_the_model(self):
        with patch("ubuncast.security.time.monotonic", return_value=self.clock):
            for token, (csrf, expiry) in self.expected.items():
                self.assert_session(token, csrf if self.clock < expiry else None)

    def assert_session(self, token, expected):
        actual = self.sessions.get(token)
        assert actual == expected, "Session ownership, logout or expiry disagreed with the model."


SessionProperties = SessionModel.TestCase
SessionProperties.settings = settings(max_examples=20, stateful_step_count=15, deadline=None,
                                      derandomize=True, database=None)


if __name__ == "__main__":
    unittest.main()
