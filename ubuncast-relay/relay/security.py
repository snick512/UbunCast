"""Password hashes, expiring administrator sessions and bounded login throttles."""

import base64
import hashlib
import hmac
import secrets
import threading
import time


def hash_password(password):
    if not isinstance(password, str) or not 12 <= len(password) <= 256:
        raise ValueError("Use an administrator password between 12 and 256 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password, encoded):
    try:
        kind, salt, expected = encoded.split("$")
        if kind != "scrypt" or not isinstance(password, str) or len(password) > 256:
            return False
        digest = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest, base64.b64decode(expected))
    except (TypeError, ValueError):
        return False


class Sessions:
    def __init__(self):
        self.lock = threading.RLock()
        self.items, self.attempts = {}, {}

    def login(self, password, password_hash, address):
        with self.lock:
            now = time.monotonic()
            self.attempts = {k: v for k, v in self.attempts.items() if v[1] > now - 60}
            count = self.attempts.get(address, (0, now))[0]
            if count >= 5 or len(self.attempts) >= 512:
                raise PermissionError("Too many attempts. Try again in a minute.")
            self.attempts[address] = (count + 1, now)
            # Callers supply a live credential reader, so queued logins cannot
            # recreate sessions from a hash captured before password revocation.
            current_hash = password_hash() if callable(password_hash) else password_hash
            if not verify_password(password, current_hash):
                raise PermissionError("Incorrect administrator password.")
            self.attempts.pop(address, None)
            self.items = {k: v for k, v in self.items.items() if v[1] > now}
            if len(self.items) >= 128:
                self.items.pop(next(iter(self.items)))
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            self.items[token] = (csrf, now + 8 * 3600)
            return token, csrf

    def get(self, token):
        with self.lock:
            value = self.items.get(token)
            if value and value[1] > time.monotonic():
                return value[0]
            self.items.pop(token, None)
            return None

    def revoke(self):
        with self.lock:
            self.items.clear()
