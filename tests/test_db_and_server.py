"""Tests for SQLite history.db and token-protected HTTP REST server."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import config_store, db, server  # noqa: E402


class TestDbAndServer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig = {k: os.environ.get(k) for k in (
            "VX_VOICE_INPUT_CONFIG_DIR",
            "VX_VOICE_INPUT_DATA_DIR",
            "VX_VOICE_INPUT_CACHE_DIR",
            "VX_VOICE_INPUT_STATE_DIR",
            "VX_VOICE_INPUT_DISABLE_KEYRING",
        )}
        os.environ["VX_VOICE_INPUT_CONFIG_DIR"] = os.path.join(self._tmp.name, "config")
        os.environ["VX_VOICE_INPUT_DATA_DIR"] = os.path.join(self._tmp.name, "data")
        os.environ["VX_VOICE_INPUT_CACHE_DIR"] = os.path.join(self._tmp.name, "cache")
        os.environ["VX_VOICE_INPUT_STATE_DIR"] = os.path.join(self._tmp.name, "state")
        os.environ["VX_VOICE_INPUT_DISABLE_KEYRING"] = "1"

        self.httpd, self.state = server.create_server(host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        self.token = self.state.auth_token
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        for k, v in self._orig.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_db_crud_and_clear(self) -> None:
        s1 = db.create_session("Urdu Test", "سلام")
        self.assertEqual(len(db.list_sessions()), 1)
        u1 = db.update_session(s1["id"], title="Updated")
        self.assertEqual(u1["title"], "Updated")
        self.assertEqual(db.import_sessions([{"id": "leg-1", "title": "Old", "content": "x"}]), 1)
        self.assertEqual(db.import_sessions([{"id": "leg-1", "title": "Dup", "content": "y"}]), 0)
        self.assertEqual(db.clear_all_sessions(), 2)
        self.assertEqual(len(db.list_sessions()), 0)

    def test_token_auth_and_endpoints(self) -> None:
        for path in ("/", "/api/config", "/api/diagnostics", "/api/config/key"):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}")
            self.assertEqual(ctx.exception.code, 403)

        config_store.save_config({"api_key": "DUMMY_REST_1234"})

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/?token={self.token}") as r:
            self.assertEqual(r.status, 200)
            self.assertIn("HttpOnly", r.headers.get("Set-Cookie", ""))

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/diagnostics",
            headers={"X-VX-Token": self.token},
        )
        with urllib.request.urlopen(req) as r:
            payload = json.loads(r.read().decode("utf-8"))
            self.assertIn("mailto:support@vespronix.com", payload["mailto"])
            self.assertNotIn("DUMMY_REST_1234", payload["report"])

        req_del = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/config/key",
            headers={"X-VX-Token": self.token},
            method="DELETE",
        )
        with urllib.request.urlopen(req_del) as r:
            self.assertFalse(json.loads(r.read().decode("utf-8"))["has_api_key"])

        # Clipboard endpoint rejects unauthorized request and succeeds when authorized with callback
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            req_unauth = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/api/clipboard",
                data=json.dumps({"text": "hello"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req_unauth)
        self.assertEqual(ctx.exception.code, 403)

        copied = []
        self.state.on_clipboard_set = lambda txt: (copied.append(txt) or True)
        req_clip = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/clipboard",
            data=json.dumps({"text": "سلام دنیا"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-VX-Token": self.token},
            method="POST",
        )
        with urllib.request.urlopen(req_clip) as r:
            self.assertTrue(json.loads(r.read().decode("utf-8"))["ok"])
            self.assertEqual(copied, ["سلام دنیا"])


if __name__ == "__main__":
    unittest.main()
