"""Cross-platform autostart manager (Linux XDG, Windows Run registry, macOS LaunchAgent)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import paths

AUTOSTART_FILENAME = "vx-voice-input.desktop"
MACOS_LABEL = "com.vespronix.vx-voice-input"
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WIN_VALUE_NAME = "VXVoiceInput"

DESKTOP_ENTRY_CONTENT = """[Desktop Entry]
Type=Application
Name=VX Voice Input
Comment=Speak in any language, write in any language.
Exec=vx-voice-input --background
Icon=vx-voice-input
Terminal=false
Categories=Utility;Accessibility;AudioVideo;
X-GNOME-Autostart-enabled=true
"""


def get_autostart_dir() -> Path:
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    if xdg_config:
        return Path(xdg_config) / "autostart"
    return Path.home() / ".config" / "autostart"


def get_autostart_path() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{MACOS_LABEL}.plist"
    return get_autostart_dir() / AUTOSTART_FILENAME


def _build_macos_plist() -> str:
    exe = sys.executable if getattr(sys, "frozen", False) else sys.executable
    if getattr(sys, "frozen", False):
        prog_args = f"    <string>{exe}</string>\n    <string>--background</string>"
    else:
        launcher = Path(__file__).resolve().parent.parent / "launcher.py"
        prog_args = (
            f"    <string>{exe}</string>\n"
            f"    <string>{launcher}</string>\n"
            "    <string>--background</string>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        "<dict>\n"
        f"  <key>Label</key><string>{MACOS_LABEL}</string>\n"
        "  <key>ProgramArguments</key>\n"
        "  <array>\n"
        f"{prog_args}\n"
        "  </array>\n"
        "  <key>RunAtLoad</key><true/>\n"
        "  <key>KeepAlive</key><false/>\n"
        "</dict>\n"
        "</plist>\n"
    )


def _win_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --background'
    launcher = Path(__file__).resolve().parent.parent / "launcher.py"
    return f'"{sys.executable}" "{launcher}" --background'


def is_autostart_enabled() -> bool:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_READ) as key:
                winreg.QueryValueEx(key, WIN_VALUE_NAME)
                return True
        except Exception:
            return False
    return get_autostart_path().exists()


def set_autostart(enabled: bool) -> bool:
    if sys.platform == "win32":
        if paths.is_msix_packaged():
            # MSIX uses <desktop:StartupTask> managed by Windows Settings -> Apps -> Startup.
            return bool(enabled)
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                if enabled:
                    winreg.SetValueEx(key, WIN_VALUE_NAME, 0, winreg.REG_SZ, _win_command())
                    return True
                try:
                    winreg.DeleteValue(key, WIN_VALUE_NAME)
                except FileNotFoundError:
                    pass
                return False
        except Exception:
            return False

    path = get_autostart_path()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        content = _build_macos_plist() if sys.platform == "darwin" else DESKTOP_ENTRY_CONTENT
        path.write_text(content, encoding="utf-8")
        if os.name == "posix":
            os.chmod(path, 0o644)
        return True
    try:
        if path.exists():
            path.unlink()
    except OSError:
        return False
    return False
