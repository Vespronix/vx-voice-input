"""Cross-platform browser detection and dedicated app-window launcher for Browser Mode."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from .paths import get_browser_profile_dir

LINUX_CHROME_CANDIDATES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)
LINUX_EDGE_CANDIDATES = (
    "microsoft-edge",
    "microsoft-edge-stable",
)


def _find_linux_binary(candidates: tuple[str, ...], which_fn: Callable[[str], str | None]) -> str | None:
    for name in candidates:
        resolved = which_fn(name)
        if resolved:
            return resolved
    return None


def _win_registry_app_path(exe_name: str) -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        subkey = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}"
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    val, _ = winreg.QueryValueEx(key, "")
                    if val and os.path.exists(str(val)):
                        return str(val)
            except OSError:
                continue
    except Exception:
        pass
    return None


def _find_windows_binary(
    exe_name: str,
    rel_paths: tuple[str, ...],
    which_fn: Callable[[str], str | None],
    exists_fn: Callable[[str], bool],
) -> str | None:
    resolved = which_fn(exe_name) or which_fn(Path(exe_name).stem)
    if resolved:
        return resolved

    reg_path = _win_registry_app_path(exe_name)
    if reg_path and exists_fn(reg_path):
        return reg_path

    roots = [
        os.environ.get("PROGRAMFILES", r"C:\Program Files"),
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    for root in roots:
        if not root:
            continue
        for rel in rel_paths:
            candidate = os.path.join(root, rel)
            if exists_fn(candidate):
                return candidate
    return None


def _find_macos_binary(
    app_paths: tuple[str, ...],
    exists_fn: Callable[[str], bool],
) -> str | None:
    home = str(Path.home())
    for p in app_paths:
        full = p.replace("~", home)
        if exists_fn(full):
            return full
    return None


def detect_browsers(
    _platform: str | None = None,
    _which: Callable[[str], str | None] | None = None,
    _exists: Callable[[str], bool] | None = None,
) -> dict[str, dict[str, Any]]:
    """Detect Google Chrome and Microsoft Edge across Linux, Windows, and macOS."""
    plat = _platform or sys.platform
    which_fn = _which or shutil.which
    exists_fn = _exists or os.path.exists

    if plat == "win32":
        chrome_bin = _find_windows_binary(
            "chrome.exe",
            (r"Google\Chrome\Application\chrome.exe",),
            which_fn,
            exists_fn,
        )
        edge_bin = _find_windows_binary(
            "msedge.exe",
            (r"Microsoft\Edge\Application\msedge.exe",),
            which_fn,
            exists_fn,
        )
    elif plat == "darwin":
        chrome_bin = _find_macos_binary(
            (
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            ),
            exists_fn,
        )
        edge_bin = _find_macos_binary(
            (
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "~/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            ),
            exists_fn,
        )
        safari_bin = "/Applications/Safari.app" if exists_fn("/Applications/Safari.app") else None
        return {
            "chrome": {"installed": bool(chrome_bin), "binary": chrome_bin},
            "edge": {"installed": bool(edge_bin), "binary": edge_bin},
            "safari": {"installed": bool(safari_bin), "binary": safari_bin},
        }
    else:
        chrome_bin = _find_linux_binary(LINUX_CHROME_CANDIDATES, which_fn)
        edge_bin = _find_linux_binary(LINUX_EDGE_CANDIDATES, which_fn)

    return {
        "chrome": {"installed": bool(chrome_bin), "binary": chrome_bin},
        "edge": {"installed": bool(edge_bin), "binary": edge_bin},
        "safari": {"installed": False, "binary": None},
    }


def launch_browser_app(browser: str, url: str) -> subprocess.Popen[bytes]:
    """Launch Chrome, Edge, or macOS Safari in dedicated window with isolated profile dir."""
    browsers = detect_browsers()
    key = browser if browser in ("chrome", "edge", "safari") else "chrome"
    if key == "safari" and sys.platform == "darwin":
        return subprocess.Popen(
            ["open", "-a", "Safari", url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    info = browsers.get(key, {})
    binary = info.get("binary")
    if not binary:
        label = "Microsoft Edge" if key == "edge" else ("Safari" if key == "safari" else "Google Chrome")
        raise FileNotFoundError(f"{label} is not installed or not found on this system.")

    profile_dir = get_browser_profile_dir(key)
    profile_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        binary,
        f"--app={url}",
        f"--user-data-dir={profile_dir}",
        "--window-size=1120,760",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    if sys.platform.startswith("linux"):
        cmd.append("--class=vx-voice-input")

    popen_kwargs: dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    else:
        popen_kwargs["start_new_session"] = True

    return subprocess.Popen(cmd, **popen_kwargs)
