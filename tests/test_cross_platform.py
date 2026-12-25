"""Cross-OS and zero-loss long-paragraph regression tests."""
from __future__ import annotations

import ctypes
import sys
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import browsers, chime, config_store, hotkey, text_inject  # noqa: E402
from backend.gemini_live import TranscriptAccumulator  # noqa: E402


class TestCrossPlatform(unittest.TestCase):
    def test_win32_input_struct_size_alignment(self) -> None:
        input_cls, _, _ = text_inject.build_win32_input_types()
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(input_cls), expected)

    def test_long_paragraph_accumulator_zero_loss(self) -> None:
        acc = TranscriptAccumulator()
        acc.on_interim("This is the first long sentence about the project")
        # Simulate breath/pause where Gemini starts a new interim clause without emitting final first
        acc.on_interim("and now here is the second sentence")
        acc.on_turn_complete()
        acc.on_interim("plus the final trailing words")
        result = acc.finalize()
        self.assertIn("first long sentence", result)
        self.assertIn("second sentence", result)
        self.assertIn("final trailing words", result)

    def test_preedit_window_preserves_full_buffer(self) -> None:
        acc = TranscriptAccumulator()
        long_text = " ".join(f"word{i}" for i in range(100))
        acc.on_final(long_text)
        window = acc.preedit_window(max_chars=220)
        self.assertLessEqual(len(window), 220)
        self.assertTrue(window.startswith("…"))
        self.assertEqual(acc.finalize(), long_text)

    def test_detect_browsers_windows_and_macos(self) -> None:
        win_res = browsers.detect_browsers(
            _platform="win32",
            _which=lambda _n: None,
            _exists=lambda p: p.endswith("chrome.exe") or p.endswith("msedge.exe"),
        )
        self.assertTrue(win_res["chrome"]["installed"])
        self.assertTrue(win_res["edge"]["installed"])

        mac_res = browsers.detect_browsers(
            _platform="darwin",
            _which=lambda _n: None,
            _exists=lambda p: "Google Chrome.app" in p,
        )
        self.assertTrue(mac_res["chrome"]["installed"])
        self.assertFalse(mac_res["edge"]["installed"])

    def test_parse_accelerator(self) -> None:
        mods, vk = hotkey.parse_accelerator("<Control><Alt>v")
        self.assertEqual(mods, hotkey.MOD_CONTROL | hotkey.MOD_ALT)
        self.assertEqual(vk, ord("V"))

        mods2, vk2 = hotkey.parse_accelerator("<Control><Shift>space")
        self.assertEqual(mods2, hotkey.MOD_CONTROL | hotkey.MOD_SHIFT)
        self.assertEqual(vk2, 0x20)

    def test_chime_wav_header_and_platform_id(self) -> None:
        wav = chime._build_chime_wav((587.33, 880.0))
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertIn(b"WAVE", wav[:16])
        self.assertIn(config_store.get_platform_id(), ("linux", "windows", "macos"))

    def test_live_cursor_typer_realtime_diff_and_final_replace(self) -> None:
        buf: list[str] = []

        def fake_type(s: str) -> bool:
            buf.extend(s)
            return True

        def fake_bs(n: int) -> bool:
            for _ in range(n):
                if buf:
                    buf.pop()
            return True

        typer = text_inject.LiveCursorTyper(_type_fn=fake_type, _backspace_fn=fake_bs)
        self.assertTrue(typer.update_live("hello"))
        self.assertEqual("".join(buf), "hello")
        self.assertTrue(typer.update_live("hello world"))
        self.assertEqual("".join(buf), "hello world")
        self.assertTrue(typer.update_live("hello there"))
        self.assertEqual("".join(buf), "hello there")
        self.assertTrue(typer.commit_final("Hello there."))
        self.assertEqual("".join(buf), "Hello there.")
        self.assertEqual(typer.typed_text, "")

        self.assertTrue(typer.update_live("cancel me"))
        typer.cancel()
        self.assertEqual("".join(buf), "Hello there.")


if __name__ == "__main__":
    unittest.main()
