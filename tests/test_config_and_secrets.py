"""Tests for config_store defaults, 0600 permissions, pill coords, and keyring fallback."""
from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import config_store, paths  # noqa: E402


class TestConfigAndSecrets(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig = {k: os.environ.get(k) for k in (
            "XDG_CONFIG_HOME",
            "VX_VOICE_INPUT_CONFIG_DIR",
            "VX_VOICE_INPUT_DATA_DIR",
            "VX_VOICE_INPUT_CACHE_DIR",
            "VX_VOICE_INPUT_STATE_DIR",
            "VX_VOICE_INPUT_DISABLE_KEYRING",
        )}
        os.environ["XDG_CONFIG_HOME"] = os.path.join(self._tmp.name, "xdg_config")
        os.environ["VX_VOICE_INPUT_CONFIG_DIR"] = os.path.join(self._tmp.name, "config")
        os.environ["VX_VOICE_INPUT_DATA_DIR"] = os.path.join(self._tmp.name, "data")
        os.environ["VX_VOICE_INPUT_CACHE_DIR"] = os.path.join(self._tmp.name, "cache")
        os.environ["VX_VOICE_INPUT_STATE_DIR"] = os.path.join(self._tmp.name, "state")
        os.environ["VX_VOICE_INPUT_DISABLE_KEYRING"] = "1"

    def tearDown(self) -> None:
        for k, v in self._orig.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_defaults_and_permissions(self) -> None:
        saved = config_store.save_config(
            {
                "api_key": "DUMMY_TEST_KEY_5678",
                "ui_language": "ur",
                "injection_mode": "ibus",
                "pill_x": 300,
                "pill_y": 400,
            }
        )
        self.assertEqual(saved["ui_language"], "ur")
        self.assertEqual(saved["injection_mode"], "ibus")
        self.assertEqual(saved["pill_x"], 300)
        self.assertEqual(saved["pill_y"], 400)

        if os.name == "posix":
            mode = stat.S_IMODE(os.stat(paths.get_config_path()).st_mode)
            self.assertEqual(mode, 0o600)

        pub = config_store.get_public_config()
        self.assertNotIn("api_key", pub)
        self.assertTrue(pub["has_api_key"])
        self.assertEqual(pub["api_key_hint"], "...5678")

    def test_reset_config_preserves_or_clears_key(self) -> None:
        config_store.save_config(
            {"api_key": "DUMMY_KEEP_9999", "theme": "light", "ui_language": "ur", "window_w": 1400, "window_h": 820}
        )
        loaded = config_store.load_config()
        self.assertEqual(loaded["window_w"], 1400)
        self.assertEqual(loaded["window_h"], 820)

        kept = config_store.reset_config(clear_api_key=False)
        self.assertEqual(kept["theme"], "system")
        self.assertEqual(kept["font_size"], 15)
        self.assertEqual(kept["ui_language"], "en")
        self.assertTrue(kept["autostart"])
        self.assertTrue(kept["auto_check_updates"])
        self.assertEqual(kept["global_hotkey"], "<Control><Alt>space")
        self.assertEqual(kept["api_key"], "DUMMY_KEEP_9999")

        cleared = config_store.reset_config(clear_api_key=True)
        self.assertEqual(cleared["api_key"], "")


if __name__ == "__main__":
    unittest.main()
