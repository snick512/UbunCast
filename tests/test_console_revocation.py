"""Listener retirement and authorization at the actual desktop command boundary."""

import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ubuncast.console import Console, Handler
from ubuncast.security import Sessions, hash_password
from tests.test_security_console import FakeSocket

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QT_AVAILABLE = bool(importlib.util.find_spec("PySide6") or importlib.util.find_spec("PyQt6"))


class RetiredConsoleTests(unittest.TestCase):
    def setUp(self):
        self.sessions = Sessions(hash_password("revocation-fixture-password"))
        self.token, self.csrf = self.sessions.login("revocation-fixture-password", "fixture")

    def test_stop_invalidates_existing_tokens_before_closing_the_socket(self):
        console = Console(None)
        def shutdown():
            self.assertIsNone(self.sessions.get(self.token))
            with self.assertRaises(ValueError):
                self.sessions.login("revocation-fixture-password", "fixture")
        console.server = SimpleNamespace(sessions=self.sessions, shutdown=shutdown, server_close=Mock())
        console.stop()
        console.stop()  # Safe to stop again after a failed configuration retry.
        self.assertIsNone(console.server)
        self.assertEqual(self.sessions.sessions, {})

    def test_retired_sessions_cannot_be_resurrected_by_login(self):
        self.sessions.close()
        for password in ("revocation-fixture-password", "wrong"):
            with self.subTest(password=password), self.assertRaises(ValueError):
                self.sessions.login(password, "fixture")
        self.assertIsNone(self.sessions.get(self.token))

    def test_login_waiting_for_the_session_lock_checks_retirement(self):
        errors, entered = [], threading.Event()
        def login():
            entered.set()
            try:
                self.sessions.login("revocation-fixture-password", "fixture")
            except ValueError as exc:
                errors.append(exc)
        with self.sessions.lock:
            worker = threading.Thread(target=login)
            worker.start()
            self.assertTrue(entered.wait(2))
            self.sessions.close()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertEqual(self.sessions.sessions, {})

    def send(self, path, body, controller):
        data = json.dumps(body).encode()
        raw = (f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:8787\r\n"
               f"Content-Type: application/json\r\nContent-Length: {len(data)}\r\n"
               f"Cookie: ubuncast_session={self.token}\r\nX-CSRF-Token: {self.csrf}\r\n\r\n").encode() + data
        transport = FakeSocket(raw)
        server = SimpleNamespace(server_address=("127.0.0.1", 8787), sessions=self.sessions, controller=controller)
        Handler(transport, ("127.0.0.1", 1234), server)
        return int(transport.response.getvalue().split()[1])

    def test_handler_supplies_live_authorization_instead_of_an_authentication_snapshot(self):
        def request(action, args, *, authorization):
            self.assertTrue(authorization())
            self.sessions.logout(self.token)
            self.assertFalse(authorization())
            raise PermissionError("fixture revoked session")
        code = self.send("/api/action", {"action": "audio_cable.enable", "args": {"value": True}},
                         SimpleNamespace(request=request))
        self.assertEqual(code, 401)

    def test_login_and_actions_on_a_retired_handler_are_denied(self):
        self.sessions.close()
        controller = SimpleNamespace(request=Mock())
        self.assertEqual(self.send("/api/login", {"password": "revocation-fixture-password"}, controller), 401)
        self.assertEqual(self.send("/api/action", {"action": "record.start"}, controller), 401)
        controller.request.assert_not_called()


@unittest.skipUnless(QT_AVAILABLE, "Qt required for the desktop command boundary")
class QueuedConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ubuncast.qt import QtWidgets as W
        cls.app = W.QApplication.instance() or W.QApplication([])

    def setUp(self):
        from ubuncast.config import Config
        from ubuncast.controller import Controller
        from ubuncast.media.engine import Engine
        from ubuncast.storage import Store
        self.temporary = tempfile.TemporaryDirectory()
        self.config = Config(self.temporary.name)
        self.store = Store(Path(self.temporary.name), self.config.values["database"])
        self.engine = Engine(self.config.values, self.temporary.name)
        self.controller = Controller(self.config, self.store, self.engine)
        self.sessions = Sessions(hash_password("queue-fixture-password"))
        self.token, self.csrf = self.sessions.login("queue-fixture-password", "fixture")

    def tearDown(self):
        self.engine.shutdown()
        self.store.close()
        self.temporary.cleanup()

    def enqueue(self, action="audio_cable.enable"):
        from ubuncast.controller import Request
        request = Request(action, {"value": True}, time.monotonic() + 5,
                          authorization=lambda token=self.token, csrf=self.csrf: self.sessions.get(token) == csrf)
        self.controller.requests.put_nowait(request)
        return request

    def test_logout_stop_and_expiry_block_pending_commands(self):
        for operation in ("logout", "close", "expiry"):
            with self.subTest(operation=operation):
                self.sessions = Sessions(hash_password("queue-fixture-password"))
                self.token, self.csrf = self.sessions.login("queue-fixture-password", "fixture")
                request = self.enqueue()
                if operation == "close":
                    self.sessions.close()
                elif operation == "logout":
                    self.sessions.logout(self.token)
                else:
                    self.sessions.sessions[self.token] = (self.csrf, 0)
                with patch.object(self.controller, "perform") as perform:
                    self.controller.tick()
                    perform.assert_not_called()
                self.assertIsInstance(request.error, PermissionError)
                self.assertTrue(request.event.is_set())

    def test_valid_pending_command_executes_once(self):
        request = self.enqueue()
        with patch.object(self.controller, "perform", return_value={"ok": True}) as perform:
            self.controller.tick()
            perform.assert_called_once_with("audio_cable.enable", {"value": True}, remote=True)
        self.assertEqual(request.result, {"ok": True})
        self.assertIsNone(request.error)

    def test_failed_authorization_does_not_block_later_valid_commands(self):
        rejected = self.enqueue()
        self.sessions.logout(self.token)
        self.token, self.csrf = self.sessions.login("queue-fixture-password", "fixture")
        accepted = self.enqueue("record.stop")
        with patch.object(self.controller, "perform", return_value={"ok": True}) as perform:
            self.controller.tick()
            perform.assert_called_once_with("record.stop", {"value": True}, remote=True)
        self.assertIsInstance(rejected.error, PermissionError)
        self.assertIsNone(accepted.error)


if __name__ == "__main__":
    unittest.main()
