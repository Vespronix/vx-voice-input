"""Cross-platform global hotkey manager (Linux GNOME IPC, Windows Win32 RegisterHotKey, macOS)."""
from __future__ import annotations

import ast
import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from .paths import ensure_app_dirs, get_state_dir

CONTROL_SOCKET_NAME = "control.sock"
SHORTCUT_NAME = "VX Voice Input Mic"
SHORTCUT_COMMAND = "vx-voice-input --toggle-mic"
DEFAULT_BINDING = "<Control><Alt>space"
MEDIA_KEYS_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM_KEY_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
CUSTOM_KEY_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/vx-voice-input/"

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012


def parse_accelerator(binding: str) -> tuple[int, int]:
    """Parse accelerator like '<Control><Alt>v' into Win32 (modifiers, vk_code)."""
    raw = (binding or DEFAULT_BINDING).strip()
    mods = 0
    lower = raw.lower()
    if "<control>" in lower or "<ctrl>" in lower:
        mods |= MOD_CONTROL
    if "<alt>" in lower:
        mods |= MOD_ALT
    if "<shift>" in lower:
        mods |= MOD_SHIFT
    if "<super>" in lower or "<meta>" in lower or "<win>" in lower:
        mods |= MOD_WIN

    key_part = re.sub(r"<[^>]+>", "", raw).strip().lower()
    if not key_part:
        return mods, 0
    if key_part == "space":
        return mods, 0x20
    if len(key_part) == 1 and "a" <= key_part <= "z":
        return mods, ord(key_part.upper())
    if len(key_part) == 1 and "0" <= key_part <= "9":
        return mods, ord(key_part)
    if re.fullmatch(r"f([1-9]|1[0-2])", key_part):
        return mods, 0x70 + (int(key_part[1:]) - 1)
    return mods, 0


def get_control_socket_path() -> Path:
    return get_state_dir() / CONTROL_SOCKET_NAME


def send_control_command(cmd: str, timeout: float = 0.8) -> bool:
    if sys.platform == "win32" or not hasattr(socket, "AF_UNIX"):
        return False
    sock_path = get_control_socket_path()
    if not sock_path.exists():
        return False
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(str(sock_path))
        sock.sendall(json.dumps({"cmd": cmd}).encode("utf-8"))
        resp = sock.recv(1024).decode("utf-8", errors="replace")
        return '"ok":true' in resp or '"ok": true' in resp
    except OSError:
        return False
    finally:
        sock.close()


