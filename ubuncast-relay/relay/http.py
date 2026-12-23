"""Administrator dashboard and optional local public viewer / HLS origin."""

from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import stat
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit
import zipfile

from .config import validate
from .delivery import bucket_settings, viewer_cors
from .s3 import S3, media_cache_control
from .security import Sessions, hash_password, verify_password
from .http_security import RequestError, read_json
from . import mobile_http, desktop_recording


ROOT = Path(__file__).parent
VIEWER_FILES = {"index.html", "viewer.css", "viewer.js", "videojs-loader.js", "README.txt"}
TYPES = {".m3u8": "application/vnd.apple.mpegurl", ".m4s": "video/iso.segment", ".mp4": "video/mp4", ".vtt": "text/vtt; charset=utf-8",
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
        self.mobile_sessions = Sessions()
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
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    @property
    def relay(self):
        return self.server.relay

    def log_message(self, *args):
        pass  # Request paths and headers may contain private data.

    def allowed_host(self):
        if len(self.headers.get_all("Host", [])) != 1:
            return False
        host = self.headers.get("Host", "").lower()
        config = self.relay.config.values["server"]
        port = self.server.server_address[1]
        allowed = {urlsplit(config["public_url"]).netloc.lower(), f"127.0.0.1:{port}", f"localhost:{port}",
                   f"{config['host']}:{port}"}
        return host in allowed

    def origin_ok(self, public=False):
        if len(self.headers.get_all("Origin", [])) != 1 or self.headers.get("Sec-Fetch-Site") == "cross-site" and not public:
            return False
        origin = self.headers.get("Origin", "")
        config = self.relay.config.values["server"]
        host = self.headers.get("Host", "").lower()
        allowed = {config["public_url"].rstrip("/")}
        # Do not infer a cleartext origin for the configured HTTPS public host.
        # Allow direct loopback administration (including the local HTTP default).
        port = self.server.server_address[1]
        if host in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            allowed.add("http://" + host)
        elif urlsplit(config["public_url"]).scheme == "http" and host == f"{config['host']}:{port}":
            allowed.add("http://" + host)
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
        provided = self.headers.get("X-CSRF-Token", "")
        if mutation and (not self.origin_ok() or len(self.headers.get_all("X-CSRF-Token", [])) != 1
                         or not provided.isascii() or not secrets.compare_digest(csrf, provided)):
            raise PermissionError("This action needs a valid dashboard session and origin.")
        return csrf

    def body(self):
        return read_json(self.headers, self.rfile, 65536)

    def reply(self, code, body=b"", content_type="application/json", extra=None, public=False, cache="no-store", *, length=None):
        if isinstance(body, dict):
            body = json.dumps(body, separators=(",", ":")).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body) if length is None else length))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        broadcaster = urlsplit(self.path).path.startswith("/broadcast/")
        self.send_header("Permissions-Policy", "camera=(self), microphone=(self), screen-wake-lock=(self), geolocation=()" if broadcaster else "camera=(), microphone=(), geolocation=()")
        if content_type.startswith("text/html"):
            if broadcaster:
                public = urlsplit(self.relay.config.values["server"]["public_url"])
                websocket_origin = ("wss://" if public.scheme == "https" else "ws://") + public.netloc
                policy = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' " + websocket_origin + "; media-src 'self' blob:; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
                self.send_header("X-Frame-Options", "DENY")
            elif urlsplit(self.path).path.startswith("/watch/"):
                policy = "default-src 'self'; script-src 'self' https://vjs.zencdn.net; style-src 'self' 'unsafe-inline' https://vjs.zencdn.net; img-src 'self' data:; font-src 'self' data: https://vjs.zencdn.net; connect-src 'self' https: http:; media-src 'self' https: http: blob:; worker-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"
                self.send_header("X-Frame-Options", "SAMEORIGIN")
            else:
                policy = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
                self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", policy)
        if public:
            origin = self.headers.get("Origin", "")
            self.send_header("Vary", "Origin")
            if origin and self.origin_ok(public=True):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Range, Accept-Ranges")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def open_public_file(self, path):
        """Open regular files below a known root, without following any symlinks.

        Walk using directory descriptors so replacing a checked parent with a
        symlink cannot redirect the final open. Linux is the supported host.
        """
        for root in (ROOT, self.relay.media, self.relay.recordings.directory):
            try:
                parts = path.relative_to(root).parts
            except ValueError:
                continue
            if not parts or any(part in {".", ".."} for part in parts):
                break
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            directory = os.open(root, flags)
            try:
                for part in parts[:-1]:
                    child = os.open(part, flags, dir_fd=directory)
                    os.close(directory)
                    directory = child
                descriptor = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                    os.close(descriptor)
                    raise FileNotFoundError("Not a regular public file.")
                return os.fdopen(descriptor, "rb")
            finally:
                os.close(directory)
        raise FileNotFoundError("Not a public file.")

    def file(self, path, public=False, cache="no-store", attachment=False):
        try:
            handle = self.open_public_file(path)
        except OSError:
            return self.reply(404, {"error": "File is not available yet."}, public=public)
        with handle:
            size = os.fstat(handle.fileno()).st_size
            start, end, code = 0, size - 1, 200
            headers = {"Accept-Ranges": "bytes"}
            if attachment:
                headers["Content-Disposition"] = 'attachment; filename="' + path.name + '"'
            ranges = self.headers.get_all("Range", [])
            if ranges:
                match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", ranges[0]) if len(ranges) == 1 else None
                if not match or not any(match.groups()) or not match[1] and int(match[2]) == 0:
                    return self.reply(416, b"", extra={"Content-Range": f"bytes */{size}"}, public=public)
                start = int(match[1]) if match[1] else max(0, size - int(match[2]))
                end = min(int(match[2]), size - 1) if match[1] and match[2] else size - 1
                if start > end or start >= size:
                    return self.reply(416, b"", extra={"Content-Range": f"bytes */{size}"}, public=public)
                headers["Content-Range"], code = f"bytes {start}-{end}/{size}", 206
            length = max(0, end - start + 1)
            self.reply(code, b"", TYPES.get(path.suffix, mimetypes.guess_type(path)[0] or "application/octet-stream"),
                       headers, public, cache, length=length)
            if self.command != "HEAD":
                handle.seek(start)
                remaining = length
                try:
                    while remaining:
                        chunk = handle.read(min(65536, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                except OSError:
                    self.close_connection = True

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
            if path == "/broadcast":
                return self.reply(302, b"", extra={"Location": "/broadcast/"})
            if path in {"/broadcast/", "/broadcast/index.html", "/broadcast/broadcast.css", "/broadcast/broadcast.js"}:
                return self.file(ROOT / "broadcaster" / ("index.html" if path.endswith("/") else path.rsplit("/", 1)[1]))
            if path.startswith("/api/mobile/"):
                return mobile_http.get(self, path)
            if path.startswith("/api/desktop-recording/"):
                return desktop_recording.get(self, path)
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
                if re.fullmatch(r"(?:live\.(?:m3u8|json)|[a-f0-9]{32}/(?:(?:master|stream|captions)\.m3u8|init\.mp4|segment_[0-9]+\.(?:m4s|vtt)))", name):
                    return self.file(self.relay.media / name, public=True,
                                     cache="no-store" if name.endswith((".m3u8", ".json")) else media_cache_control(self.relay.config.values["transcode"]["retention_seconds"]))
            if path == "/api/session":
                csrf = self.server.sessions.get(self.token())
                return self.reply(200, {"authenticated": bool(csrf), "csrf": csrf})
            if path.startswith("/api/"):
                self.auth()
                if path == "/api/settings":
                    return self.reply(200, self.relay.config.public())
                if path == "/api/state":
                    return self.reply(200, self.relay.state(parse_qs(url.query).get("q", [""])[0]))
                if path == "/api/recordings":
                    return self.reply(200, self.relay.recordings.state(parse_qs(url.query).get("q", [""])[0]))
                recording = re.fullmatch(r"/api/recordings/([a-f0-9]{32})/download(?:/(part_[0-9]{6}\.mp4))?", path)
                if recording:
                    return self.file(self.relay.recordings.download(recording[1], recording[2]), attachment=True)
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
            if path.startswith("/api/mobile/"):
                return mobile_http.post(self, path, data)
            if path == "/api/login":
                if not self.origin_ok():
                    raise PermissionError("Sign in from the dashboard origin.")
                token, csrf = self.server.sessions.login(data.get("password"), lambda: self.relay.config.values["security"]["password_hash"], self.client_address[0])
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
                changes = data.get("settings", {})
                if not isinstance(changes, dict) or not isinstance(changes.get("mobile", {}), dict):
                    raise ValueError("Use a settings object with a mobile settings object.")
                if data.get("mobile_password"):
                    changes.setdefault("mobile", {})["password_hash"] = hash_password(data["mobile_password"])
                self.relay.update(self.relay.config.patched(changes))
                self.server.mobile_sessions.revoke()
            elif path == "/api/receiver/start":
                self.relay.start_receiver()
            elif path == "/api/receiver/stop":
                self.relay.stop_receiver()
            elif path == "/api/stream/disconnect":
                self.relay.stop_receiver()
                self.relay.start_receiver()
            elif path == "/api/mobile-admin/settings":
                changes = data.get("settings", {})
                if not isinstance(changes, dict):
                    raise ValueError("Use a mobile settings object.")
                if data.get("password"):
                    changes["password_hash"] = hash_password(data["password"])
                with self.relay.sync_lock:
                    candidate = self.relay.config.patched({"mobile": changes})
                    self.relay.config.save(candidate)
                    self.server.mobile_sessions.revoke()
                    self.relay.drop_input("mobile")
                self.relay.event("Mobile publishing settings saved; existing mobile sessions revoked.")
            elif path in {"/api/desktop-recording-admin/enable", "/api/desktop-recording-admin/disable"}:
                with self.relay.sync_lock:
                    settings = self.relay.config.snapshot()
                    key = secrets.token_urlsafe(32) if path.endswith("/enable") else ""
                    settings["mobile"]["desktop_recording_key"] = key
                    self.relay.config.save(settings)
                    desktop_recording.revoke(self.relay)
                return self.reply(200, {"key": key})
            elif path == "/api/mobile-admin/disconnect":
                self.relay.drop_input("mobile")
            elif path in {"/api/mobile-admin/reveal", "/api/mobile-admin/rotate"}:
                if path.endswith("rotate"):
                    settings = self.relay.config.snapshot()
                    settings["mobile"]["stream_key"] = secrets.token_urlsafe(32)
                    self.relay.config.save(settings)
                    self.relay.drop_input("mobile")
                else:
                    ingest = self.relay.config.values["ingest"]
                    mobile = self.relay.config.values["mobile"]
                    return self.reply(200, {"server": f"rtmp://{ingest['advertised_host']}:{ingest['port']}/{mobile['application']}", "stream_key": mobile["stream_key"]})
            elif path == "/api/recording/start":
                self.relay.recordings.start()
            elif path == "/api/recording/stop":
                self.relay.recordings.stop()
            elif path == "/api/recordings/combine":
                self.relay.recordings.retry(data.get("id"))
            elif path == "/api/recordings/delete":
                self.relay.recordings.remove(data.get("id"))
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
            elif path == "/api/s3/clear-credentials":
                settings = self.relay.config.snapshot()
                settings["s3"].update(enabled=False, access_key="", secret_key="", session_token="")
                self.relay.update(settings)
            elif path in {"/api/s3/test", "/api/s3/cors"}:
                settings = self.relay.config.snapshot()
                # Test the saved profile without changing the selected live provider.
                settings["s3"]["enabled"] = True
                settings = validate(settings)
                client = S3(bucket_settings(settings, "s3"))
                if path.endswith("test"):
                    client.test()
                else:
                    if data.get("replace_existing") is not True or not settings["server"]["viewer_origin"]:
                        raise ValueError("Set the viewer origin and confirm replacement of the bucket's existing CORS policy.")
                    client.cors(settings["server"]["viewer_origin"].rstrip("/"))
                return self.reply(200, {"ok": True, "message": "S3 write/delete succeeded." if path.endswith("test") else "S3 bucket CORS policy replaced."})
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
        except RequestError as exc:
            return self.reply(exc.status, {"error": str(exc)})
        except PermissionError as exc:
            return self.reply(403, {"error": str(exc)})
        except (ValueError, OSError, RuntimeError, TypeError) as exc:
            return self.reply(400, {"error": self.relay.config.redact(exc)})
        except Exception as exc:
            self.relay.event("Dashboard action failed: " + self.relay.config.redact(exc), "error")
            return self.reply(500, {"error": "The action failed. Check Activity for details."})
