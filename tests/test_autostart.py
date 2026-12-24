"""Unit tests for backend.autostart (XDG Autostart desktop entry)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import autostart  # noqa: E402


class TestAutostart(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name

    def tearDown(self) -> None:
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg
        self._tmp.cleanup()

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux XDG autostart test")
    def test_enable_and_disable_autostart(self) -> None:
        self.assertFalse(autostart.is_autostart_enabled())
        self.assertTrue(autostart.set_autostart(True))
        self.assertTrue(autostart.is_autostart_enabled())
        content = autostart.get_autostart_path().read_text(encoding="utf-8")
        self.assertIn("Exec=vx-voice-input --background", content)

        self.assertFalse(autostart.set_autostart(False))
        self.assertFalse(autostart.is_autostart_enabled())


if __name__ == "__main__":
    unittest.main()