class ControlSocketServer:
    """Runs a local Unix socket server so CLI flags control the live app on POSIX."""

    def __init__(self, on_command: Callable[[str], None]) -> None:
        self._on_command = on_command
        self._sock: socket.socket | None = None
        self._stop = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if sys.platform == "win32" or not hasattr(socket, "AF_UNIX"):
            return
        ensure_app_dirs()
        sock_path = get_control_socket_path()
        try:
            if sock_path.exists():
                sock_path.unlink()
        except OSError:
            pass

        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(sock_path))
        if os.name == "posix":
            os.chmod(str(sock_path), 0o600)
        srv.listen(4)
        self._sock = srv
        self._stop = False

        def _serve() -> None:
            while not self._stop:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    break
                try:
                    raw = conn.recv(4096).decode("utf-8", errors="replace").strip()
                    if raw:
                        payload = json.loads(raw)
                        cmd = str(payload.get("cmd") or "").strip() if isinstance(payload, dict) else ""
                        if cmd in ("toggle_mic", "show"):
                            self._on_command(cmd)
                            conn.sendall(b'{"ok":true}')
                        else:
                            conn.sendall(b'{"ok":false,"error":"unknown_cmd"}')
                except Exception:
                    try:
                        conn.sendall(b'{"ok":false}')
                    except OSError:
                        pass
                finally:
                    conn.close()

        self._thread = threading.Thread(target=_serve, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop = True
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if sys.platform == "win32" or not hasattr(socket, "AF_UNIX"):
            return
        sock_path = get_control_socket_path()
        try:
            if sock_path.exists():
                sock_path.unlink()
        except OSError:
            pass


class WindowsHotkeyListener:
    """Native Win32 RegisterHotKey listener for instant custom global shortcuts on Windows."""

    def __init__(self, on_trigger: Callable[[], None], binding: str = DEFAULT_BINDING) -> None:
        self._on_trigger = on_trigger
        self._binding = binding or DEFAULT_BINDING
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._hotkey_id = 0x5658  # "VX"
        self.registered = False
        self.last_error = ""

    def start(self) -> None:
        if sys.platform != "win32":
            return
        self.stop()
        mods, vk = parse_accelerator(self._binding)
        if not mods or not vk:
            self.last_error = f"Invalid shortcut: {self._binding}"
            return

        ready = threading.Event()

        def _loop() -> None:
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._thread_id = kernel32.GetCurrentThreadId()
            ok = bool(user32.RegisterHotKey(None, self._hotkey_id, mods | MOD_NOREPEAT, vk))
            self.registered = ok
            self.last_error = "" if ok else f"Shortcut {self._binding} is already in use."
            ready.set()
            if not ok:
                return
            try:
                msg = wintypes.MSG()
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                    if msg.message == WM_HOTKEY and msg.wParam == self._hotkey_id:
                        try:
                            self._on_trigger()
                        except Exception:
                            pass
            finally:
                user32.UnregisterHotKey(None, self._hotkey_id)
                self.registered = False

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()
        ready.wait(timeout=1.5)

    def update_binding(self, binding: str) -> tuple[bool, str]:
        self._binding = (binding or DEFAULT_BINDING).strip() or DEFAULT_BINDING
        if sys.platform != "win32":
            return False, "Not running on Windows."
        self.start()
        if self.registered:
            return True, f"Windows global shortcut active ({self._binding})."
        return False, self.last_error or f"Could not register {self._binding}."

    def stop(self) -> None:
        if sys.platform == "win32" and self._thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._thread_id = None
        self.registered = False


MACOS_KEYCODES: dict[str, int] = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19,
    "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29,
    "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
    "space": 49, "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
    "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
}


def parse_macos_accelerator(binding: str) -> tuple[int, int]:
    """Parse accelerator like '<Control><Alt>space' into Quartz (cg_flags, keycode)."""
    raw = (binding or DEFAULT_BINDING).strip()
    lower = raw.lower()
    flags = 0
    if "<control>" in lower or "<ctrl>" in lower:
        flags |= 1 << 18  # kCGEventFlagMaskControl
    if "<alt>" in lower or "<option>" in lower:
        flags |= 1 << 19  # kCGEventFlagMaskAlternate
    if "<shift>" in lower:
        flags |= 1 << 17  # kCGEventFlagMaskShift
    if "<super>" in lower or "<meta>" in lower or "<cmd>" in lower:
        flags |= 1 << 20  # kCGEventFlagMaskCommand
    key_part = re.sub(r"<[^>]+>", "", raw).strip().lower()
    return flags, MACOS_KEYCODES.get(key_part, -1)


