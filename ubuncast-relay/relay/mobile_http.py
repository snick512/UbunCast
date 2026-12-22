"""Publisher-only HTTP capability, isolated from administrator sessions / APIs."""

from http.cookies import SimpleCookie
import secrets
import socket
from urllib.parse import urlsplit

from .http_security import strict_object
from .mobile import Bridge
from .desktop_recording import state as desktop_recording_state
from .mobile_access import client_address
from .websocket import WebSocket, WebSocketError, handshake, PROTOCOL


def request_address(handler):
    return client_address(handler.relay.config.values["mobile"], handler.client_address[0], handler.headers,
                          public_url=handler.relay.config.values["server"]["public_url"])


def token(handler):
    cookie = SimpleCookie()
    try:
        cookie.load(handler.headers.get("Cookie", ""))
        return cookie["relay_mobile"].value if "relay_mobile" in cookie else ""
    except Exception:
        return ""


def auth(handler, mutation=False):
    request_address(handler)
    value = handler.server.mobile_sessions.get(token(handler))
    if not value:
        raise PermissionError("Sign in with the mobile publishing password.")
    provided = handler.headers.get("X-CSRF-Token", "")
    if mutation and (not handler.origin_ok() or len(handler.headers.get_all("X-CSRF-Token", [])) != 1 or
                     not provided.isascii() or not secrets.compare_digest(provided, value)):
        raise PermissionError("A valid mobile session, origin and security token are required.")
    return value


def state(handler):
    settings = handler.relay.config.values["mobile"]
    with handler.relay.lock:
        recording = desktop_recording_state(handler.relay)
        source = handler.relay.inputs.get("mobile")
        owner = token(handler)
        recording = {"enabled": recording["enabled"],
                     "requested": recording["requested"] if owner and source and source.owner == owner else None}
    return {"inputs": handler.relay.input_state(), "receiver_running": handler.relay.receiver is not None,
            "live": handler.relay.public_status()["live"], "title": handler.relay.config.values["viewer"]["title"],
            "desktop_recording": recording,
            "limits": {key: settings[key] for key in ("height", "fps", "video_kbps", "audio_kbps", "max_minutes")}}


def get(handler, path):
    if path == "/api/mobile/session":
        request_address(handler)
        csrf = handler.server.mobile_sessions.get(token(handler))
        return handler.reply(200, {"authenticated": bool(csrf), "csrf": csrf, **(state(handler) if csrf else {})})
    if path == "/api/mobile/socket":
        if handler.command != "GET" or urlsplit(handler.path).query:
            raise ValueError("Use the mobile WebSocket endpoint without query parameters.")
        return upgrade(handler)
    auth(handler)
    if path == "/api/mobile/state":
        return handler.reply(200, state(handler))
    return handler.reply(404, {"error": "Unknown mobile endpoint."})


def post(handler, path, data):
    if path == "/api/mobile/login":
        if not handler.origin_ok():
            raise PermissionError("Sign in from this relay's mobile broadcasting page.")
        address = request_address(handler)
        def current_hash():
            # Read policy and credentials under the same lock used by revocation,
            # not from a settings snapshot taken before waiting for that lock.
            if request_address(handler) != address:
                raise PermissionError("Mobile publishing policy changed. Sign in again.")
            return handler.relay.config.values["mobile"]["password_hash"]
        try:
            session, csrf = handler.server.mobile_sessions.login(data.get("password"), current_hash, address)
        except PermissionError as exc:
            raise PermissionError(str(exc).replace("administrator", "mobile publishing")) from None
        secure = "; Secure" if handler.relay.config.values["server"]["public_url"].startswith("https:") else ""
        return handler.reply(200, {"csrf": csrf, **state(handler)}, extra={"Set-Cookie":
            f"relay_mobile={session}; HttpOnly; SameSite=Strict; Path=/api/mobile; Max-Age=28800{secure}"})
    auth(handler, mutation=True)
    if path == "/api/mobile/logout":
        owner = token(handler)
        with handler.server.mobile_sessions.lock:
            handler.server.mobile_sessions.items.pop(owner, None)
        handler.relay.drop_input("mobile", owner=owner)
        return handler.reply(200, {"ok": True}, extra={"Set-Cookie":
            "relay_mobile=; HttpOnly; SameSite=Strict; Path=/api/mobile; Max-Age=0"})
    return handler.reply(404, {"error": "Unknown mobile action."})


