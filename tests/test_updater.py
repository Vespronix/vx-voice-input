"""Unit tests for backend.updater (GitHub Releases stable update checker)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import config_store, diagnostics, updater  # noqa: E402


class TestUpdater(unittest.TestCase):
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

    def test_parse_semver_and_compare(self) -> None:
        self.assertEqual(updater.parse_semver("v2.3.1"), (2, 3, 1))
        self.assertEqual(updater.parse_semver("2.3"), (2, 3, 0))
        self.assertTrue(updater.is_newer_version("v2.3.0", "2.2.0"))
        self.assertFalse(updater.is_newer_version("v2.2.0", "2.2.0"))
        self.assertFalse(updater.is_newer_version("v2.1.9", "2.2.0"))

    def test_stable_release_detected_and_dismissed(self) -> None:
        def fake_get(_url, _headers, _timeout):
            return 200, {
                "tag_name": "v9.9.9",
                "html_url": "https://github.com/vespronix/vx-voice-input/releases/tag/v9.9.9",
                "body": "Stable release notes",
                "draft": False,
                "prerelease": False,
            }

        res = updater.check_for_updates(force=True, _requester=fake_get)
        self.assertTrue(res["checked"])
        self.assertTrue(res["update_available"])
        self.assertFalse(res["dismissed"])
        self.assertEqual(res["latest_version"], "9.9.9")

        config_store.save_config({"dismissed_update_version": "9.9.9"})
        res2 = updater.check_for_updates(force=True, _requester=fake_get)
        self.assertTrue(res2["update_available"])
        self.assertTrue(res2["dismissed"])

    def test_prerelease_ignored(self) -> None:
        def fake_get(_url, _headers, _timeout):
            return 200, {
                "tag_name": "v9.9.9-beta.1",
                "draft": False,
                "prerelease": True,
            }

        res = updater.check_for_updates(force=True, _requester=fake_get)
        self.assertTrue(res["checked"])
        self.assertFalse(res["update_available"])
        self.assertEqual(res["current_version"], diagnostics.APP_VERSION)

    def test_offline_error_handled_safely(self) -> None:
        def fake_fail(_url, _headers, _timeout):
            raise OSError("Network down")

        res = updater.check_for_updates(force=True, _requester=fake_fail)
        self.assertFalse(res["checked"])
        self.assertFalse(res["update_available"])
        self.assertTrue(res["error"])


if __name__ == "__main__":
    unittest.main()
