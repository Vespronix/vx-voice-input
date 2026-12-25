"""Privacy-safe system diagnostics, 7-day rolling logs, and pre-filled mailto: bug reports."""
from __future__ import annotations

import os
import platform
import shutil
import sys
import urllib.parse
from typing import Any

from . import config_store, ibus_setup, logger, secrets_store, text_inject

APP_VERSION = "2.6.0"
SUPPORT_EMAIL = "support@vespronix.com"


def _detect_window_engine() -> str:
    try:
        from PyQt6 import QtWebEngineWidgets  # noqa: F401

        return "PyQt6 WebEngine (Chromium)"
    except Exception:
        pass
    try:
        import gi

        gi.require_version("WebKit2", "4.1")
        from gi.repository import WebKit2  # noqa: F401

        return "GTK3 / WebKit2GTK 4.1 (Fallback)"
    except Exception:
        pass
    return "Unknown"


def collect_debug_info(runtime_mode: str = "native") -> dict[str, Any]:
    """Collect privacy-safe diagnostic metadata (never includes API keys, tokens, or text)."""
    cfg = config_store.load_config()
    ibus_st = ibus_setup.get_ibus_status()
    return {
        "app": "VX Voice Input",
        "publisher": "Vespronix",
        "version": APP_VERSION,
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "session_type": os.environ.get("XDG_SESSION_TYPE", "unknown"),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        "qt_platform": os.environ.get("QT_QPA_PLATFORM", "auto"),
        "window_engine": _detect_window_engine(),
        "runtime_mode": runtime_mode,
        "configured_mode": cfg.get("mode", "api"),
        "transcribe_model": cfg.get("transcribe_model", "auto"),
        "translate_model": cfg.get("translate_model", "auto"),
        "injection_mode": cfg.get("injection_mode", "auto"),
        "secret_backend": secrets_store.get_storage_backend(),
        "ibus_socket_active": text_inject.is_ibus_available(),
        "ibus_registered": ibus_st.get("engine_registered", False),
        "ibus_gnome_source": ibus_st.get("gnome_source_added", False),
        "ibus_current_engine": ibus_st.get("current_engine", ""),
        "ydotool_installed": bool(shutil.which("ydotool")),
        "wl_copy_installed": bool(shutil.which("wl-copy")),
        "xdotool_installed": bool(shutil.which("xdotool")),
        "has_api_key": bool(cfg.get("api_key")),
    }


def _format_header(runtime_mode: str = "native") -> str:
    info = collect_debug_info(runtime_mode=runtime_mode)
    lines = [
        f"VX Voice Input Diagnostics (v{info['version']})",
        f"Publisher: {info['publisher']}",
        f"OS: {info['os']}",
        f"Python: {info['python']}",
        f"Session: {info['session_type']} | Desktop: {info['desktop']} | Qt: {info['qt_platform']}",
        f"Window Engine: {info['window_engine']}",
        f"Mode: {info['configured_mode']} (runtime: {info['runtime_mode']})",
        f"Models: STT={info['transcribe_model']}, Translate={info['translate_model']}",
        f"Text Injection: {info['injection_mode']} (IBus={info['ibus_socket_active']}, ydotool={info['ydotool_installed']}, wl-copy={info['wl_copy_installed']}, xdotool={info['xdotool_installed']})",
        f"Secret Storage: {info['secret_backend']} | API Key Configured: {info['has_api_key']}",
    ]
    return "\n".join(lines)


def format_debug_report(runtime_mode: str = "native") -> str:
    """Format diagnostics + full rolling 7-day sanitized logs for Copy Debug Info."""
    header = _format_header(runtime_mode=runtime_mode)
    logs = logger.read_all_7day_logs()
    return f"{header}\n\n--- Rolling 7-Day Diagnostic Logs (Redacted) ---\n{logs}"


def build_bug_report_mailto(runtime_mode: str = "native") -> str:
    """Generate a pre-filled mailto:support@vespronix.com URL with recent errors & events."""
    subject = f"[VX Voice Input v{APP_VERSION}] Bug Report"
    header = _format_header(runtime_mode=runtime_mode)
    summary = logger.read_recent_summary(max_events=25, max_errors=15, max_chars=950)
    body = (
        "Please describe what happened (optional):\n\n"
        "--- System Diagnostics ---\n"
        f"{header}\n\n"
        "--- Recent Activity & Errors ---\n"
        f"{summary}\n\n"
        "(Full 7-day logs were also copied to your clipboard — paste here if needed.)\n"
    )
    query = urllib.parse.urlencode(
        {"subject": subject, "body": body},
        quote_via=urllib.parse.quote,
    )
    return f"mailto:{SUPPORT_EMAIL}?{query}"
