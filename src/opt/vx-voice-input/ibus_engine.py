#!/usr/bin/env python3
"""Official Linux IBus Input Method Engine for VX Voice Input (zero-clipboard direct typing)."""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend.paths import ensure_app_dirs, get_state_dir  # noqa: E402

SOCKET_NAME = "ibus.sock"


def get_ibus_socket_path() -> Path:
    return get_state_dir() / SOCKET_NAME


def main() -> int:
    import gi

    gi.require_version("IBus", "1.0")
    from gi.repository import GLib, IBus

    ensure_app_dirs()
    sock_path = get_ibus_socket_path()
    active_engines: list = []

    class VXVoiceEngine(IBus.Engine):
        __gtype_name__ = "VXVoiceInputEngine"

        def do_enable(self) -> None:
            if self not in active_engines:
                active_engines.append(self)

        def do_disable(self) -> None:
            if self in active_engines:
                active_engines.remove(self)

        def do_focus_in(self) -> None:
            if self not in active_engines:
                active_engines.append(self)

        def do_focus_out(self) -> None:
            self.hide_preedit_text()

        def do_process_key_event(self, _keyval: int, _keycode: int, _state: int) -> bool:
            # Always let normal physical keyboard typing pass through untouched.
            return False

        def apply_preedit(self, text: str) -> None:
            clean = text or ""
            if not clean:
                self.hide_preedit_text()
                return
            ibus_text = IBus.Text.new_from_string(clean)
            try:
                attr = IBus.Attribute.new(
                    IBus.AttrType.UNDERLINE,
                    IBus.AttrUnderline.SINGLE,
                    0,
                    len(clean),
                )
                ibus_text.append_attribute(attr)
            except Exception:
                pass
            self.update_preedit_text(ibus_text, len(clean), True)

        def apply_commit(self, text: str) -> None:
            self.hide_preedit_text()
            if text:
                self.commit_text(IBus.Text.new_from_string(text))

    def _dispatch_command(payload: dict) -> bool:
        action = payload.get("action")
        text = str(payload.get("text") or "")
        target = active_engines[-1] if active_engines else None
        if target is None:
            return False
        if action == "preedit":
            target.apply_preedit(text)
        elif action == "commit":
            target.apply_commit(text)
        return False

    def _socket_server() -> None:
        try:
            if sock_path.exists():
                sock_path.unlink()
        except OSError:
            pass

        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(sock_path))
        os.chmod(str(sock_path), 0o600)
        srv.listen(8)

        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                break
            try:
                raw = conn.recv(65536).decode("utf-8", errors="replace").strip()
                if raw:
                    data = json.loads(raw)
                    if isinstance(data, dict) and active_engines:
                        GLib.idle_add(_dispatch_command, data)
                        conn.sendall(b'{"ok":true}')
                    else:
                        conn.sendall(b'{"ok":false,"error":"no_focused_engine"}')
            except Exception:
                try:
                    conn.sendall(b'{"ok":false}')
                except OSError:
                    pass
            finally:
                conn.close()

    IBus.init()
    bus = IBus.Bus()
    if not bus.is_connected():
        print("[VX Voice Input IBus] Cannot connect to IBus daemon.", file=sys.stderr)
        return 1

    factory = IBus.Factory.new(bus.get_connection())
    factory.add_engine("vx-voice-input", VXVoiceEngine.__gtype__)

    if "--ibus" in sys.argv:
        bus.request_name("com.vespronix.VXVoiceInput", 0)
    else:
        comp = IBus.Component.new(
            "com.vespronix.VXVoiceInput",
            "VX Voice Input",
            "2.6.1",
            "MIT",
            "Vespronix <support@vespronix.com>",
            "https://vespronix.com",
            f"/opt/vx-voice-input/ibus_engine.py --ibus",
            "vx-voice-input",
        )
        desc = IBus.EngineDesc.new(
            "vx-voice-input",
            "VX Voice Input",
            "Speak in any language, write in any language directly at the cursor.",
            "other",
            "MIT",
            "Vespronix",
            "/usr/share/pixmaps/vx-voice-input.svg",
            "default",
        )
        comp.add_engine(desc)
        bus.register_component(comp)

    threading.Thread(target=_socket_server, daemon=True).start()
    loop = GLib.MainLoop()
    try:
        loop.run()
    finally:
        try:
            if sock_path.exists():
                sock_path.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