def control(value):
    if not isinstance(value, str):
        raise ValueError("Send the mobile setup message before media.")
    if len(value.encode("utf-8")) > 4096:
        raise ValueError("Mobile control message exceeds 4 KiB.")
    try:
        return strict_object(value)
    except ValueError:
        raise ValueError("Invalid mobile control message.") from None


def upgrade(handler):
    csrf = auth(handler)
    owner = token(handler)
    try:
        if not handler.origin_ok():
            raise PermissionError("The mobile WebSocket must originate from this relay.")
        accept = handshake(handler.headers)
    except (ValueError, PermissionError) as exc:
        handler.relay.event("Mobile WebSocket upgrade rejected: " + handler.relay.config.redact(exc), "warning")
        raise
    handler.protocol_version = "HTTP/1.1"
    handler.send_response(101)
    for key, value in {"Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Accept": accept,
                       "Sec-WebSocket-Protocol": PROTOCOL, "Cache-Control": "no-store"}.items():
        handler.send_header(key, value)
    handler.end_headers()
    handler.close_connection = True
    ws, bridge = WebSocket(handler.rfile, handler.wfile), None
    def disconnect():
        try:
            handler.connection.shutdown(socket.SHUT_RDWR)
        except (AttributeError, OSError):
            pass
    try:
        data = control(ws.receive())
        provided = data.get("csrf")
        if (data.get("event") != "start" or not isinstance(provided, str) or not provided.isascii()
                or not secrets.compare_digest(provided, csrf)):
            raise PermissionError("The mobile setup security token is invalid.")
        if auth(handler) != csrf:
            raise PermissionError("The mobile publishing session expired. Sign in again.")
        bridge = Bridge(handler.relay, data.get("mime"), data.get("audio_only"), disconnect, owner=owner,
                        orientation=data.get("orientation", "auto"), video_height=data.get("video_height"))
        # Logout/settings revocation can race with startup; never accept media in that case.
        if not handler.server.mobile_sessions.get(owner):
            raise PermissionError("The mobile publishing session expired. Sign in again.")
        handler.connection.settimeout(handler.relay.config.values["mobile"]["idle_seconds"])
        ws.json({"event": "ready"})
        while True:
            value = ws.receive()
            if value is None:
                break
            if not handler.server.mobile_sessions.get(owner):
                raise PermissionError("The mobile publishing session expired. Sign in again.")
            if isinstance(value, bytes):
                if value:
                    bridge.offer(value)
            else:
                command = control(value)
                message = command.get("event")
                if message == "desktop_recording":
                    requested = command.get("enabled")
                    if type(requested) is not bool:
                        raise ValueError("Recording request must be true or false.")
                    with handler.server.mobile_sessions.lock, handler.relay.lock:
                        available = (bool(handler.server.mobile_sessions.get(owner))
                                     and handler.relay.inputs.get("mobile") is bridge.source
                                     and not bridge.source.ended and bool(handler.relay.config.values["mobile"]["desktop_recording_key"]))
                        if available:
                            bridge.source.desktop_recording_requested = requested
                    ws.json({"event": "desktop_recording", "available": available, "requested": requested if available else None})
                    continue
                if message == "stop":
                    error = bridge.close()
                    bridge = None
                    if error:
                        raise RuntimeError(error)
                    ws.json({"event": "stopped"})
                    break
                if message != "ping":
                    raise ValueError("Unknown mobile control message.")
                ws.json({"event": "pong"})
    except EOFError:
        pass
    except (ValueError, RuntimeError, PermissionError, OSError) as exc:
        try:
            ws.json({"error": handler.relay.config.redact(exc)})
            ws.close(exc.code if isinstance(exc, WebSocketError) else 1008)
        except OSError:
            pass
        handler.relay.event("Mobile browser stopped: " + handler.relay.config.redact(exc), "warning")
    finally:
        if bridge:
            bridge.close()
        ws.close()
