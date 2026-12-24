"""Unit tests for backend.ibus_setup (GNOME Input Sources & engine switching)."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import ibus_setup  # noqa: E402


class TestIbusSetup(unittest.TestCase):
    def test_parse_and_format_sources(self) -> None:
        raw = "[('xkb', 'us'), ('xkb', 'pk')]"
        parsed = ibus_setup._parse_gsettings_sources(raw)
        self.assertEqual(parsed, [("xkb", "us"), ("xkb", "pk")])
        parsed.append(("ibus", "vx-voice-input"))
        self.assertEqual(
            ibus_setup._format_gsettings_sources(parsed),
            "[('xkb', 'us'), ('xkb', 'pk'), ('ibus', 'vx-voice-input')]",
        )

    def test_ensure_ibus_registered_adds_gnome_source(self) -> None:
        calls: list[list[str]] = []

        def fake_which(name: str) -> str | None:
            return f"/usr/bin/{name}" if name in ("ibus", "gsettings") else None

        def fake_run(args, **_kwargs):
            calls.append(list(args))
            if args[:2] == ["/usr/bin/ibus", "list-engine"]:
                return subprocess.CompletedProcess(args, 0, stdout="  vx-voice-input - VX Voice Input\n", stderr="")
            if args[:4] == ["/usr/bin/gsettings", "get", ibus_setup.GNOME_SCHEMA, "sources"]:
                return subprocess.CompletedProcess(args, 0, stdout="[('xkb', 'us'), ('xkb', 'pk')]\n", stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        ok, msg = ibus_setup.ensure_ibus_registered(_which=fake_which, _runner=fake_run)
        self.assertTrue(ok, msg)
        set_calls = [c for c in calls if len(c) >= 4 and c[:4] == ["/usr/bin/gsettings", "set", ibus_setup.GNOME_SCHEMA, "sources"]]
        self.assertEqual(len(set_calls), 1)
        self.assertIn("('ibus', 'vx-voice-input')", set_calls[0][4])

    def test_activate_and_restore_engine(self) -> None:
        calls: list[list[str]] = []

        def fake_which(name: str) -> str | None:
            return f"/usr/bin/{name}" if name in ("ibus", "gsettings") else None

        def fake_run(args, **_kwargs):
            calls.append(list(args))
            if args[:2] == ["/usr/bin/ibus", "list-engine"]:
                return subprocess.CompletedProcess(args, 0, stdout="  vx-voice-input - VX Voice Input\n", stderr="")
            if args == ["/usr/bin/ibus", "engine"]:
                return subprocess.CompletedProcess(args, 0, stdout="xkb:us::eng\n", stderr="")
            if args[:4] == ["/usr/bin/gsettings", "get", ibus_setup.GNOME_SCHEMA, "sources"]:
                return subprocess.CompletedProcess(args, 0, stdout="[('xkb', 'us'), ('ibus', 'vx-voice-input')]\n", stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        prev = ibus_setup.activate_for_dictation(
            wait_seconds=0.1,
            _which=fake_which,
            _runner=fake_run,
            _socket_check=lambda: True,
        )
        self.assertEqual(prev, "xkb:us::eng")
        self.assertIn(["/usr/bin/ibus", "engine", "vx-voice-input"], calls)

        ibus_setup.restore_engine(prev, _which=fake_which, _runner=fake_run)
        self.assertIn(["/usr/bin/ibus", "engine", "xkb:us::eng"], calls)


if __name__ == "__main__":
    unittest.main()
