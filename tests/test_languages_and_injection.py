"""Tests for 99-language Google Noto font catalog and IBus/Clipboard-Restore injection."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import languages, text_inject  # noqa: E402


class _FakeClipboard:
    def __init__(self, initial: str = "original-clip") -> None:
        self.val = initial

    def text(self) -> str:
        return self.val

    def setText(self, value: str) -> None:
        self.val = value


class TestLanguagesAndInjection(unittest.TestCase):
    def test_all_99_languages_have_fonts(self) -> None:
        self.assertEqual(len(languages.ENRICHED_LANGUAGES), 99)
        cat = languages.get_catalog_payload()
        self.assertEqual(cat["popular_input"][0]["code"], "ur-PK")
        self.assertEqual(cat["popular_target"][0]["target_code"], "en")
        for item in languages.ENRICHED_LANGUAGES:
            self.assertTrue(item["font_family"])
            self.assertTrue(item["google_font"])
            self.assertGreaterEqual(item["line_height"], 1.7)
        ur = languages.get_font_profile("ur-PK")
        self.assertEqual(ur["font_scale"], 1.06)
        self.assertEqual(ur["line_height"], 2.1)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux IBus IME test")
    def test_ibus_commit_preferred_zero_clipboard(self) -> None:
        clip = _FakeClipboard("keep-me")
        ok, msg = text_inject.inject_text(
            "سلام",
            qt_clipboard=clip,
            injection_mode="auto",
            _ibus_commit=lambda txt: txt == "سلام",
        )
        self.assertTrue(ok)
        self.assertEqual(msg, "Typed (IBus)")
        self.assertEqual(clip.val, "keep-me")

    def test_clipboard_restored_after_ydotool_paste(self) -> None:
        clip = _FakeClipboard("keep-me-safe")
        ok, msg = text_inject.inject_text(
            "ہیلو",
            qt_clipboard=clip,
            injection_mode="clipboard",
            _ibus_commit=lambda _t: False,
            _which=lambda name: "/usr/bin/ydotool" if name == "ydotool" else None,
            _runner=lambda *a, **k: subprocess.CompletedProcess(a[0], 0),
        )
        self.assertTrue(ok)
        self.assertEqual(msg, "Pasted")
        self.assertEqual(clip.val, "keep-me-safe")


if __name__ == "__main__":
    unittest.main()