class MacOSHotkeyListener:
    """Native macOS global toggle shortcut listener via Quartz CGEventTap (requires Accessibility)."""

    def __init__(self, on_toggle: Callable[[], None], binding: str = DEFAULT_BINDING) -> None:
        self._on_toggle = on_toggle
        self._binding = (binding or DEFAULT_BINDING).strip() or DEFAULT_BINDING
        self._thread: threading.Thread | None = None
        self._runloop = None
        self._tap_cb = None
        self.registered = False
        self.last_error = ""

    def start(self) -> None:
        if sys.platform != "darwin":
            return
        self.stop()
        req_flags, req_code = parse_macos_accelerator(self._binding)
        if req_code < 0:
            self.last_error = f"Unsupported macOS shortcut: {self._binding}"
            self.registered = False
            return
        ready = threading.Event()

        def _loop() -> None:
            try:
                cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
                cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
                kCGSessionEventTap = 1
                kCGHeadInsertEventTap = 0
                kCGEventTapOptionListenOnly = 1
                kCGEventKeyDown = 10
                kCGKeyboardEventKeycode = 9
                mask = 1 << kCGEventKeyDown

                CFCallback = ctypes.CFUNCTYPE(
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                )

                cg.CGEventGetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
                cg.CGEventGetIntegerValueField.restype = ctypes.c_int64
                cg.CGEventGetFlags.argtypes = [ctypes.c_void_p]
                cg.CGEventGetFlags.restype = ctypes.c_uint64
                cg.CGEventTapCreate.restype = ctypes.c_void_p
                cg.CGEventTapCreate.argtypes = [
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_uint32,
                    ctypes.c_uint64,
                    CFCallback,
                    ctypes.c_void_p,
                ]
                cf.CFMachPortCreateRunLoopSource.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long]
                cf.CFMachPortCreateRunLoopSource.restype = ctypes.c_void_p
                cf.CFRunLoopGetCurrent.restype = ctypes.c_void_p
                cf.CFRunLoopAddSource.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
                cf.CFRunLoopRun.argtypes = []
                cf.CFRunLoopStop.argtypes = [ctypes.c_void_p]
                common_modes = ctypes.c_void_p.in_dll(cf, "kCFRunLoopCommonModes")

                mod_mask = (1 << 17) | (1 << 18) | (1 << 19) | (1 << 20)

                def _cb(_proxy, ev_type, event, _refcon):
                    if ev_type == kCGEventKeyDown and event:
                        code = int(cg.CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode))
                        flags = int(cg.CGEventGetFlags(event)) & mod_mask
                        if code == req_code and flags == req_flags:
                            threading.Thread(target=self._on_toggle, daemon=True).start()
                    return event

                self._tap_cb = CFCallback(_cb)
                tap = cg.CGEventTapCreate(
                    kCGSessionEventTap,
                    kCGHeadInsertEventTap,
                    kCGEventTapOptionListenOnly,
                    mask,
                    self._tap_cb,
                    None,
                )
                if not tap:
                    self.last_error = "Enable Accessibility permission for VX Voice Input in System Settings."
                    self.registered = False
                    ready.set()
                    return
                src = cf.CFMachPortCreateRunLoopSource(None, tap, 0)
                rl = cf.CFRunLoopGetCurrent()
                self._runloop = (cf, rl)
                cf.CFRunLoopAddSource(rl, src, common_modes)
                self.registered = True
                self.last_error = ""
                ready.set()
                cf.CFRunLoopRun()
            except Exception as exc:
                self.registered = False
                self.last_error = str(exc)
                ready.set()

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()
        ready.wait(timeout=1.5)

    def update_binding(self, binding: str) -> tuple[bool, str]:
        self._binding = (binding or DEFAULT_BINDING).strip() or DEFAULT_BINDING
        if sys.platform != "darwin":
            return False, "Not running on macOS."
        self.start()
        if self.registered:
            return True, f"macOS global shortcut active ({self._binding})."
        return False, self.last_error or f"Could not register {self._binding}."

    def stop(self) -> None:
        if self._runloop is not None:
            try:
                cf, rl = self._runloop
                cf.CFRunLoopStop(rl)
            except Exception:
                pass
            self._runloop = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self.registered = False


def get_linux_desktop_env() -> str:
    """Return normalized desktop environment name on Linux (e.g., 'gnome', 'kde', 'xfce')."""
    raw = (os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "").lower()
    if "gnome" in raw or "ubuntu" in raw or "unity" in raw:
        return "gnome"
    if "kde" in raw or "plasma" in raw:
        return "kde"
    if "xfce" in raw:
        return "xfce"
    return raw or "unknown"


def _parse_str_list(raw: str) -> list[str]:
    text = (raw or "").strip()
    if text.startswith("@as"):
        text = text[3:].strip()
    if not text or text == "[]":
        return []
    try:
        parsed = ast.literal_eval(text)
    except (SyntaxError, ValueError):
        return []
    if isinstance(parsed, (list, tuple)):
        return [str(x) for x in parsed]
    return []


def _format_str_list(items: list[str]) -> str:
    return "[" + ", ".join(f"'{item}'" for item in items) + "]"


def _run_gsettings(args: list[str]) -> subprocess.CompletedProcess | None:
    gsettings = shutil.which("gsettings")
    if not gsettings:
        return None
    try:
        return subprocess.run(
            [gsettings, *args],
            capture_output=True,
            text=True,
            timeout=4.0,
            check=False,
        )
    except Exception:
        return None


