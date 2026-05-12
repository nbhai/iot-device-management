"""
Tests for SCRUM-74: Handshake feature

Covers:
- utilities.py DEFAULT_COMMANDS Handshake entry
- ws_client.py WebSocketManager on_open_callback parameter
- Regression: original 5 commands still present, total count == 6
"""

import sys
import os
import unittest
from unittest.mock import MagicMock, patch, call

# Ensure the project root is on sys.path so imports work regardless of cwd
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# ---------------------------------------------------------------------------
# utilities.py tests
# ---------------------------------------------------------------------------

from utilities import DEFAULT_COMMANDS


class TestDefaultCommandsHandshakeEntry(unittest.TestCase):
    """Tests that the Handshake entry exists and is structurally correct."""

    def setUp(self):
        self.handshake = next(
            (cmd for cmd in DEFAULT_COMMANDS if cmd.get("name") == "Handshake"), None
        )

    def test_handshake_entry_exists(self):
        """DEFAULT_COMMANDS must contain an entry whose name is 'Handshake'."""
        self.assertIsNotNone(
            self.handshake,
            "No entry with name='Handshake' found in DEFAULT_COMMANDS",
        )

    def test_handshake_has_payload_key(self):
        """Handshake entry must have a 'payload' key."""
        self.assertIn("payload", self.handshake)

    def test_handshake_payload_has_required_keys(self):
        """Handshake payload must contain action, clientId, version, capabilities, timestamp."""
        required_keys = {"action", "clientId", "version", "capabilities", "timestamp"}
        payload = self.handshake["payload"]
        for key in required_keys:
            with self.subTest(key=key):
                self.assertIn(key, payload, f"Missing key '{key}' in Handshake payload")

    def test_handshake_payload_action_is_handshake(self):
        """Handshake payload action must be the string 'handshake'."""
        self.assertEqual(self.handshake["payload"]["action"], "handshake")

    def test_handshake_payload_capabilities_is_list(self):
        """Handshake payload capabilities must be a list."""
        self.assertIsInstance(self.handshake["payload"]["capabilities"], list)

    def test_handshake_payload_capabilities_contains_websocket(self):
        """Handshake capabilities must include 'websocket'."""
        self.assertIn("websocket", self.handshake["payload"]["capabilities"])

    def test_handshake_payload_capabilities_contains_http(self):
        """Handshake capabilities must include 'http'."""
        self.assertIn("http", self.handshake["payload"]["capabilities"])


# ---------------------------------------------------------------------------
# Regression: original commands + total count
# ---------------------------------------------------------------------------

class TestDefaultCommandsRegression(unittest.TestCase):
    """Regression tests ensuring original commands are preserved."""

    def _names(self):
        return [cmd["name"] for cmd in DEFAULT_COMMANDS]

    def test_ping_still_exists(self):
        self.assertIn("Ping", self._names())

    def test_login_still_exists(self):
        self.assertIn("Login", self._names())

    def test_subscribe_still_exists(self):
        self.assertIn("Subscribe", self._names())

    def test_echo_still_exists(self):
        self.assertIn("Echo", self._names())

    def test_http_post_sample_still_exists(self):
        self.assertIn("HTTP POST sample", self._names())

    def test_total_count_is_six(self):
        """After adding Handshake the total must be exactly 6."""
        self.assertEqual(len(DEFAULT_COMMANDS), 6)


# ---------------------------------------------------------------------------
# ws_client.py WebSocketManager tests
# ---------------------------------------------------------------------------

# Patch websocket.WebSocketApp so ws_client imports without a network dependency
with patch.dict("sys.modules", {"websocket": MagicMock()}):
    from ws_client import WebSocketManager


def _make_manager(**kwargs):
    """Helper: build a WebSocketManager with a mock logger."""
    logger = MagicMock()
    return WebSocketManager(logger=logger, **kwargs)


class TestWebSocketManagerInit(unittest.TestCase):
    """Tests for __init__ parameter handling."""

    def test_default_on_open_callback_is_none(self):
        """on_open_callback defaults to None when not provided (backward compat)."""
        mgr = _make_manager()
        self.assertIsNone(mgr.on_open_callback)

    def test_on_open_callback_stored_when_provided(self):
        """on_open_callback is stored as self.on_open_callback."""
        cb = MagicMock()
        mgr = _make_manager(on_open_callback=cb)
        self.assertIs(mgr.on_open_callback, cb)

    def test_backward_compat_no_on_open_callback_arg(self):
        """WebSocketManager can be constructed without on_open_callback keyword."""
        try:
            mgr = _make_manager()
        except TypeError as exc:
            self.fail(f"Constructor raised TypeError without on_open_callback: {exc}")

    def test_other_callbacks_unaffected(self):
        """Providing on_open_callback does not overwrite on_message or on_status_change."""
        on_msg = MagicMock()
        on_status = MagicMock()
        cb = MagicMock()
        mgr = _make_manager(
            on_message=on_msg,
            on_status_change=on_status,
            on_open_callback=cb,
        )
        self.assertIs(mgr.on_message, on_msg)
        self.assertIs(mgr.on_status_change, on_status)
        self.assertIs(mgr.on_open_callback, cb)


class TestWebSocketManagerOnOpen(unittest.TestCase):
    """Tests for _on_open behaviour."""

    def test_set_connected_called_on_open(self):
        """_on_open must call _set_connected(True)."""
        mgr = _make_manager()
        mgr._set_connected = MagicMock()
        mgr._on_open(None)
        mgr._set_connected.assert_called_once_with(True)

    def test_on_open_callback_invoked_when_set(self):
        """_on_open must invoke on_open_callback when it is not None."""
        cb = MagicMock()
        mgr = _make_manager(on_open_callback=cb)
        mgr._on_open(None)
        cb.assert_called_once_with()

    def test_on_open_callback_not_invoked_when_none(self):
        """_on_open must not raise or call anything when on_open_callback is None."""
        mgr = _make_manager()
        try:
            mgr._on_open(None)
        except Exception as exc:
            self.fail(f"_on_open raised an exception with None callback: {exc}")

    def test_set_connected_called_before_callback(self):
        """_set_connected(True) must be called before the on_open_callback is invoked."""
        call_order = []

        def fake_set_connected(value):
            call_order.append(("set_connected", value))

        def fake_callback():
            call_order.append(("callback",))

        mgr = _make_manager(on_open_callback=fake_callback)
        mgr._set_connected = fake_set_connected
        mgr._on_open(None)

        self.assertEqual(call_order[0], ("set_connected", True))
        self.assertEqual(call_order[1], ("callback",))

    def test_connected_state_is_true_after_on_open(self):
        """After _on_open, .connected must be True."""
        mgr = _make_manager()
        mgr._on_open(None)
        self.assertTrue(mgr.connected)

    def test_on_status_change_called_with_true_on_open(self):
        """_on_open propagates the connected status via on_status_change callback."""
        status_cb = MagicMock()
        mgr = _make_manager(on_status_change=status_cb)
        mgr._on_open(None)
        status_cb.assert_called_once_with(True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
