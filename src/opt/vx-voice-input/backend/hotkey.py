"""Local IPC control socket and GNOME global hotkey registration helper."""
from __future__ import annotations

import ast
import json
import os
import shutil
import socket
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

from .paths import ensure_app_dirs, get_state_dir

CONTROL_SOCKET_NAME = "control.sock"
SHORTCUT_NAME = "VX Voice Input Mic"
SHORTCUT_COMMAND = "vx-voice-input --toggle-mic"
DEFAULT_BINDING = "<Control><Alt>v"
MEDIA_KEYS_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM_KEY_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
CUSTOM_KEY_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/vx-voice-input/"


def get_control_socket_path() -> Path:
    return get_state_dir() / CONTROL_SOCKET_NAME


def send_control_command(cmd: str, timeout: float = 0.8) -> bool:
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
    """Runs a lightweight local Unix socket server so CLI flags control the live app."""

    def __init__(self, on_command: Callable[[str], None]) -> None:
        self._on_command = on_command
        self._sock: socket.socket | None = None
        self._stop = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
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
        sock_path = get_control_socket_path()
        try:
            if sock_path.exists():
                sock_path.unlink()
        except OSError:
            pass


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
        return False, "GNOME gsettings utility is not available on this desktop."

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
