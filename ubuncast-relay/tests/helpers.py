import contextlib
from email.message import Message
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from unittest.mock import patch
from urllib import error
from urllib.parse import unquote, urlsplit

from relay.config import Config
from relay.runtime import Relay
from relay.security import hash_password


PASSWORD = "relay-test-password-2026"


def sockets_available():
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
        return True
    except OSError:
        return False


SOCKETS = sockets_available()


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def until(predicate, timeout=12):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.05)
    raise AssertionError("Timed out waiting for the relay condition.")


@contextlib.contextmanager
def running_relay(s3=None, audio=False):
    with tempfile.TemporaryDirectory() as directory:
        config = Config(directory)
        settings = config.snapshot()
        settings["security"]["password_hash"] = hash_password(PASSWORD)
        settings["ingest"].update(host="127.0.0.1", advertised_host="127.0.0.1", port=port(), idle_timeout=10)
        settings["transcode"].update(mode="audio" if audio else "video", height=180, fps=15,
            video_kbps=250, audio_kbps=64, segment_seconds=1, window_segments=4, retention_seconds=30, preset="ultrafast")
        if s3:
            settings["s3"].update(s3.settings, enabled=True, retention_seconds=30)
        config.save(settings)
        relay = Relay(config)
        try:
            relay.start()
            yield relay
        finally:
            relay.close()


def sender(relay, *, key=None, application=None, audio=False, seconds=8):
    ingest = relay.config.values["ingest"]
    url = f"rtmp://127.0.0.1:{ingest['port']}/{application or ingest['application']}/{key or ingest['stream_key']}"
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-re"]
    if not audio:
        args += ["-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15"]
    args += ["-f", "lavfi", "-i", "sine=frequency=420:sample_rate=48000", "-t", str(seconds)]
    if not audio:
        args += ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-g", "15", "-pix_fmt", "yuv420p"]
    args += ["-c:a", "aac", "-f", "flv", url]
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def finish(process, timeout=15):
    try:
        _, errors = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        _, errors = process.communicate(timeout=3)
        raise AssertionError("Publisher timed out: " + errors.decode())
    return process.returncode, errors.decode()


