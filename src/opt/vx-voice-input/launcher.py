#!/usr/bin/env python3
"""Standalone-first launcher for VX Voice Input."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import autostart, config_store, diagnostics, hotkey, logger  # noqa: E402
from backend.paths import ensure_app_dirs, get_state_dir  # noqa: E402
from backend.server import AppState, create_server  # noqa: E402
from backend.window import DesktopController  # noqa: E402


def _acquire_single_instance_lock():
    """Hold a non-blocking OS lock/mutex to prevent duplicate background instances."""
    if sys.platform == "win32":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            mutex = kernel32.CreateMutexW(None, False, "Local\\VXVoiceInputSingleInstance")
            if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
                if mutex:
                    kernel32.CloseHandle(mutex)
                return None
            return mutex
        except Exception:
            return True

    lock_path = get_state_dir() / "vx-voice-input.lock"
    lock_file = open(lock_path, "a+", encoding="utf-8")
    if os.name == "posix":
        import fcntl

        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock_file.close()
            return None
    lock_file.seek(0)
    lock_file.truncate()
    lock_file.write(str(os.getpid()))
    lock_file.flush()
    return lock_file


def main() -> int:
    args = set(sys.argv[1:])
    start_minimized = "--background" in args

    # Prefer XWayland (xcb) on Linux when DISPLAY is available so sticky always-on-top,
    # non-focus-stealing, and draggable floating pill coordinates work reliably under GNOME.
    if sys.platform.startswith("linux") and os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

    ensure_app_dirs()
    logger.log_event("app", f"startup version={diagnostics.APP_VERSION} platform={sys.platform}")

    if config_store.load_config().get("autostart", True) and not autostart.is_autostart_enabled():
        try:
            autostart.set_autostart(True)
        except Exception:
            pass

    if "--toggle-mic" in args:
        if hotkey.send_control_command("toggle_mic"):
            return 0
    elif "--show" in args:
        if hotkey.send_control_command("show"):
            return 0

    lock_handle = _acquire_single_instance_lock()
    if lock_handle is None:
        if "--toggle-mic" in args:
            hotkey.send_control_command("toggle_mic")
        else:
            hotkey.send_control_command("show")
        print("VX Voice Input is already running.")
        return 0

    host = "127.0.0.1"
    state = AppState(app_dir=APP_ROOT / "app", runtime_mode="native")
    # Ephemeral port (0) + per-launch session token blocks external browser access.
    server, state = create_server(host=host, port=0, state=state)
    assigned_port = server.server_address[1]

    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    time.sleep(0.1)

    controller = DesktopController(
        port=assigned_port,
        state=state,
        app_dir=APP_ROOT / "app",
        start_minimized=start_minimized,
    )
    try:
        return controller.run()
    finally:
        state.live_stt.stop()
        server.shutdown()
        server.server_close()
        try:
            lock_handle.close()
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