def is_gnome_shortcut_installed() -> dict[str, Any]:
    gsettings = shutil.which("gsettings")
    if not gsettings:
        return {"supported": False, "installed": False, "binding": DEFAULT_BINDING}

    proc = _run_gsettings(["get", MEDIA_KEYS_SCHEMA, "custom-keybindings"])
    if not proc or proc.returncode != 0:
        return {"supported": False, "installed": False, "binding": DEFAULT_BINDING}

    items = _parse_str_list(proc.stdout or "")
    installed = CUSTOM_KEY_PATH in items
    binding = DEFAULT_BINDING
    if installed:
        bproc = _run_gsettings(["get", f"{CUSTOM_KEY_SCHEMA}:{CUSTOM_KEY_PATH}", "binding"])
        if bproc and bproc.returncode == 0:
            val = (bproc.stdout or "").strip().strip("'\"")
            if val:
                binding = val
    return {"supported": True, "installed": installed, "binding": binding}


def install_gnome_shortcut(binding: str = DEFAULT_BINDING) -> tuple[bool, str]:
    """Register a custom GNOME global shortcut without overwriting existing shortcuts."""
    gsettings = shutil.which("gsettings")
    if not gsettings:
        de = get_linux_desktop_env()
        if de == "kde":
            return False, "KDE Plasma detected: bind 'vx-voice-input --toggle-mic' in System Settings -> Shortcuts."
        if de == "xfce":
            return False, "XFCE detected: bind 'vx-voice-input --toggle-mic' in Keyboard -> Application Shortcuts."
        return False, f"Desktop '{de}' requires manual shortcut binding to 'vx-voice-input --toggle-mic'."

    proc = _run_gsettings(["get", MEDIA_KEYS_SCHEMA, "custom-keybindings"])
    if not proc or proc.returncode != 0:
        return False, "Could not read GNOME custom shortcuts."

    items = _parse_str_list(proc.stdout or "")
    if CUSTOM_KEY_PATH not in items:
        items.append(CUSTOM_KEY_PATH)
        upd = _run_gsettings(["set", MEDIA_KEYS_SCHEMA, "custom-keybindings", _format_str_list(items)])
        if not upd or upd.returncode != 0:
            return False, "Failed to update GNOME custom-keybindings list."

    schema_path = f"{CUSTOM_KEY_SCHEMA}:{CUSTOM_KEY_PATH}"
    for key, value in (
        ("name", SHORTCUT_NAME),
        ("command", SHORTCUT_COMMAND),
        ("binding", binding),
    ):
        res = _run_gsettings(["set", schema_path, key, value])
        if not res or res.returncode != 0:
            return False, f"Failed to set shortcut {key}."

    return True, f"Global shortcut registered ({binding})."


def get_hotkey_status(current_binding: str = DEFAULT_BINDING, win_registered: bool = False) -> dict[str, Any]:
    if sys.platform == "win32":
        return {
            "supported": True,
            "installed": win_registered,
            "binding": current_binding or DEFAULT_BINDING,
            "platform": "windows",
        }
    if sys.platform == "darwin":
        return {
            "supported": True,
            "installed": win_registered,
            "binding": current_binding or DEFAULT_BINDING,
            "platform": "macos",
        }
    st = is_gnome_shortcut_installed()
    st["platform"] = "linux"
    st["desktop"] = get_linux_desktop_env()
    if not st.get("installed") and st["desktop"] != "gnome":
        st["hint"] = f"Bind '{SHORTCUT_COMMAND}' in {st['desktop'].upper()} Shortcut settings."
    return st


def apply_hotkey(
    binding: str,
    on_win_update: Callable[[str], tuple[bool, str]] | None = None,
) -> tuple[bool, str]:
    clean = (binding or DEFAULT_BINDING).strip() or DEFAULT_BINDING
    if sys.platform == "win32":
        if on_win_update is not None:
            return on_win_update(clean)
        return False, "Restart VX Voice Input to activate Windows global hotkey."
    if sys.platform == "darwin":
        if on_win_update is not None:
            return on_win_update(clean)
        return False, "Restart VX Voice Input or grant Accessibility permission for macOS global hotkey."
    return install_gnome_shortcut(binding=clean)
