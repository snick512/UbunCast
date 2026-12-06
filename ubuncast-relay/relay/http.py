"""Administrator dashboard and optional local public viewer / HLS origin."""

from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit
import zipfile

from .config import validate
from .delivery import bucket_settings, viewer_cors
from .s3 import S3
from .security import Sessions, hash_password, verify_password


ROOT = Path(__file__).parent
VIEWER_FILES = {"index.html", "viewer.css", "viewer.js", "videojs-loader.js", "README.txt"}
TYPES = {".m3u8": "application/vnd.apple.mpegurl", ".m4s": "video/iso.segment", ".mp4": "video/mp4",
         ".js": "text/javascript; charset=utf-8", ".json": "application/json", ".css": "text/css; charset=utf-8"}


def viewer_archive(relay):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(VIEWER_FILES):
            archive.write(ROOT / "viewer" / name, name)
        vendor = ROOT / "viewer" / "vendor"
        if vendor.exists():
            for name in ("video.min.js", "video-js.min.css", "LICENSE.txt"):
                if (vendor / name).is_file():
                    archive.write(vendor / name, "vendor/" + name)
        archive.writestr("viewer-config.json", json.dumps(relay.viewer_config(absolute=True), indent=2) + "\n")
    return output.getvalue()


class WebServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = True
    request_queue_size = 32

    def __init__(self, address, relay):
        self.relay, self.sessions = relay, Sessions()
        self.slots = threading.BoundedSemaphore(48)
        self.visits, self.visit_lock = {}, threading.RLock()
        super().__init__(address, Handler)

    def verify_request(self, request, address):
        return self.slots.acquire(blocking=False)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    server_version = "UbunCastRelay"

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    @property
    def relay(self):
        return self.server.relay

    def log_message(self, *args):
        pass  # Request paths and headers may contain private data.

    def allowed_host(self):
        host = self.headers.get("Host", "").lower()
        config = self.relay.config.values["server"]
        port = self.server.server_address[1]
        allowed = {urlsplit(config["public_url"]).netloc.lower(), f"127.0.0.1:{port}", f"localhost:{port}",
                   f"{config['host']}:{port}"}
        return host in allowed

    def origin_ok(self, public=False):
        origin = self.headers.get("Origin", "")
        config = self.relay.config.values["server"]
        allowed = {config["public_url"].rstrip("/"), "http://" + self.headers.get("Host", "")}
        if public and config["viewer_origin"]:
            allowed.add(config["viewer_origin"].rstrip("/"))
        return origin in allowed

    def token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            return cookie["relay_session"].value if "relay_session" in cookie else ""
        except Exception:
            return ""

    def auth(self, mutation=False):
        csrf = self.server.sessions.get(self.token())
        if not csrf:
            raise PermissionError("Sign in to the administrator dashboard.")
        if mutation and (not self.origin_ok() or not secrets.compare_digest(csrf, self.headers.get("X-CSRF-Token", ""))):
            raise PermissionError("This action needs a valid dashboard session and origin.")
        return csrf

    def body(self):
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            raise ValueError("Send JSON with Content-Type: application/json.")
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 65536:
            raise ValueError("The request must contain 1–65,536 bytes of JSON.")
        data = json.loads(self.rfile.read(length))
        if not isinstance(data, dict):
            raise ValueError("The request must be a JSON object.")
        return data

    def reply(self, code, body=b"", content_type="application/json", extra=None, public=False, cache="no-store"):
        if isinstance(body, dict):
            body = json.dumps(body, separators=(",", ":")).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if content_type.startswith("text/html"):
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' https://vjs.zencdn.net; style-src 'self' 'unsafe-inline' https://vjs.zencdn.net; img-src 'self' data:; font-src 'self' data: https://vjs.zencdn.net; connect-src 'self' https: http:; media-src 'self' https: http: blob:; worker-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'self'")
        if public:
            origin = self.headers.get("Origin", "")
            if origin and self.origin_ok(public=True):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Range, Accept-Ranges")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def file(self, path, public=False, cache="no-store"):
        if not path.is_file() or path.is_symlink():
            return self.reply(404, {"error": "File is not available yet."}, public=public)
        data = path.read_bytes()
        headers = {"Accept-Ranges": "bytes"}
        code = 200
        if range_header := self.headers.get("Range"):
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
            if not match or not any(match.groups()):
                return self.reply(416, b"", extra={"Content-Range": f"bytes */{len(data)}"}, public=public)
            start = int(match[1]) if match[1] else max(0, len(data) - int(match[2]))
            end = min(int(match[2]), len(data) - 1) if match[1] and match[2] else len(data) - 1
            if start > end or start >= len(data):
                return self.reply(416, b"", extra={"Content-Range": f"bytes */{len(data)}"}, public=public)
            headers["Content-Range"] = f"bytes {start}-{end}/{len(data)}"
            data, code = data[start:end + 1], 206
        return self.reply(code, data, TYPES.get(path.suffix, mimetypes.guess_type(path)[0] or "application/octet-stream"), headers, public, cache)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.allowed_host():
            return self.reply(403, {"error": "Unrecognized host. Configure the public relay URL."})
        url = urlsplit(self.path)
        path = unquote(url.path)
        try:
            if path == "/":
                return self.file(ROOT / "web" / "index.html")
            if path == "/health":
                return self.reply(200, {"ok": True})
            if path in {"/assets/dashboard.css", "/assets/dashboard.js"}:
                return self.file(ROOT / "web" / path.rsplit("/", 1)[1])
            if path in {"/watch", "/watch/"}:
                if path == "/watch":
                    return self.reply(302, b"", extra={"Location": "/watch/"})
                return self.file(ROOT / "viewer" / "index.html")
            if path == "/watch/viewer-config.json":
                return self.reply(200, self.relay.viewer_config())
            if path.startswith("/watch/"):
                name = path[len("/watch/"):]
                if name in VIEWER_FILES or name in {"vendor/video.min.js", "vendor/video-js.min.css", "vendor/LICENSE.txt"}:
                    return self.file(ROOT / "viewer" / name)
            if path.startswith("/media/"):
                name = path[len("/media/"):]
                if re.fullmatch(r"(?:live\.(?:m3u8|json)|[a-f0-9]{32}/(?:stream\.m3u8|init\.mp4|segment_[0-9]+\.m4s))", name):
                    return self.file(self.relay.media / name, public=True,
                                     cache="no-store" if name.endswith((".m3u8", ".json")) else "public, max-age=31536000, immutable")
            if path == "/api/session":
                csrf = self.server.sessions.get(self.token())
                return self.reply(200, {"authenticated": bool(csrf), "csrf": csrf})
            if path.startswith("/api/"):
                self.auth()
                if path == "/api/settings":
                    return self.reply(200, self.relay.config.public())
                if path == "/api/state":
                    return self.reply(200, self.relay.state(parse_qs(url.query).get("q", [""])[0]))
                if path == "/api/viewer/export":
                    return self.reply(200, viewer_archive(self.relay), "application/zip",
                                      {"Content-Disposition": 'attachment; filename="ubuncast-relay-viewer.zip"'})
                if path == "/api/bucket/templates":
                    settings = self.relay.config.values
                    bucket = settings["s3"]
                    origin = settings["server"]["viewer_origin"] or "https://watch.example.com"
                    return self.reply(200, {"cors": viewer_cors(origin),
                        "public_read_policy": {"Version": "2012-10-17", "Statement": [{"Sid": "RelayPublicPlayback",
                            "Effect": "Allow", "Principal": "*", "Action": ["s3:GetObject"],
                            "Resource": [f"arn:aws:s3:::{bucket['bucket']}/{bucket['prefix']}/*"]}]}})
                if path == "/api/r2/cors-template":
                    origin = self.relay.config.values["server"]["viewer_origin"]
                    if not origin:
                        raise ValueError("Set and save Public viewer origin before downloading the R2 CORS policy.")
                    return self.reply(200, json.dumps(viewer_cors(origin), indent=2), extra={
                        "Content-Disposition": 'attachment; filename="ubuncast-relay-r2-cors.json"'})
            return self.reply(404, {"error": "Not found."})
        except PermissionError as exc:
            return self.reply(401, {"error": str(exc)})
        except (OSError, ValueError, RuntimeError) as exc:
            return self.reply(400, {"error": self.relay.config.redact(exc)})

    def do_OPTIONS(self):
        if not self.allowed_host() or not self.origin_ok(public=True):
            return self.reply(403, {"error": "Origin not allowed."})
        self.reply(204, b"", public=True, extra={"Access-Control-Allow-Methods": "GET, HEAD, POST, OPTIONS",
                   "Access-Control-Allow-Headers": "Content-Type, Range", "Access-Control-Max-Age": "300"})

    def do_POST(self):
        if not self.allowed_host():
            return self.reply(403, {"error": "Unrecognized host."})
        path = urlsplit(self.path).path
        try:
            data = self.body()
            if path == "/api/login":
                if not self.origin_ok():
                    raise PermissionError("Sign in from the dashboard origin.")
                token, csrf = self.server.sessions.login(data.get("password"), self.relay.config.values["security"]["password_hash"], self.client_address[0])
                secure = "; Secure" if self.relay.config.values["server"]["public_url"].startswith("https:") else ""
                return self.reply(200, {"csrf": csrf}, extra={"Set-Cookie": f"relay_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800{secure}"})
            if path == "/api/visit":
                if not self.origin_ok(public=True) or not self.relay.config.values["viewer"]["analytics"]:
                    raise PermissionError("Viewer statistics are disabled or the origin is not allowed.")
                with self.server.visit_lock:
                    now = time.monotonic()
                    self.server.visits = {k: v for k, v in self.server.visits.items() if v[1] > now - 60}
                    address = self.client_address[0]
                    count = self.server.visits.get(address, (0, now))[0]
                    if count >= 60 or len(self.server.visits) > 2048:
                        return self.reply(429, {"error": "Please try again later."}, public=True)
                    self.server.visits[address] = (count + 1, now)
                self.relay.store.visit(data.get("event"))
                return self.reply(200, {"ok": True}, public=True)
            self.auth(mutation=True)
            if path == "/api/logout":
                with self.server.sessions.lock:
                    self.server.sessions.items.pop(self.token(), None)
                return self.reply(200, {"ok": True}, extra={"Set-Cookie": "relay_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"})
            if path == "/api/settings":
                self.relay.update(self.relay.config.patched(data.get("settings", {})))
            elif path == "/api/receiver/start":
                self.relay.start_receiver()
            elif path == "/api/receiver/stop":
                self.relay.stop_receiver()
            elif path == "/api/stream/disconnect":
                self.relay.stop_receiver()
                self.relay.start_receiver()
            elif path == "/api/key/reveal":
                ingest = self.relay.config.values["ingest"]
                return self.reply(200, {"server": f"rtmp://{ingest['advertised_host']}:{ingest['port']}/{ingest['application']}", "stream_key": ingest["stream_key"]})
            elif path == "/api/key/rotate":
                settings = self.relay.config.snapshot()
                settings["ingest"]["stream_key"] = secrets.token_urlsafe(32)
                self.relay.update(settings)
            elif path == "/api/password":
                settings = self.relay.config.snapshot()
                if not verify_password(data.get("current"), settings["security"]["password_hash"]):
                    raise ValueError("The current administrator password is incorrect.")
                settings["security"]["password_hash"] = hash_password(data.get("password"))
                self.relay.config.save(settings)
                self.server.sessions.revoke()
            elif path in {"/api/s3/clear-credentials", "/api/r2/clear-credentials"}:
                settings = self.relay.config.snapshot()
                if "/r2/" in path:
                    settings["r2"].update(enabled=False, access_key_id="", secret_access_key="")
                else:
                    settings["s3"].update(enabled=False, access_key="", secret_key="", session_token="")
                self.relay.update(settings)
            elif path in {"/api/s3/test", "/api/s3/cors", "/api/r2/test", "/api/r2/cors"}:
                provider = "r2" if "/r2/" in path else "s3"
                settings = self.relay.config.snapshot()
                # Test the saved profile without changing the selected live provider.
                settings["s3"]["enabled"] = provider == "s3"
                settings["r2"]["enabled"] = provider == "r2"
                settings = validate(settings)
                client = S3(bucket_settings(settings, provider))
                if path.endswith("test"):
                    client.test()
                else:
                    if data.get("replace_existing") is not True or not settings["server"]["viewer_origin"]:
                        raise ValueError("Set the viewer origin and confirm replacement of the bucket's existing CORS policy.")
                    client.cors(settings["server"]["viewer_origin"].rstrip("/"))
                label = "Cloudflare R2" if provider == "r2" else "S3"
                return self.reply(200, {"ok": True, "message": f"{label} write/delete succeeded." if path.endswith("test") else f"{label} bucket CORS policy replaced."})
            elif path == "/api/database/migrate":
                if self.relay.receiver or self.relay.job:
                    raise ValueError("Pause the receiver before migrating the database.")
                settings = self.relay.config.snapshot()
                settings["database"]["engine"] = "mysql"
                settings = validate(settings)
                with self.relay.sync_lock:
                    self.relay.store.migrate(settings["database"], lambda: self.relay.config.save(settings))
                self.relay.event("All relay tables migrated to MySQL / MariaDB. SQLite backup retained.")
            else:
                return self.reply(404, {"error": "Unknown action."})
            return self.reply(200, {"ok": True})
        except PermissionError as exc:
            return self.reply(403, {"error": str(exc)})
        except (ValueError, OSError, RuntimeError, TypeError) as exc:
            return self.reply(400, {"error": self.relay.config.redact(exc)})
        except Exception as exc:
            self.relay.event("Dashboard action failed: " + self.relay.config.redact(exc), "error")
            return self.reply(500, {"error": "The action failed. Check Activity for details."})
