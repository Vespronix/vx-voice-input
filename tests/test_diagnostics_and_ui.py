"""Tests for diagnostics redaction, mailto: bug report, and UI standards compliance."""
from __future__ import annotations

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import config_store, diagnostics  # noqa: E402


class TestDiagnosticsAndUi(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["VX_VOICE_INPUT_CONFIG_DIR"] = os.path.join(self._tmp.name, "config")
        os.environ["VX_VOICE_INPUT_DATA_DIR"] = os.path.join(self._tmp.name, "data")
        os.environ["VX_VOICE_INPUT_CACHE_DIR"] = os.path.join(self._tmp.name, "cache")
        os.environ["VX_VOICE_INPUT_STATE_DIR"] = os.path.join(self._tmp.name, "state")
        os.environ["VX_VOICE_INPUT_DISABLE_KEYRING"] = "1"

    def tearDown(self) -> None:
        os.environ.pop("VX_VOICE_INPUT_DISABLE_KEYRING", None)
        self._tmp.cleanup()

    def test_mailto_and_secret_redaction(self) -> None:
        config_store.save_config({"api_key": "SUPER_SECRET_KEY_XYZ"})
        report = diagnostics.format_debug_report()
        self.assertNotIn("SUPER_SECRET_KEY_XYZ", report)
        self.assertIn("Vespronix", report)

        mailto = diagnostics.build_bug_report_mailto()
        self.assertTrue(mailto.startswith("mailto:support@vespronix.com?"))
        self.assertIn("subject=", mailto)
        self.assertIn("body=", mailto)
        self.assertNotIn("SUPER_SECRET_KEY_XYZ", mailto)

    def test_ui_standards_no_native_dialogs_no_emojis(self) -> None:
        app_dir = APP_ROOT / "app"
        html = (app_dir / "index.html").read_text(encoding="utf-8")
        css = (app_dir / "styles.css").read_text(encoding="utf-8")
        js = (app_dir / "main.js").read_text(encoding="utf-8")
        win = (APP_ROOT / "backend" / "window.py").read_text(encoding="utf-8")

        self.assertNotRegex(js, re.compile(r"(^|[^a-zA-Z0-9_])(confirm|prompt)\("))
        for emoji in ("☀️", "🌙", "✏️", "🗑️", "🎤"):
            self.assertNotIn(emoji, html)
            self.assertNotIn(emoji, js)
        self.assertIn("Vespronix", html)
        self.assertIn("reportBug()", html)
        self.assertIn("copyDebugInfo()", html)
        self.assertIn("settingsInlineView", html)
        self.assertIn("contextualActionBar", html)
        self.assertIn("sessionSearchInput", html)
        self.assertIn("inset-inline-start: 14px;", css)
        self.assertIn("JavascriptCanAccessClipboard", win)
        self.assertIn("downloadRequested", win)
        self.assertIn("SizeAllCursor", win)


if __name__ == "__main__":
    unittest.main()
