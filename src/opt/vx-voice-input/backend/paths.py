"""OS-native directory resolution for VX Voice Input (XDG / APPDATA / HIG)."""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from platformdirs import PlatformDirs

APP_NAME = "vx-voice-input"
APP_AUTHOR = "Vespronix"

_DIRS = PlatformDirs(appname=APP_NAME, appauthor=APP_AUTHOR)


def get_config_dir() -> Path:
    """Return OS-native configuration directory (overridable for testing)."""
    override = os.environ.get("VX_VOICE_INPUT_CONFIG_DIR")
    if override:
        return Path(override)
    return Path(_DIRS.user_config_dir)


def get_data_dir() -> Path:
    """Return OS-native user data directory (overridable for testing)."""
    override = os.environ.get("VX_VOICE_INPUT_DATA_DIR")
    if override:
        return Path(override)
    return Path(_DIRS.user_data_dir)


def get_cache_dir() -> Path:
    """Return OS-native cache directory."""
    override = os.environ.get("VX_VOICE_INPUT_CACHE_DIR")
    if override:
        return Path(override)
    return Path(_DIRS.user_cache_dir)


def get_state_dir() -> Path:
    """Return OS-native state/logs directory."""
    override = os.environ.get("VX_VOICE_INPUT_STATE_DIR")
    if override:
        return Path(override)
    return Path(_DIRS.user_state_dir)


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


def get_history_db_path() -> Path:
    return get_data_dir() / "history.db"


def get_browser_profile_dir(browser: str) -> Path:
    safe_name = "edge" if browser == "edge" else "chrome"
    return get_cache_dir() / f"browser-profile-{safe_name}"


def ensure_app_dirs() -> None:
    """Create all OS-native application directories if they do not exist."""
    for path in (get_config_dir(), get_data_dir(), get_cache_dir(), get_state_dir()):
        path.mkdir(parents=True, exist_ok=True)


def is_msix_packaged() -> bool:
    """Return True when running inside a Windows MSIX / Microsoft Store package."""
    if os.environ.get("VX_MSIX_PACKAGED") == "1":
        return True
    if sys.platform != "win32":
        return False
    try:
        length = ctypes.c_uint32(0)
        rc = ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None)
        # APPMODEL_ERROR_NO_PACKAGE == 15700
        return rc != 15700
    except Exception:
        return False
