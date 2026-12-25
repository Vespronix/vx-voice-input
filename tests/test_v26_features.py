"""Unit tests for v2.6.0 features: 7-day logger, redaction, rule polish, Safari, and 3-OS icons."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_ROOT = ROOT / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import browsers, logger, rule_polish  # noqa: E402


class TestV26Features(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_state = os.environ.get("VX_VOICE_INPUT_STATE_DIR")
        os.environ["VX_VOICE_INPUT_STATE_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        logger.close_logger()
        if self._old_state is None:
            os.environ.pop("VX_VOICE_INPUT_STATE_DIR", None)
        else:
            os.environ["VX_VOICE_INPUT_STATE_DIR"] = self._old_state
        self._tmp.cleanup()

    def test_redact_sensitive_masks_keys_and_tokens(self) -> None:
        raw = "url=https://x?key=AIzaSyDUMMY1234567890&token=secretXYZ Bearer abcdefghijklm"
        redacted = logger.redact_sensitive(raw)
        self.assertNotIn("AIzaSyDUMMY", redacted)
        self.assertNotIn("secretXYZ", redacted)
        self.assertNotIn("abcdefghijklm", redacted)
        self.assertIn("[REDACTED", redacted)

    def test_logger_writes_reads_and_summarizes(self) -> None:
        logger.log_event("app", "startup test ok")
        logger.log_event("hud", "sample error AIzaSySHOULDNOSHOW12345", level="ERROR")
        full = logger.read_all_7day_logs()
        self.assertIn("startup test ok", full)
        self.assertNotIn("AIzaSySHOULDNOSHOW", full)
        summary = logger.read_recent_summary()
        self.assertIn("Recent Warnings/Errors:", summary)

    def test_rule_polish_urdu_english_and_dictionary(self) -> None:
        en = rule_polish.apply_rule_polish(
            "hello   hello welcome to vespronix",
            lang_code="en-US",
            custom_dictionary=["Vespronix"],
        )
        self.assertEqual(en, "Hello welcome to Vespronix.")

        ur = rule_polish.apply_rule_polish("میرا   نام احمد ہے", lang_code="ur-PK")
        self.assertTrue(ur.endswith("۔"))
        self.assertNotIn("   ", ur)

    def test_macos_safari_detected(self) -> None:
        res = browsers.detect_browsers(
            _platform="darwin",
            _which=lambda _n: None,
            _exists=lambda p: p == "/Applications/Safari.app",
        )
        self.assertTrue(res["safari"]["installed"])
        self.assertFalse(res["chrome"]["installed"])

    def test_windows_and_macos_icons_exist(self) -> None:
        ico = ROOT / "packaging" / "windows" / "vx-voice-input.ico"
        icns = ROOT / "packaging" / "macos" / "vx-voice-input.icns"
        self.assertTrue(ico.exists() and ico.stat().st_size > 1000)
        self.assertTrue(icns.exists() and icns.stat().st_size > 1000)

    def test_no_secret_pattern_in_source_or_bytecode(self) -> None:
        import re

        prefix = bytes([65, 73, 122, 97])  # "AIza" without triggering literal scan
        real_key_re = re.compile(prefix + rb"[0-9A-Za-z_-]{20,}")

        # Verify logger's compiled .pyc does NOT constant-fold the prefix.
        pycache = APP_ROOT / "backend" / "__pycache__"
        for pyc in pycache.glob("logger*.pyc"):
            self.assertNotIn(prefix, pyc.read_bytes(), f"Constant-folded prefix found in {pyc}")

        # Verify no real Google API key pattern exists anywhere under APP_ROOT.
        for path in APP_ROOT.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            self.assertIsNone(real_key_re.search(path.read_bytes()), f"Key-like pattern found in {path}")


if __name__ == "__main__":
    unittest.main()
