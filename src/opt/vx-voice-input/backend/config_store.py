"""Persistent local configuration store with OS keyring (libsecret) and 0600 fallback."""
from __future__ import annotations

import json
import os
import tempfile
import threading
from typing import Any

from . import autostart, secrets_store
from .paths import ensure_app_dirs, get_config_path

VALID_MODES = ("browser", "api")
VALID_BROWSERS = ("chrome", "edge", "safari")
VALID_TRANSCRIBE_MODELS = (
    "auto",
    "gemini-transcribe-live-1",
    "gemini-3.5-transcribe-live",
)
VALID_TRANSLATE_MODELS = (
    "auto",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)
VALID_THEMES = ("system", "light", "dark")
VALID_UI_LANGUAGES = ("en", "ur")
VALID_INJECTION_MODES = ("auto", "ibus", "clipboard")
VALID_SILENCE_TIMEOUTS = (0, 30, 60, 120)

DEFAULT_CONFIG: dict[str, Any] = {
    "setup_completed": False,
    "mode": "api",
    "browser": "chrome",
    "transcribe_model": "auto",
    "translate_model": "auto",
    "api_key": "",
    "theme": "system",
    "ui_language": "en",
    "sidebar_collapsed": False,
    "font_size": 15,
    "input_language": "ur-PK",
    "target_language": "none",
    "smart_polish": True,
    "voice_commands": True,
    "audio_device": "default",
    "audio_chime": True,
    "silence_timeout_sec": 60,
    "injection_mode": "auto",
    "overlay_enabled": True,
    "save_floating_history": True,
    "autostart": True,
    "global_hotkey": "<Control><Alt>space",
    "auto_check_updates": True,
    "dismissed_update_version": "",
    "last_update_check": 0,
    "custom_dictionary": [],
    "pill_x": None,
    "pill_y": None,
    "window_w": None,
    "window_h": None,
}

_LOCK = threading.Lock()


def _sanitize_updates(updates: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    merged = dict(current)

    for bool_key in (
        "setup_completed",
        "sidebar_collapsed",
        "overlay_enabled",
        "smart_polish",
        "voice_commands",
        "audio_chime",
        "save_floating_history",
        "autostart",
        "auto_check_updates",
    ):
        if bool_key in updates:
            merged[bool_key] = bool(updates[bool_key])

    if "mode" in updates and updates["mode"] in VALID_MODES:
        merged["mode"] = updates["mode"]

    if "browser" in updates and updates["browser"] in VALID_BROWSERS:
        merged["browser"] = updates["browser"]

    if "transcribe_model" in updates and updates["transcribe_model"] in VALID_TRANSCRIBE_MODELS:
        merged["transcribe_model"] = updates["transcribe_model"]

    if "translate_model" in updates and updates["translate_model"] in VALID_TRANSLATE_MODELS:
        merged["translate_model"] = updates["translate_model"]

    if "theme" in updates and updates["theme"] in VALID_THEMES:
        merged["theme"] = updates["theme"]

    if "ui_language" in updates and updates["ui_language"] in VALID_UI_LANGUAGES:
        merged["ui_language"] = updates["ui_language"]

    if "injection_mode" in updates and updates["injection_mode"] in VALID_INJECTION_MODES:
        merged["injection_mode"] = updates["injection_mode"]

    if "silence_timeout_sec" in updates:
        try:
            st_val = int(updates["silence_timeout_sec"])
            if st_val in VALID_SILENCE_TIMEOUTS:
                merged["silence_timeout_sec"] = st_val
        except (TypeError, ValueError):
            pass

    if "font_size" in updates:
        try:
            merged["font_size"] = max(12, min(48, int(updates["font_size"])))
        except (TypeError, ValueError):
            pass

    for coord in ("pill_x", "pill_y"):
        if coord in updates:
            val = updates[coord]
            if val is None:
                merged[coord] = None
            else:
                try:
                    merged[coord] = int(val)
                except (TypeError, ValueError):
                    pass

    for dim, min_val in (("window_w", 640), ("window_h", 480)):
        if dim in updates:
            val = updates[dim]
            if val is None:
                merged[dim] = None
            else:
                try:
                    merged[dim] = max(min_val, int(val))
                except (TypeError, ValueError):
                    pass

    for str_key in ("input_language", "target_language", "audio_device"):
        if str_key in updates and isinstance(updates[str_key], str):
            val = updates[str_key].strip()
            if val:
                merged[str_key] = val

    if "global_hotkey" in updates and isinstance(updates["global_hotkey"], str):
        hk = updates["global_hotkey"].strip()
        if hk and len(hk) <= 64:
            merged["global_hotkey"] = hk

    if "dismissed_update_version" in updates and isinstance(updates["dismissed_update_version"], str):
        merged["dismissed_update_version"] = updates["dismissed_update_version"].strip()

    if "last_update_check" in updates:
        try:
            merged["last_update_check"] = max(0, int(updates["last_update_check"]))
        except (TypeError, ValueError):
            pass

    if "custom_dictionary" in updates:
        raw_dict = updates["custom_dictionary"]
        terms: list[str] = []
        if isinstance(raw_dict, list):
            for item in raw_dict:
                if isinstance(item, str) and item.strip():
                    terms.append(item.strip())
        elif isinstance(raw_dict, str):
            for part in raw_dict.replace("\n", ",").split(","):
                if part.strip():
                    terms.append(part.strip())
        seen: set[str] = set()
        deduped: list[str] = []
        for term in terms:
            key_lower = term.lower()
            if key_lower not in seen:
                seen.add(key_lower)
                deduped.append(term)
        merged["custom_dictionary"] = deduped[:200]

    if "api_key" in updates and updates["api_key"] is not None:
        if isinstance(updates["api_key"], str):
            merged["api_key"] = updates["api_key"].strip()

    return merged


def _apply_secure_permissions(path: str) -> None:
    if os.name == "posix":
        os.chmod(path, 0o600)


def _read_raw_file() -> dict[str, Any]:
    config_path = get_config_path()
    if not config_path.exists():
        return dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return dict(DEFAULT_CONFIG)
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_CONFIG)
    return _sanitize_updates(raw, DEFAULT_CONFIG)


