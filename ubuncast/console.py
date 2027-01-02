"""A single-port, authenticated LAN remote. No PHP or external web framework needed."""

from __future__ import annotations

from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import ipaddress
import json
from pathlib import Path
import socket
import struct
import threading
from urllib.parse import urlsplit

from .security import Sessions
from .http_security import RequestError, read_json


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 16

    def __init__(self, *args, **kwargs):
        self.slots = threading.BoundedSemaphore(16)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(5)
        return sock, address


class Console:
    def __init__(self, controller):
        self.controller, self.server, self.thread, self.options = controller, None, None, None
        self.addresses = []

    def configure(self, config):
        options = {**config["console"], "module": config["modules"]["console"]}
        if options == self.options:
            return
        self.stop()
        self.options = options
        if not options["enabled"] or not options["module"]:
            return
        if options["host"] == "0.0.0.0" and not options["password_hash"]:
            raise ValueError("Set a password before allowing LAN access.")
        try:
            self.server = ConsoleServer((options["host"], options["port"]), Handler)
            self.server.controller = self.controller
            self.server.sessions = Sessions(options["password_hash"], options["session_hours"])
            self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True, name="mobile-console")
            self.thread.start()
            self.addresses = self._addresses() if options["host"] == "0.0.0.0" else []
        except OSError as exc:
            self.options = None
            raise ValueError(f"Cannot start web console on port {options['port']}: {exc}") from exc

    def urls(self):
        if not self.server:
            return []
        port = self.server.server_address[1]
        urls = [f"http://127.0.0.1:{port}"]
        urls.extend(f"http://{address}:{port}" for address in self.addresses)
        return list(dict.fromkeys(urls))

    @staticmethod
    def _addresses():
        # Read interface addresses locally; no internet probe or DNS lookup.
        addresses = []
        try:
            import fcntl
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                for _, interface in socket.if_nameindex():
                    try:
                        result = fcntl.ioctl(probe.fileno(), 0x8915, struct.pack("256s", interface.encode()[:15]))
                        address = socket.inet_ntoa(result[20:24])
                        if not ipaddress.ip_address(address).is_loopback:
                            addresses.append(address)
                    except OSError:
                        continue
        except (ImportError, OSError):
            pass
        return addresses

    def stop(self):
        if self.server:
            # Threaded handlers can outlive the listening socket. Retire their
            # session store before shutdown so none can create a new session.
            self.server.sessions.close()
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        if self.thread:
            self.thread.join(timeout=2)
            self.thread = None
        self.options = None
        self.addresses = []


class Handler(BaseHTTPRequestHandler):
    server_version = "UbunCast"
    sys_version = ""

    def log_message(self, *args):
        pass

    def _host_valid(self):
        try:
            hosts = self.headers.get_all("Host", [])
            if len(hosts) != 1 or any(c.isspace() for c in hosts[0]):
                return False
            parsed = urlsplit("http://" + hosts[0])
            if (parsed.port != self.server.server_address[1] or parsed.username or parsed.password
                    or parsed.netloc != hosts[0] or parsed.path or parsed.query or parsed.fragment):
                return False
            if parsed.hostname == "localhost":
                return True
            address = ipaddress.ip_address(parsed.hostname)
            return address.is_loopback or address.is_private or address.is_link_local
        except (ValueError, TypeError):
            return False

    def _same_origin(self):
        if len(self.headers.get_all("Origin", [])) > 1:
            return False
        origin = self.headers.get("Origin")
        return (not origin or origin == "http://" + self.headers.get("Host", "")) and self.headers.get("Sec-Fetch-Site") != "cross-site"

    def _token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            return cookie["ubuncast_session"].value if "ubuncast_session" in cookie else ""
        except Exception:
            return ""

    def reply(self, code, body, content_type="application/json; charset=utf-8", cookie=None):
        raw = json.dumps(body, ensure_ascii=False).encode() if isinstance(body, (dict, list)) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self._host_valid():
            return self.reply(403, {"error": "Open the console using its IP address and port."})
        path = urlsplit(self.path).path
        if path == "/api/session":
            csrf = self.server.sessions.get(self._token())
            return self.reply(200, {"authenticated": bool(csrf), "csrf": csrf,
                                    "requires_password": bool(self.server.sessions.password_hash)})
        if path == "/api/status":
            if not self.server.sessions.get(self._token()):
                return self.reply(401, {"error": "Please connect to the studio."})
            return self.reply(200, self.server.controller.status())
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/console.css": ("console.css", "text/css; charset=utf-8"),
                 "/console.js": ("console.js", "text/javascript; charset=utf-8")}
        if path not in files:
            return self.reply(404, {"error": "Not found."})
        filename, kind = files[path]
        self.reply(200, (Path(__file__).parent / "web" / filename).read_bytes(), kind)

    def do_POST(self):
        if not self._host_valid() or not self._same_origin():
            return self.reply(403, {"error": "Cross-site requests are not allowed."})
        try:
            data = read_json(self.headers, self.rfile, 8192)
        except RequestError as exc:
            return self.reply(exc.status, {"error": str(exc)})
        path = urlsplit(self.path).path
        if path == "/api/login":
            try:
                token, csrf = self.server.sessions.login(data.get("password", ""), self.client_address[0])
                try:
                    self.server.controller.request("console.visit", timeout=1,
                        authorization=lambda: self.server.sessions.get(token) == csrf)
                except (ValueError, RuntimeError, TimeoutError, PermissionError):
                    pass
                return self.reply(200, {"csrf": csrf}, cookie=f"ubuncast_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={self.server.sessions.lifetime}")
            except PermissionError as exc:
                return self.reply(429, {"error": str(exc)})
            except ValueError as exc:
                return self.reply(401, {"error": str(exc)})
        token = self._token()
        csrf = self.server.sessions.get(token)
        if not csrf:
            return self.reply(401, {"error": "Session expired. Please connect again."})
        provided = self.headers.get("X-CSRF-Token", "")
        if len(self.headers.get_all("X-CSRF-Token", [])) != 1 or not provided.isascii() or not hmac.compare_digest(csrf, provided):
            return self.reply(403, {"error": "Invalid request token. Reconnect to the studio."})
        if path == "/api/logout":
            self.server.sessions.logout(token)
            return self.reply(200, {"ok": True}, cookie="ubuncast_session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/")
        if path != "/api/action":
            return self.reply(404, {"error": "Not found."})
        try:
            action, args = data.get("action"), data.get("args", {})
            if not isinstance(action, str) or not isinstance(args, dict):
                raise ValueError("Invalid command.")
            result = self.server.controller.request(action, args,
                authorization=lambda: self.server.sessions.get(token) == csrf)
            self.reply(200, result)
        except PermissionError:
            self.reply(401, {"error": "Session expired. Please connect again."})
        except (ValueError, RuntimeError, TimeoutError) as exc:
            self.reply(400, {"error": str(exc)})
        except Exception:
            self.reply(500, {"error": "Studio could not complete the command. Check the desktop activity log."})