class FakeS3:
    """Check SigV4 through HTTP, or an in-memory urllib transport in restricted environments."""
    def __init__(self, network=True):
        self.objects, self.metadata, self.operations = {}, {}, []
        self.fail_suffix = None
        self.auth_errors = []
        self.settings = {"endpoint": "", "region": "test-region-1", "bucket": "relay-tests", "prefix": "live",
                         "access_key": "test-access-key", "secret_key": "test-secret-key", "session_token": "",
                         "public_base_url": "", "addressing": "path", "public_read": False,
                         "enabled": True, "delete_expired": True, "retention_seconds": 30}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def respond(self, code, data=b"", headers=None):
                self.send_response(code)
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_PUT(self):
                self.action()

            def do_DELETE(self):
                self.action()

            def do_GET(self):
                path = unquote(urlsplit(self.path).path)
                if path not in outer.objects:
                    return self.respond(404)
                self.respond(200, outer.objects[path], {**outer.metadata[path], "Access-Control-Allow-Origin": "*"})

            def action(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                try:
                    outer.verify(self.command, self.path, self.headers, body)
                except AssertionError as exc:
                    outer.auth_errors.append(str(exc))
                    return self.respond(403, b"<Error><Code>SignatureDoesNotMatch</Code></Error>")
                path = unquote(urlsplit(self.path).path)
                outer.operations.append((self.command, path))
                if outer.fail_suffix and path.endswith(outer.fail_suffix):
                    return self.respond(503, b"<Error><Code>ServiceUnavailable</Code></Error>")
                if self.command == "PUT":
                    outer.objects[path] = body
                    outer.metadata[path] = {key: self.headers[key] for key in ("Content-Type", "Cache-Control") if key in self.headers}
                else:
                    outer.objects.pop(path, None)
                    outer.metadata.pop(path, None)
                self.respond(200)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler) if SOCKETS and network else None
        self.settings["endpoint"] = f"http://127.0.0.1:{self.server.server_port if self.server else 19001}"
        self.settings["public_base_url"] = self.settings["endpoint"] + "/relay-tests"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True) if self.server else None

    def verify(self, method, path, headers, body):
        auth = headers.get("Authorization", "")
        algorithm, values = auth.split(" ", 1)
        assert algorithm == "AWS4-HMAC-SHA256"
        fields = dict(field.strip().split("=", 1) for field in values.split(","))
        credential = fields["Credential"].split("/")
        assert credential[0] == self.settings["access_key"]
        assert credential[2:] == [self.settings["region"], "s3", "aws4_request"]
        names = fields["SignedHeaders"].split(";")
        canonical_headers = "".join(name + ":" + " ".join(headers[name].split()) + "\n" for name in names)
        parsed = urlsplit(path)
        canonical = "\n".join([method, parsed.path, parsed.query, canonical_headers, fields["SignedHeaders"], hashlib.sha256(body).hexdigest()])
        timestamp = headers["X-Amz-Date"]
        assert timestamp[:8] == credential[1]
        scope = "/".join(credential[1:])
        signing = "AWS4-HMAC-SHA256\n" + timestamp + "\n" + scope + "\n" + hashlib.sha256(canonical.encode()).hexdigest()
        key = ("AWS4" + self.settings["secret_key"]).encode()
        for word in credential[1:]:
            key = hmac.digest(key, word.encode(), "sha256")
        expected = hmac.new(key, signing.encode(), "sha256").hexdigest()
        assert hmac.compare_digest(expected, fields["Signature"]), "Signature mismatch"
        assert headers["X-Amz-Content-Sha256"] == hashlib.sha256(body).hexdigest()

    def __enter__(self):
        if self.thread:
            self.thread.start()
        else:
            self.transport_patch = patch("relay.s3.request.build_opener", return_value=self)
            self.transport_patch.start()
        return self

    def __exit__(self, *args):
        if self.thread:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(3)
        else:
            self.transport_patch.stop()

    def open(self, req, timeout=5):
        import io
        headers = Message()
        for name, value in req.header_items():
            headers[name] = value
        body = req.data or b""
        path = urlsplit(req.full_url).path
        query = urlsplit(req.full_url).query
        try:
            self.verify(req.method, path + ("?" + query if query else ""), headers, body)
        except AssertionError as exc:
            self.auth_errors.append(str(exc))
            raise error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b"<Error><Code>SignatureDoesNotMatch</Code></Error>"))
        path = unquote(path)
        self.operations.append((req.method, path))
        if self.fail_suffix and path.endswith(self.fail_suffix):
            raise error.HTTPError(req.full_url, 503, "Unavailable", {}, io.BytesIO(b"<Error><Code>ServiceUnavailable</Code></Error>"))
        if req.method == "PUT":
            self.objects[path] = body
            self.metadata[path] = {key: headers[key] for key in ("Content-Type", "Cache-Control") if key in headers}
        elif req.method == "DELETE":
            self.objects.pop(path, None)
            self.metadata.pop(path, None)
        return io.BytesIO(b"")


class MemorySocket:
    """An in-memory duplex stream with socket-like reads and no network permissions."""
    def __init__(self, data=b""):
        self.data = bytearray(data)
        self.sent = bytearray()
        self.condition = threading.Condition()
        self.closed = False
        self.timeout = 10

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        self.sent.extend(data)

    def recv(self, size):
        with self.condition:
            if not self.data and not self.closed:
                self.condition.wait(self.timeout)
            if not self.data:
                if self.closed:
                    return b""
                raise TimeoutError("Memory publisher timed out.")
            result = bytes(self.data[:size])
            del self.data[:size]
            return result

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()
