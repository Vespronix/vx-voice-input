"""Cross-platform direct text injection (Linux IBus, Win32 40-byte SendInput, macOS + Clipboard)."""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from typing import Callable

from .paths import get_state_dir


def build_win32_input_types():
    """Return properly aligned Win32 INPUT ctypes structs (40 bytes on x64, 28 on x86)."""
    is_64 = ctypes.sizeof(ctypes.c_void_p) == 8
    ulong_ptr = ctypes.c_uint64 if is_64 else ctypes.c_uint32
    dword = ctypes.c_uint32
    word = ctypes.c_uint16
    long_t = ctypes.c_int32

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", long_t),
            ("dy", long_t),
            ("mouseData", dword),
            ("dwFlags", dword),
            ("time", dword),
            ("dwExtraInfo", ulong_ptr),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", word),
            ("wScan", word),
            ("dwFlags", dword),
            ("time", dword),
            ("dwExtraInfo", ulong_ptr),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", dword),
            ("wParamL", word),
            ("wParamH", word),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
            ("ki", KEYBDINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", dword),
            ("union", _INPUT_UNION),
        ]

    return INPUT, KEYBDINPUT, _INPUT_UNION


def _ibus_socket_path():
    return get_state_dir() / "ibus.sock"


def is_ibus_available() -> bool:
    if not sys.platform.startswith("linux"):
        return False
    return _ibus_socket_path().exists()


def _send_ibus(action: str, text: str) -> bool:
    if not sys.platform.startswith("linux"):
        return False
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
    """Send live provisional pre-edit text directly to the active cursor via Linux IBus."""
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
        INPUT, KEYBDINPUT, _INPUT_UNION = build_win32_input_types()
        INPUT_KEYBOARD = 1
        KEYEVENTF_KEYUP = 0x0002
        KEYEVENTF_UNICODE = 0x0004

        utf16 = text.encode("utf-16-le")
        events = []
        for idx in range(0, len(utf16), 2):
            unit = int.from_bytes(utf16[idx : idx + 2], "little")
            down = INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0)))
            up = INPUT(
                type=INPUT_KEYBOARD,
                union=_INPUT_UNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)),
            )
            events.extend((down, up))

        # Send in safe batches of 64 events so very long paragraphs never hit queue limits.
        user32 = ctypes.windll.user32
        struct_size = ctypes.sizeof(INPUT)
        total_sent = 0
        batch_size = 64
        for start in range(0, len(events), batch_size):
            batch = events[start : start + batch_size]
            arr = (INPUT * len(batch))(*batch)
            sent = user32.SendInput(len(batch), arr, struct_size)
            total_sent += sent
            if sent != len(batch):
                return total_sent > 0
            if start + batch_size < len(events):
                time.sleep(0.01)
        return total_sent == len(events)
    except Exception:
        return False


