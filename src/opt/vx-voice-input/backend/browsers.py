"""Browser detection and dedicated app-window launcher for Browser Mode."""
from __future__ import annotations

import shutil
import subprocess
from typing import Any

from .paths import get_browser_profile_dir

CHROME_CANDIDATES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)
EDGE_CANDIDATES = (
    "microsoft-edge",
    "microsoft-edge-stable",
)


def _find_binary(candidates: tuple[str, ...]) -> str | None:
    for name in candidates:
        resolved = shutil.which(name)
        if resolved:
            return resolved
    return None


def detect_browsers() -> dict[str, dict[str, Any]]:
    chrome_bin = _find_binary(CHROME_CANDIDATES)
    edge_bin = _find_binary(EDGE_CANDIDATES)
    return {
        "chrome": {"installed": bool(chrome_bin), "binary": chrome_bin},
        "edge": {"installed": bool(edge_bin), "binary": edge_bin},
    }


def launch_browser_app(browser: str, url: str) -> subprocess.Popen[bytes]:
    """Launch Chrome or Edge in dedicated --app mode with an isolated profile dir."""
    browsers = detect_browsers()
    key = "edge" if browser == "edge" else "chrome"
    info = browsers.get(key, {})
    binary = info.get("binary")
    if not binary:
        label = "Microsoft Edge" if key == "edge" else "Google Chrome"
        raise FileNotFoundError(f"{label} is not installed or not found on PATH.")

    profile_dir = get_browser_profile_dir(key)
    profile_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        binary,
        f"--app={url}",
        f"--user-data-dir={profile_dir}",
        "--class=vx-voice-input",
        "--window-size=1120,760",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    return subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
