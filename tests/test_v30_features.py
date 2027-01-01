"""Comprehensive unit tests for VX Voice Input v3.0.0 features."""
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

ROOT = Path(__file__).resolve().parent.parent
APP_ROOT = ROOT / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import config_store, db, floating_pill, hotkey, logger, rule_polish, server  # noqa: E402


class TestV30Features(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_cfg = os.environ.get("VX_VOICE_INPUT_CONFIG_DIR")
        self._old_data = os.environ.get("VX_VOICE_INPUT_DATA_DIR")
        self._old_state = os.environ.get("VX_VOICE_INPUT_STATE_DIR")
        os.environ["VX_VOICE_INPUT_CONFIG_DIR"] = os.path.join(self._tmp.name, "cfg")
        os.environ["VX_VOICE_INPUT_DATA_DIR"] = os.path.join(self._tmp.name, "data")
        os.environ["VX_VOICE_INPUT_STATE_DIR"] = os.path.join(self._tmp.name, "state")

    def tearDown(self) -> None:
        logger.close_logger()
        for k, v in (
            ("VX_VOICE_INPUT_CONFIG_DIR", self._old_cfg),
            ("VX_VOICE_INPUT_DATA_DIR", self._old_data),
            ("VX_VOICE_INPUT_STATE_DIR", self._old_state),
        ):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_default_hotkey_and_silence_voice_commands_config(self) -> None:
        cfg = config_store.load_config()
        self.assertEqual(cfg["global_hotkey"], "<Control><Alt>space")
        self.assertEqual(cfg["silence_timeout_sec"], 60)
        self.assertTrue(cfg["voice_commands"])

        saved = config_store.save_config({"silence_timeout_sec": 30, "voice_commands": False})
        self.assertEqual(saved["silence_timeout_sec"], 30)
        self.assertFalse(saved["voice_commands"])

        # Invalid silence timeout must be ignored.
        saved2 = config_store.save_config({"silence_timeout_sec": 999})
        self.assertEqual(saved2["silence_timeout_sec"], 30)

    def test_hotkey_space_and_macos_parser(self) -> None:
        mods, vk = hotkey.parse_accelerator("<Control><Alt>space")
        self.assertEqual(mods, hotkey.MOD_CONTROL | hotkey.MOD_ALT)
        self.assertEqual(vk, 0x20)

        cg_flags, keycode = hotkey.parse_macos_accelerator("<Control><Alt>space")
        self.assertTrue(cg_flags & (1 << 18))
        self.assertTrue(cg_flags & (1 << 19))
        self.assertEqual(keycode, 49)

    def test_voice_commands_english_and_urdu(self) -> None:
        en = rule_polish.apply_rule_polish(
            "hello world new line how are you question mark new paragraph next block",
            lang_code="en-US",
            voice_commands=True,
        )
        self.assertIn("Hello world\n", en)
        self.assertIn("?", en)
        self.assertIn("\n\n", en)

        ur = rule_polish.apply_rule_polish(
            "آپ کیسے ہیں سوالیہ نشان نئی سطر میں ٹھیک ہوں",
            lang_code="ur-PK",
            voice_commands=True,
        )
        self.assertIn("؟", ur)
        self.assertIn("\n", ur)

        disabled = rule_polish.apply_rule_polish(
            "hello new line world",
            lang_code="en-US",
            voice_commands=False,
        )
        self.assertNotIn("\n", disabled)

    def test_db_schema_version_and_json_backup_roundtrip(self) -> None:
        self.assertEqual(db.get_schema_version(), 1)
        s1 = db.create_session(title="First", content="<div>Hello</div>")
        backup = db.export_all_sessions()
        self.assertEqual(backup["schema_version"], 1)
        self.assertEqual(backup["app_version"], "3.0.0")
        self.assertEqual(len(backup["sessions"]), 1)

        db.clear_all_sessions()
        self.assertEqual(len(db.list_sessions()), 0)

        imported = db.import_backup_sessions(backup["sessions"])
        self.assertEqual(imported, 1)
        restored = db.get_session(s1["id"])
        self.assertIsNotNone(restored)
        self.assertEqual(restored["title"], "First")

    def test_floating_pill_module_and_browser_mode_condition(self) -> None:
        self.assertEqual(
            floating_pill.format_lang_badge({"input_language": "ur-PK", "target_language": "en"}),
            "UR→EN",
        )
        window_src = (APP_ROOT / "backend" / "window.py").read_text(encoding="utf-8")
        self.assertIn("if is_browser_mode:", window_src)
        self.assertNotIn('if is_browser_mode and not cfg.get("api_key"):', window_src)

    def test_owasp_headers_host_guard_and_post_config_key(self) -> None:
        state = server.AppState(auth_token="tok-v30")
        httpd, _actual_state = server.create_server(port=0, state=state)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            # Valid request checks OWASP security headers
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/config",
                headers={"X-VX-Token": "tok-v30"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("Content-Security-Policy", resp.headers)
                self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
                self.assertEqual(resp.headers.get("Referrer-Policy"), "no-referrer")

            # GET /api/config/key must be rejected with 405
            get_key = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/config/key",
                headers={"X-VX-Token": "tok-v30"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(get_key, timeout=5)
            self.assertEqual(ctx.exception.code, 405)
            ctx.exception.close()

            # POST /api/config/key with token succeeds
            post_key = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/config/key",
                data=b"{}",
                headers={"X-VX-Token": "tok-v30", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(post_key, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
                self.assertIn("api_key", body)

            # DNS rebinding Host header rejected with 403
            evil_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/config",
                headers={"X-VX-Token": "tok-v30", "Host": "evil.example.com"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx2:
                urllib.request.urlopen(evil_req, timeout=5)
            self.assertEqual(ctx2.exception.code, 403)
            ctx2.exception.close()
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_frontend_modules_and_wcag_reduced_motion(self) -> None:
        app_dir = APP_ROOT / "app"
        for name in ("sanitize.js", "dialogs.js", "shortcuts.js"):
            self.assertTrue((app_dir / name).is_file(), f"Missing frontend module: {name}")
        css = (app_dir / "styles.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", css)
        html = (app_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="srAnnouncer"', html)
        self.assertIn('id="undoToast"', html)
        self.assertIn("v3.0.1", html)

    def test_msix_store_compliance_and_manifest(self) -> None:
        from backend import paths, updater

        old = os.environ.get("VX_MSIX_PACKAGED")
        try:
            os.environ.pop("VX_MSIX_PACKAGED", None)
            self.assertFalse(paths.is_msix_packaged())
            os.environ["VX_MSIX_PACKAGED"] = "1"
            self.assertTrue(paths.is_msix_packaged())
            res = updater.check_for_updates(force=True)
            self.assertTrue(res.get("managed_by_store"))
            self.assertFalse(res.get("update_available"))
        finally:
            if old is None:
                os.environ.pop("VX_MSIX_PACKAGED", None)
            else:
                os.environ["VX_MSIX_PACKAGED"] = old

        manifest = (ROOT / "packaging" / "windows" / "AppxManifest.xml.in").read_text(encoding="utf-8")
        self.assertIn("windows.startupTask", manifest)
        self.assertIn("runFullTrust", manifest)
        self.assertIn("microphone", manifest)

        spec = (ROOT / "packaging" / "windows" / "vx-voice-input.spec").read_text(encoding="utf-8")
        self.assertIn("upx=False", spec)


if __name__ == "__main__":
    unittest.main()
