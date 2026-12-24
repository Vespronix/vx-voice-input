"""OS-native secret storage for Gemini API key (libsecret / Win32 DPAPI / macOS Keychain / 0600)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

from .paths import ensure_app_dirs, get_config_dir

_SCHEMA_NAME = "com.vespronix.vx-voice-input"
_ATTR_KEY = "account"
_ATTR_VAL = "gemini-api-key"
_LABEL = "VX Voice Input — Gemini API Key"
_MACOS_SERVICE = "com.vespronix.vx-voice-input"
_MACOS_ACCOUNT = "gemini-api-key"


def _keyring_disabled() -> bool:
    return os.environ.get("VX_VOICE_INPUT_DISABLE_KEYRING", "").strip() == "1"


def _load_libsecret():
    if _keyring_disabled() or not sys.platform.startswith("linux"):
        return None
    try:
        import gi

        gi.require_version("Secret", "1")
        from gi.repository import Secret

        schema = Secret.Schema.new(
            _SCHEMA_NAME,
            Secret.SchemaFlags.NONE,
            {_ATTR_KEY: Secret.SchemaAttributeType.STRING},
        )
        return Secret, schema
    except Exception:
        return None


def _dpapi_path():
    return get_config_dir() / "secret.dpapi"


def _dpapi_protect(data: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    in_blob = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "VX Voice Input",
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    in_blob = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)


def get_storage_backend() -> str:
    """Return active OS keyring backend name or 'config_0600' fallback."""
    if _keyring_disabled():
        return "config_0600"
    if sys.platform == "win32":
        return "win_dpapi"
    if sys.platform == "darwin" and shutil.which("security"):
        return "macos_keychain"
    if _load_libsecret() is not None:
        return "libsecret"
    return "config_0600"


def store_api_key(api_key: str) -> bool:
    """Store API key in OS-native secure storage. Returns True when stored securely."""
    clean = (api_key or "").strip()
    if not clean:
        delete_api_key()
        return False
    if _keyring_disabled():
        return False

    if sys.platform == "win32":
        try:
            ensure_app_dirs()
            encrypted = _dpapi_protect(clean.encode("utf-8"))
            _dpapi_path().write_bytes(encrypted)
            return True
        except Exception:
            return False

    if sys.platform == "darwin":
        sec = shutil.which("security")
        if not sec:
            return False
        try:
            proc = subprocess.run(
                [sec, "add-generic-password", "-U", "-s", _MACOS_SERVICE, "-a", _MACOS_ACCOUNT, "-w", clean],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return proc.returncode == 0
        except Exception:
            return False

    loaded = _load_libsecret()
    if loaded is None:
        return False
    Secret, schema = loaded
    try:
        return bool(
            Secret.password_store_sync(
                schema,
                {_ATTR_KEY: _ATTR_VAL},
                Secret.COLLECTION_DEFAULT,
                _LABEL,
                clean,
                None,
            )
        )
    except Exception:
        return False


def load_api_key() -> str:
    """Retrieve API key from OS-native secure storage, or '' if unavailable/missing."""
    if _keyring_disabled():
        return ""

    if sys.platform == "win32":
        path = _dpapi_path()
        if not path.exists():
            return ""
        try:
            return _dpapi_unprotect(path.read_bytes()).decode("utf-8").strip()
        except Exception:
            return ""

    if sys.platform == "darwin":
        sec = shutil.which("security")
        if not sec:
            return ""
        try:
            proc = subprocess.run(
                [sec, "find-generic-password", "-s", _MACOS_SERVICE, "-a", _MACOS_ACCOUNT, "-w"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return (proc.stdout or "").strip() if proc.returncode == 0 else ""
        except Exception:
            return ""

    loaded = _load_libsecret()
    if loaded is None:
        return ""
    Secret, schema = loaded
    try:
        val = Secret.password_lookup_sync(schema, {_ATTR_KEY: _ATTR_VAL}, None)
        return (val or "").strip()
    except Exception:
        return ""


def delete_api_key() -> bool:
    """Remove API key from OS-native secure storage."""
    if _keyring_disabled():
        return False

    if sys.platform == "win32":
        path = _dpapi_path()
        try:
            if path.exists():
                path.unlink()
            return True
        except OSError:
            return False

    if sys.platform == "darwin":
        sec = shutil.which("security")
        if not sec:
            return False
        try:
            proc = subprocess.run(
                [sec, "delete-generic-password", "-s", _MACOS_SERVICE, "-a", _MACOS_ACCOUNT],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return proc.returncode == 0
        except Exception:
            return False

    loaded = _load_libsecret()
    if loaded is None:
        return False
    Secret, schema = loaded
    try:
        return bool(Secret.password_clear_sync(schema, {_ATTR_KEY: _ATTR_VAL}, None))
    except Exception:
        return False
