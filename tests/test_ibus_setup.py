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

    def test_ensure_ibus_registered_removes_legacy_gnome_source_and_never_adds(self) -> None:
        # Case A: legacy ('ibus', 'vx-voice-input') entry must be removed from GNOME taskbar list.
        calls_a: list[list[str]] = []

        def fake_which(name: str) -> str | None:
            return f"/usr/bin/{name}" if name in ("ibus", "gsettings") else None

        def fake_run_a(args, **_kwargs):
            calls_a.append(list(args))
            if args[:2] == ["/usr/bin/ibus", "list-engine"]:
                return subprocess.CompletedProcess(args, 0, stdout="  vx-voice-input - VX Voice Input\n", stderr="")
            if args[:4] == ["/usr/bin/gsettings", "get", ibus_setup.GNOME_SCHEMA, "sources"]:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    stdout="[('xkb', 'us'), ('xkb', 'pk'), ('ibus', 'vx-voice-input')]\n",
                    stderr="",
                )
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        ok_a, msg_a = ibus_setup.ensure_ibus_registered(_which=fake_which, _runner=fake_run_a)
        self.assertTrue(ok_a, msg_a)
        set_calls_a = [
            c for c in calls_a if len(c) >= 4 and c[:4] == ["/usr/bin/gsettings", "set", ibus_setup.GNOME_SCHEMA, "sources"]
        ]
        self.assertEqual(len(set_calls_a), 1)
        self.assertEqual(set_calls_a[0][4], "[('xkb', 'us'), ('xkb', 'pk')]")

        # Case B: clean sources list must NOT be modified at all.
        calls_b: list[list[str]] = []

        def fake_run_b(args, **_kwargs):
            calls_b.append(list(args))
            if args[:2] == ["/usr/bin/ibus", "list-engine"]:
                return subprocess.CompletedProcess(args, 0, stdout="  vx-voice-input - VX Voice Input\n", stderr="")
            if args[:4] == ["/usr/bin/gsettings", "get", ibus_setup.GNOME_SCHEMA, "sources"]:
                return subprocess.CompletedProcess(args, 0, stdout="[('xkb', 'us'), ('xkb', 'pk')]\n", stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        ok_b, msg_b = ibus_setup.ensure_ibus_registered(_which=fake_which, _runner=fake_run_b)
        self.assertTrue(ok_b, msg_b)
        set_calls_b = [
            c for c in calls_b if len(c) >= 4 and c[:4] == ["/usr/bin/gsettings", "set", ibus_setup.GNOME_SCHEMA, "sources"]
        ]
        self.assertEqual(set_calls_b, [])

    def test_activate_and_restore_engine(self) -> None:
        calls: list[list[str]] = []
        state = {"sources": "[('xkb', 'us'), ('xkb', 'pk')]"}

        def fake_which(name: str) -> str | None:
            return f"/usr/bin/{name}" if name in ("ibus", "gsettings") else None

        def fake_run(args, **_kwargs):
            calls.append(list(args))
            if args[:2] == ["/usr/bin/ibus", "list-engine"]:
                return subprocess.CompletedProcess(args, 0, stdout="  vx-voice-input - VX Voice Input\n", stderr="")
            if args == ["/usr/bin/ibus", "engine"]:
                return subprocess.CompletedProcess(args, 0, stdout="xkb:us::eng\n", stderr="")
            if args[:4] == ["/usr/bin/gsettings", "get", ibus_setup.GNOME_SCHEMA, "sources"]:
                return subprocess.CompletedProcess(args, 0, stdout=state["sources"] + "\n", stderr="")
            if args[:4] == ["/usr/bin/gsettings", "set", ibus_setup.GNOME_SCHEMA, "sources"]:
                state["sources"] = args[4]
                return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        prev = ibus_setup.activate_for_dictation(
            wait_seconds=0.1,
            _which=fake_which,
            _runner=fake_run,
            _socket_check=lambda: True,
        )
        self.assertEqual(prev, "xkb:us::eng")
        self.assertIn("('ibus', 'vx-voice-input')", state["sources"])
        self.assertIn(["/usr/bin/ibus", "engine", "vx-voice-input"], calls)

        ibus_setup.restore_engine(prev, _which=fake_which, _runner=fake_run)
        self.assertIn(["/usr/bin/ibus", "engine", "xkb:us::eng"], calls)
        self.assertEqual(state["sources"], "[('xkb', 'us'), ('xkb', 'pk')]")


if __name__ == "__main__":
    unittest.main()
