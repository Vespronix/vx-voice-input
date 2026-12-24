"""Official-first text input: Linux IBus direct commit + safe Clipboard-Restore fallback."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from typing import Callable

from .paths import get_state_dir


def _ibus_socket_path():
    return get_state_dir() / "ibus.sock"


def is_ibus_available() -> bool:
    sock_path = _ibus_socket_path()
    return sock_path.exists()


def _send_ibus(action: str, text: str) -> bool:
    sock_path = _ibus_socket_path()
    if not sock_path.exists():
        return False
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(0.8)
    try:
        sock.connect(str(sock_path))
        payload = json.dumps({"action": action, "text": text}).encode("utf-8")
        sock.sendall(payload)
        resp = sock.recv(1024).decode("utf-8", errors="replace")
        return '"ok":true' in resp or '"ok": true' in resp
    except OSError:
        return False
    finally:
        sock.close()


def send_ibus_preedit(text: str) -> bool:
    """Send live provisional pre-edit text directly to the active cursor via IBus."""
    return _send_ibus("preedit", text)


def try_ibus_commit(text: str) -> bool:
    """Commit final text directly at the cursor via official IBus IME (zero clipboard)."""
    if not text:
        return False
    return _send_ibus("commit", text)


def _try_windows_sendinput(text: str) -> bool:
    """Direct zero-clipboard Unicode typing on Windows via Win32 SendInput (KEYEVENTF_UNICODE)."""
    if sys.platform != "win32" or not text:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        INPUT_KEYBOARD = 1
        KEYEVENTF_KEYUP = 0x0002
        KEYEVENTF_UNICODE = 0x0004
        ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", wintypes.WORD),
                ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR),
            ]

        class _INPUT_UNION(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

        utf16 = text.encode("utf-16-le")
        events: list[INPUT] = []
        for idx in range(0, len(utf16), 2):
            unit = int.from_bytes(utf16[idx : idx + 2], "little")
            down = INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0)))
            up = INPUT(
                type=INPUT_KEYBOARD,
                union=_INPUT_UNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)),
            )
            events.extend((down, up))

        arr = (INPUT * len(events))(*events)
        sent = ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))
        return sent == len(events)
    except Exception:
        return False


def _try_macos_paste() -> bool:
    """Trigger Cmd+V on macOS via System Events (requires Accessibility permission)."""
    if sys.platform != "darwin":
        return False
    osascript = shutil.which("osascript")
    if not osascript:
        return False
    try:
        proc = subprocess.run(
            [osascript, "-e", 'tell application "System Events" to keystroke "v" using command down'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _read_clipboard(qt_clipboard=None) -> str | None:
    if qt_clipboard is not None:
        try:
            return str(qt_clipboard.text() or "")
        except Exception:
            pass
    wl_paste = shutil.which("wl-paste")
    if wl_paste:
        try:
            proc = subprocess.run([wl_paste, "--no-newline"], capture_output=True, text=True, timeout=2)
            if proc.returncode == 0:
                return proc.stdout
        except Exception:
            pass
    return None


def copy_to_clipboard(text: str, qt_clipboard=None) -> bool:
    """Copy UTF-8 text to Wayland (wl-copy) and/or Qt/X11 clipboards."""
    clean = (text or "").strip()
    if not clean:
        return False

    copied = False
    session_type = (os.environ.get("XDG_SESSION_TYPE") or "").lower()

    if session_type == "wayland":
        wl_copy = shutil.which("wl-copy")
        if wl_copy:
            try:
                subprocess.run([wl_copy], input=clean.encode("utf-8"), check=True, timeout=3)
                copied = True
            except Exception:
                pass

    if qt_clipboard is not None:
        try:
            qt_clipboard.setText(clean)
            copied = True
        except Exception:
            pass

    if copied:
        return True

    for tool_name, args in (
        ("wl-copy", []),
        ("xclip", ["-selection", "clipboard"]),
        ("xsel", ["--clipboard", "--input"]),
    ):
        binary = shutil.which(tool_name)
        if binary:
            try:
                subprocess.run([binary, *args], input=clean.encode("utf-8"), check=True, timeout=3)
                return True
            except Exception:
                pass

    return False


def inject_text(
    text: str,
    qt_clipboard=None,
    injection_mode: str = "auto",
    _runner: Callable[..., subprocess.CompletedProcess] | None = None,
    _which: Callable[[str], str | None] | None = None,
    _ibus_commit: Callable[[str], bool] | None = None,
) -> tuple[bool, str]:
    """Commit text directly at the active cursor using official IME first, then safe fallback.

    Priority:
      1. Official IBus IME commit_text (zero clipboard usage!)
      2. Save original clipboard -> paste via ydotool (Wayland/X11) or xdotool (X11) -> restore clipboard
      3. Safe clipboard copy ("Copied — Ctrl+V")
    """
    clean = (text or "").strip()
    if not clean:
        return False, "Nothing to insert"

    mode = (injection_mode or "auto").strip().lower()
    if sys.platform == "win32" and mode != "clipboard":
        if _try_windows_sendinput(clean):
            return True, "Typed (Win32)"

    ibus_fn = _ibus_commit or try_ibus_commit

    if sys.platform.startswith("linux") and mode in ("auto", "ibus"):
        if ibus_fn(clean):
            return True, "Typed (IBus)"
        if mode == "ibus":
            # User explicitly requested IBus-only without clipboard touching
            return False, "Enable VX IBus Input"

    original_clip = _read_clipboard(qt_clipboard=qt_clipboard)
    copied = copy_to_clipboard(clean, qt_clipboard=qt_clipboard)
    if not copied:
        return False, "Clipboard unavailable"

    time.sleep(0.06)

    if sys.platform == "darwin":
        if _try_macos_paste():
            if original_clip is not None:
                time.sleep(0.28)
                copy_to_clipboard(original_clip, qt_clipboard=qt_clipboard)
            return True, "Pasted"
        return True, "Copied — Cmd+V"

    which_fn = _which or shutil.which
    run_fn = _runner or subprocess.run
    pasted = False

    ydotool = which_fn("ydotool")
    if ydotool:
        try:
            proc = run_fn(
                [ydotool, "key", "29:1", "47:1", "47:0", "29:0"],
                check=False,
                timeout=3,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            pasted = proc.returncode == 0
        except Exception:
            pasted = False

    if not pasted:
        session_type = (os.environ.get("XDG_SESSION_TYPE") or "").lower()
        xdotool = which_fn("xdotool")
        if xdotool and os.environ.get("DISPLAY") and session_type == "x11":
            try:
                proc = run_fn(
                    [xdotool, "key", "--clearmodifiers", "ctrl+v"],
                    check=False,
                    timeout=3,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                pasted = proc.returncode == 0
            except Exception:
                pasted = False

    if pasted:
        # Restore the user's previous clipboard after the target app consumes Ctrl+V.
        if original_clip is not None:
            time.sleep(0.28)
            copy_to_clipboard(original_clip, qt_clipboard=qt_clipboard)
        return True, "Pasted"

    return True, "Copied — Ctrl+V"
