"""Console password hashing, bounded expiring sessions and credential redaction."""

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from urllib.parse import quote


def hash_password(password):
    if not isinstance(password, str) or not 8 <= len(password) <= 256:
        raise ValueError("Use a console password between 8 and 256 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password, encoded):
    try:
        algorithm, salt, expected = encoded.split("$")
        if algorithm != "scrypt" or not isinstance(password, str) or len(password) > 256:
            return False
        digest = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest, base64.b64decode(expected))
    except (ValueError, TypeError):
        return False


def redact(message, config):
    text = str(message)
    sensitive = [config.get(section, {}).get(field, "") for section, field in
                 (("rtmp", "key"), ("rtmp_2", "key"), ("icecast", "password"), ("icecast_2", "password"), ("database", "password"), ("remote_recording", "key"), ("whisper", "api_key"))]
    for secret in sorted(filter(None, sensitive), key=len, reverse=True):
        text = text.replace(secret, "[private]").replace(quote(secret, safe=""), "[private]")
    text = re.sub(r"(?i)(rtmps?://|icecast://|https?://)[^\s'\"]+", r"\1[private destination]", text)
    return text[-1500:]


class Sessions:
    def __init__(self, password_hash, hours=12):
        self.password_hash, self.lifetime = password_hash, hours * 3600
        self.sessions, self.attempts = {}, {}
        self.lock = threading.RLock()
        self.closed = False

    def login(self, password, address):
        with self.lock:
            if self.closed:
                raise ValueError("The console has stopped. Reconnect to the studio.")
            now = time.monotonic()
            self.attempts = {k: v for k, v in self.attempts.items() if now - v[1] < 60}
            tries, _ = self.attempts.get(address, (0, now))
            if tries >= 5 or len(self.attempts) >= 512:
                raise PermissionError("Too many attempts. Try again in a minute.")
            self.attempts[address] = (tries + 1, now)
            if self.password_hash and not verify_password(password, self.password_hash):
                raise ValueError("Incorrect password.")
            self.attempts.pop(address, None)
            self.sessions = {k: v for k, v in self.sessions.items() if v[1] > now}
            if len(self.sessions) >= 128:
                self.sessions.pop(next(iter(self.sessions)))
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            self.sessions[token] = (csrf, now + self.lifetime)
            return token, csrf

    def get(self, token):
        with self.lock:
            if self.closed:
                return None
            session = self.sessions.get(token)
            if session and session[1] > time.monotonic():
                return session[0]
            self.sessions.pop(token, None)
            return None

    def logout(self, token):
        with self.lock:
            self.sessions.pop(token, None)

    def close(self):
        """Permanently retire this listener's sessions, including queued logins."""
        with self.lock:
            self.closed = True
            self.sessions.clear()
            self.attempts.clear()