def _write_raw_file(data: dict[str, Any]) -> None:
    config_path = get_config_path()
    fd, tmp_path = tempfile.mkstemp(
        prefix=".config-",
        suffix=".tmp",
        dir=str(config_path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        _apply_secure_permissions(tmp_path)
        os.replace(tmp_path, config_path)
        _apply_secure_permissions(str(config_path))
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def load_config() -> dict[str, Any]:
    """Load configuration merged with defaults and resolve API key from OS keyring."""
    ensure_app_dirs()
    with _LOCK:
        merged = _read_raw_file()
    keyring_key = secrets_store.load_api_key()
    if keyring_key:
        merged["api_key"] = keyring_key
    return merged


def save_config(updates: dict[str, Any]) -> dict[str, Any]:
    """Atomically validate and persist config; store api_key in libsecret when available."""
    ensure_app_dirs()
    with _LOCK:
        current = _read_raw_file()
        existing_keyring = secrets_store.load_api_key()
        if existing_keyring:
            current["api_key"] = existing_keyring

        merged = _sanitize_updates(updates, current)
        api_key_val = merged.get("api_key", "") or ""
        on_disk = dict(merged)

        if "api_key" in updates:
            if api_key_val:
                stored_in_keyring = secrets_store.store_api_key(api_key_val)
                if stored_in_keyring:
                    on_disk["api_key"] = ""
            else:
                secrets_store.delete_api_key()
                on_disk["api_key"] = ""
        elif existing_keyring:
            # Keep secret out of plaintext config.json while keyring holds it.
            on_disk["api_key"] = ""

        _write_raw_file(on_disk)
        if "autostart" in updates:
            try:
                autostart.set_autostart(bool(merged.get("autostart", False)))
            except Exception:
                pass
        return merged


def reset_config(clear_api_key: bool = False) -> dict[str, Any]:
    """Reset settings back to defaults, optionally clearing the saved API key."""
    ensure_app_dirs()
    with _LOCK:
        current = _read_raw_file()
        keep_key = ""
        if not clear_api_key:
            keep_key = secrets_store.load_api_key() or current.get("api_key", "")
        fresh = dict(DEFAULT_CONFIG)
        fresh["api_key"] = keep_key
        on_disk = dict(fresh)
        if clear_api_key:
            secrets_store.delete_api_key()
            on_disk["api_key"] = ""
        elif secrets_store.load_api_key():
            on_disk["api_key"] = ""
        _write_raw_file(on_disk)
        try:
            autostart.set_autostart(bool(fresh.get("autostart", True)))
        except Exception:
            pass
        return fresh


def get_platform_id() -> str:
    import sys

    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def get_public_config(config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a JSON-safe config dict with api_key redacted."""
    cfg = config if config is not None else load_config()
    api_key = cfg.get("api_key", "") or ""
    public = {k: v for k, v in cfg.items() if k != "api_key"}
    public["has_api_key"] = bool(api_key)
    public["api_key_hint"] = f"...{api_key[-4:]}" if len(api_key) >= 4 else ""
    public["secret_backend"] = secrets_store.get_storage_backend()
    public["platform"] = get_platform_id()
    return public