def _win32_copy_to_clipboard(text: str) -> bool:
    """Thread-safe native Win32 CF_UNICODETEXT clipboard writer (works from worker threads)."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        CF_UNICODETEXT = 13
        GMEM_MOVEABLE = 0x0002

        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p

        encoded = (text + "\0").encode("utf-16-le")
        for _ in range(5):
            if user32.OpenClipboard(None):
                break
            time.sleep(0.02)
        else:
            return False

        try:
            user32.EmptyClipboard()
            h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
            if not h_mem:
                return False
            ptr = kernel32.GlobalLock(h_mem)
            if not ptr:
                return False
            try:
                ctypes.memmove(ptr, encoded, len(encoded))
            finally:
                kernel32.GlobalUnlock(h_mem)
            return bool(user32.SetClipboardData(CF_UNICODETEXT, h_mem))
        finally:
            user32.CloseClipboard()
    except Exception:
        return False


def _win32_send_backspaces(count: int) -> bool:
    """Send VK_BACK key presses in safe batches via 40-byte Win32 SendInput."""
    if sys.platform != "win32" or count <= 0:
        return True
    try:
        INPUT, KEYBDINPUT, _INPUT_UNION = build_win32_input_types()
        INPUT_KEYBOARD = 1
        KEYEVENTF_KEYUP = 0x0002
        VK_BACK = 0x08
        events = []
        for _ in range(count):
            events.append(INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(VK_BACK, 0, 0, 0, 0))))
            events.append(
                INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(VK_BACK, 0, KEYEVENTF_KEYUP, 0, 0)))
            )
        user32 = ctypes.windll.user32
        struct_size = ctypes.sizeof(INPUT)
        batch_size = 64
        for start in range(0, len(events), batch_size):
            batch = events[start : start + batch_size]
            arr = (INPUT * len(batch))(*batch)
            if user32.SendInput(len(batch), arr, struct_size) != len(batch):
                return False
            if start + batch_size < len(events):
                time.sleep(0.008)
        return True
    except Exception:
        return False


def _load_macos_cg():
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    cg.CGEventKeyboardSetUnicodeString.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint16)]
    cg.CGEventKeyboardSetUnicodeString.restype = None
    cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    cg.CGEventPost.restype = None
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    cf.CFRelease.restype = None
    return cg, cf


def _try_macos_cgevent_type(text: str) -> bool:
    """Direct zero-clipboard Unicode typing on macOS via CoreGraphics CGEvent."""
    if sys.platform != "darwin" or not text:
        return False
    try:
        cg, cf = _load_macos_cg()
        utf16_bytes = text.encode("utf-16-le")
        units = [int.from_bytes(utf16_bytes[i : i + 2], "little") for i in range(0, len(utf16_bytes), 2)]
        kCGHIDEventTap = 0
        chunk_size = 16
        for start in range(0, len(units), chunk_size):
            chunk = units[start : start + chunk_size]
            buf = (ctypes.c_uint16 * len(chunk))(*chunk)
            for key_down in (True, False):
                ev = cg.CGEventCreateKeyboardEvent(None, 0, key_down)
                if not ev:
                    return False
                cg.CGEventKeyboardSetUnicodeString(ev, len(chunk), buf)
                cg.CGEventPost(kCGHIDEventTap, ev)
                cf.CFRelease(ev)
        return True
    except Exception:
        return False


def _macos_send_backspaces(count: int) -> bool:
    """Send macOS Delete/Backspace (keycode 51) via CoreGraphics CGEvent."""
    if sys.platform != "darwin" or count <= 0:
        return True
    try:
        cg, cf = _load_macos_cg()
        kVK_Delete = 51
        kCGHIDEventTap = 0
        for _ in range(count):
            for key_down in (True, False):
                ev = cg.CGEventCreateKeyboardEvent(None, kVK_Delete, key_down)
                if not ev:
                    return False
                cg.CGEventPost(kCGHIDEventTap, ev)
                cf.CFRelease(ev)
        return True
    except Exception:
        return False


class LiveCursorTyper:
    """Real-time common-prefix diff typer for Windows (SendInput) and macOS (CGEvent)."""

    def __init__(
        self,
        _type_fn: Callable[[str], bool] | None = None,
        _backspace_fn: Callable[[int], bool] | None = None,
    ) -> None:
        if _type_fn is not None:
            self._type_fn = _type_fn
        elif sys.platform == "win32":
            self._type_fn = _try_windows_sendinput
        elif sys.platform == "darwin":
            self._type_fn = _try_macos_cgevent_type
        else:
            self._type_fn = lambda _t: False

        if _backspace_fn is not None:
            self._backspace_fn = _backspace_fn
        elif sys.platform == "win32":
            self._backspace_fn = _win32_send_backspaces
        elif sys.platform == "darwin":
            self._backspace_fn = _macos_send_backspaces
        else:
            self._backspace_fn = lambda _n: False

        self.typed_text: str = ""
        self.active: bool = False

    def update_live(self, new_text: str) -> bool:
        target = new_text or ""
        old = self.typed_text
        lcp = 0
        max_len = min(len(old), len(target))
        while lcp < max_len and old[lcp] == target[lcp]:
            lcp += 1
        del_count = len(old) - lcp
        add_str = target[lcp:]
        if del_count == 0 and not add_str:
            return True
        if del_count > 0:
            if not self._backspace_fn(del_count):
                return False
        if add_str:
            if not self._type_fn(add_str):
                return False
        self.typed_text = target
        self.active = True
        return True

    def commit_final(self, final_text: str) -> bool:
        ok = self.update_live(final_text or "")
        if ok:
            self.typed_text = ""
        return ok

    def cancel(self) -> None:
        if self.typed_text:
            try:
                self._backspace_fn(len(self.typed_text))
            except Exception:
                pass
            self.typed_text = ""


def _win32_send_ctrl_v() -> bool:
    if sys.platform != "win32":
        return False
    try:
        INPUT, KEYBDINPUT, _INPUT_UNION = build_win32_input_types()
        INPUT_KEYBOARD = 1
        KEYEVENTF_KEYUP = 0x0002
        VK_CONTROL = 0x11
        VK_V = 0x56
        events = [
            INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(VK_CONTROL, 0, 0, 0, 0))),
            INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(VK_V, 0, 0, 0, 0))),
            INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(VK_V, 0, KEYEVENTF_KEYUP, 0, 0))),
            INPUT(type=INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0, 0))),
        ]
        arr = (INPUT * len(events))(*events)
        return ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT)) == len(events)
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
    if sys.platform == "darwin":
        pbpaste = shutil.which("pbpaste")
        if pbpaste:
            try:
                proc = subprocess.run([pbpaste], capture_output=True, text=True, timeout=2, check=False)
                if proc.returncode == 0:
                    return proc.stdout
            except Exception:
                pass
    wl_paste = shutil.which("wl-paste")
    if wl_paste:
        try:
            proc = subprocess.run([wl_paste, "--no-newline"], capture_output=True, text=True, timeout=2, check=False)
            if proc.returncode == 0:
                return proc.stdout
        except Exception:
            pass
    return None


def copy_to_clipboard(text: str, qt_clipboard=None) -> bool:
    """Copy UTF-8 text using OS-native clipboard backends safely across threads."""
    clean = (text or "").strip()
    if not clean:
        return False

    if sys.platform == "win32":
        if _win32_copy_to_clipboard(clean):
            return True

    if sys.platform == "darwin":
        pbcopy = shutil.which("pbcopy")
        if pbcopy:
            try:
                subprocess.run([pbcopy], input=clean.encode("utf-8"), check=True, timeout=3)
                return True
            except Exception:
                pass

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
    clipboard_setter: Callable[[str], bool] | None = None,
    _runner: Callable[..., subprocess.CompletedProcess] | None = None,
    _which: Callable[[str], str | None] | None = None,
    _ibus_commit: Callable[[str], bool] | None = None,
) -> tuple[bool, str]:
    """Commit text directly at the active cursor using OS-native IME/API first, then safe fallback."""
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
            return False, "Enable VX IBus Input"

    original_clip = _read_clipboard(qt_clipboard=qt_clipboard)
    copied = copy_to_clipboard(clean, qt_clipboard=qt_clipboard)
    if not copied and clipboard_setter is not None:
        copied = bool(clipboard_setter(clean))
    if not copied:
        return False, "Clipboard unavailable"

    time.sleep(0.06)

    if sys.platform == "win32":
        if _win32_send_ctrl_v():
            return True, "Pasted"
        return True, "Copied — Ctrl+V"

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
        if original_clip is not None:
            time.sleep(0.28)
            copy_to_clipboard(original_clip, qt_clipboard=qt_clipboard)
        return True, "Pasted"

    return True, "Copied — Ctrl+V"
