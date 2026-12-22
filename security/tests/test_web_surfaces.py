"""Exercise all ZAP fixture routes through real handlers without socket privileges."""

import http.client
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from tools import security_web_fixture as fixture
from tools import security_web_scan as web
from relay.security import Sessions as RelaySessions


class MemorySocket:
    def __init__(self, incoming):
        self.input, self.output = io.BytesIO(incoming), io.BytesIO()

    def settimeout(self, value):
        pass

    def makefile(self, *args, **kwargs):
        return self.input

    def sendall(self, data):
        self.output.write(data)


class WebFixtureRoutes(unittest.TestCase):
    def test_every_seeded_surface_and_role_boundary_uses_real_http_handlers(self):
        servers = {}

        def relay_server(address, relay):
            server = SimpleNamespace(server_address=("127.0.0.1", 18788), server_port=18788,
                relay=relay, sessions=RelaySessions(), mobile_sessions=RelaySessions())
            servers[18788] = (fixture.WebServerHandler, server)
            return server

        def console_server(address, handler):
            server = SimpleNamespace(server_address=("127.0.0.1", 18787), server_port=18787)
            servers[18787] = (handler, server)
            return server

        def memory_fetch(origin, path, *, proxy=None, body=None, cookie=None, expected=200):
            parsed = web.local_origin(origin)
            handler, server = servers[parsed.port]
            raw = json.dumps(body).encode() if body is not None else b""
            fields = {"Host": parsed.netloc, "Connection": "close"}
            if body is not None:
                fields.update({"Origin": origin, "Content-Type": "application/json", "Content-Length": str(len(raw))})
            if cookie:
                fields["Cookie"] = cookie
            method = "POST" if body is not None else "GET"
            head = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{key}: {value}\r\n" for key, value in fields.items()) + "\r\n"
            socket = MemorySocket(head.encode() + raw)
            handler(socket, ("127.0.0.1", 12345), server)
            reply = http.client.HTTPResponse(MemorySocket(socket.output.getvalue()))
            reply.begin()
            self.assertEqual(reply.status, expected, (parsed.port, path, "unexpected HTTP status"))
            return reply.getheader("Set-Cookie", "").split(";", 1)[0], reply.read()

        with patch.object(fixture, "WebServer", side_effect=relay_server), patch.object(
                fixture, "ConsoleServer", side_effect=console_server), patch.object(
                fixture, "start_server", side_effect=lambda stack, server: f"http://127.0.0.1:{server.server_port}"), patch.object(
                web, "fetch", side_effect=memory_fetch):
            with fixture.surfaces() as sites:
                coverage = web.exercise(sites)
        self.assertEqual({item["surface"] for item in coverage}, {"relay-admin", "relay-mobile", "desktop-console"})
        self.assertTrue(all(item["authenticated_routes"] for item in coverage))


if __name__ == "__main__":
    unittest.main()
