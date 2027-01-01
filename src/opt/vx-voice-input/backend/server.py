"""Local HTTP server and REST API for VX Voice Input."""
from __future__ import annotations

import http.cookies
import http.server
import json
import os
import queue
import secrets
import subprocess
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable

from . import (
    audio_devices,
    browsers,
    chime,
    config_store,
    db,
    diagnostics,
    gemini_api,
    hotkey,
    ibus_setup,
    languages,
    logger,
    rule_polish,
    text_inject,
    updater,
)
from .gemini_live import LiveTranscribeManager
from .paths import get_data_dir

DEFAULT_PORT = 8989
DEFAULT_APP_DIR = Path(__file__).resolve().parent.parent / "app"


class AppState:
    """Shared runtime state between the HTTP server and window controller."""

    def __init__(
        self,
        app_dir: Path | None = None,
        on_mode_switch: Callable[[str, str], None] | None = None,
        on_overlay_toggle: Callable[[bool | None], bool] | None = None,
        on_theme_change: Callable[[str], None] | None = None,
        on_clipboard_set: Callable[[str], bool] | None = None,
        on_hotkey_update: Callable[[str], tuple[bool, str]] | None = None,
        on_hotkey_status: Callable[[], bool] | None = None,
        runtime_mode: str = "native",
        auth_token: str | None = None,
    ) -> None:
        self.app_dir = str(app_dir or DEFAULT_APP_DIR)
        self.on_mode_switch = on_mode_switch
        self.on_overlay_toggle = on_overlay_toggle
        self.on_theme_change = on_theme_change
        self.on_clipboard_set = on_clipboard_set
        self.on_hotkey_update = on_hotkey_update
        self.on_hotkey_status = on_hotkey_status
        self.runtime_mode = runtime_mode
        self.auth_token = auth_token if auth_token is not None else secrets.token_urlsafe(24)
        self.last_heartbeat = time.time()
        self.live_stt = LiveTranscribeManager()
        self._bridge_lock = __import__("threading").Lock()
        self._browser_cmd_subs: list[queue.Queue] = []
        self._browser_stt_subs: list[queue.Queue] = []

    def has_browser_bridge(self) -> bool:
        with self._bridge_lock:
            return bool(self._browser_cmd_subs)

    def subscribe_browser_cmd(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self._bridge_lock:
            self._browser_cmd_subs.append(q)
        return q

    def unsubscribe_browser_cmd(self, q: queue.Queue) -> None:
        with self._bridge_lock:
            if q in self._browser_cmd_subs:
                self._browser_cmd_subs.remove(q)

    def emit_browser_cmd(self, cmd: str) -> bool:
        with self._bridge_lock:
            subs = list(self._browser_cmd_subs)
        for q in subs:
            q.put({"cmd": cmd})
        return bool(subs)

    def subscribe_browser_stt(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self._bridge_lock:
            self._browser_stt_subs.append(q)
        return q

    def unsubscribe_browser_stt(self, q: queue.Queue) -> None:
        with self._bridge_lock:
            if q in self._browser_stt_subs:
                self._browser_stt_subs.remove(q)

    def emit_browser_stt(self, event: dict[str, Any]) -> None:
        with self._bridge_lock:
            subs = list(self._browser_stt_subs)
        for q in subs:
            q.put(event)


def _create_handler(state: AppState) -> type[http.server.SimpleHTTPRequestHandler]:
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=state.app_dir, **kwargs)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

        def _send_json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return {}
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
                return data if isinstance(data, dict) else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                return {}

        def _extract_token(self) -> tuple[str, bool]:
            """Return (provided_token, came_from_query)."""
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            q_tok = (qs.get("token") or [""])[0].strip()
            if q_tok:
                return q_tok, True

            hdr_tok = (self.headers.get("X-VX-Token") or "").strip()
            if hdr_tok:
                return hdr_tok, False

            cookie_hdr = self.headers.get("Cookie") or ""
            if cookie_hdr:
                jar = http.cookies.SimpleCookie()
                try:
                    jar.load(cookie_hdr)
                    if "vx_token" in jar:
                        return jar["vx_token"].value.strip(), False
                except http.cookies.CookieError:
                    pass
            return "", False

        def _validate_host(self) -> bool:
            """Guard against DNS rebinding attacks by allowing only loopback Host headers."""
            host_hdr = (self.headers.get("Host") or "").strip().lower()
            if not host_hdr:
                return True
            host_only = host_hdr
            if host_hdr.startswith("["):
                end = host_hdr.find("]")
                host_only = host_hdr[: end + 1] if end != -1 else host_hdr
            elif ":" in host_hdr:
                host_only = host_hdr.rsplit(":", 1)[0]
            if host_only not in ("127.0.0.1", "localhost", "[::1]"):
                logger.log_event("security", f"blocked_host_header host={host_hdr}", level="WARN")
                self._send_json({"error": "Forbidden host header"}, status=403)
                return False
            return True

        def _require_auth(self) -> bool:
            """Verify loopback Host header and per-launch session token."""
            if not self._validate_host():
                return False
            if not state.auth_token:
                return True
            provided, from_query = self._extract_token()
            if not provided or not secrets.compare_digest(provided, state.auth_token):
                self._send_json({"error": "Unauthorized local request"}, status=403)
                return False
            self._set_auth_cookie = from_query
            return True

        def end_headers(self) -> None:
            if getattr(self, "_set_auth_cookie", False) and state.auth_token:
                self.send_header(
                    "Set-Cookie",
                    f"vx_token={state.auth_token}; Path=/; HttpOnly; SameSite=Strict",
                )
                self._set_auth_cookie = False
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data:; "
                "connect-src 'self' https://translate.googleapis.com; "
                "frame-ancestors 'none'; base-uri 'self'",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
            super().end_headers()

        def do_GET(self) -> None:
            if not self._require_auth():
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/config":
                pub = config_store.get_public_config()
                pub["runtime_mode"] = state.runtime_mode
                self._send_json(pub)
                return

            if path == "/api/config/key":
                self._send_json({"error": "Use POST /api/config/key with session token"}, status=405)
                return

            if path == "/api/audio/level":
                cfg = config_store.load_config()
                qs = urllib.parse.parse_qs(parsed.query)
                dev = (qs.get("device") or [cfg.get("audio_device", "default")])[0]
                self._send_json(audio_devices.sample_input_level(device_id=dev))
                return

            if path == "/api/backup/export":
                payload = json.dumps(db.export_all_sessions(), ensure_ascii=False, indent=2).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="vx-voice-input-backup.json"')
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if path == "/api/browsers":
                self._send_json(browsers.detect_browsers())
                return

            if path == "/api/languages":
                self._send_json(languages.get_catalog_payload())
                return

            if path == "/api/audio/devices":
                self._send_json({"devices": audio_devices.list_input_devices()})
                return

            if path == "/api/ibus/status":
                self._send_json(ibus_setup.get_ibus_status())
                return

            if path == "/api/hotkey/status":
                cfg = config_store.load_config()
                win_reg = bool(state.on_hotkey_status()) if state.on_hotkey_status else False
                self._send_json(
                    hotkey.get_hotkey_status(
                        current_binding=cfg.get("global_hotkey", hotkey.DEFAULT_BINDING),
                        win_registered=win_reg,
                    )
                )
                return

            if path == "/api/updates/check":
                qs = urllib.parse.parse_qs(parsed.query)
                force = (qs.get("force") or ["0"])[0].strip() in ("1", "true", "yes")
                self._send_json(updater.check_for_updates(force=force))
                return

            if path == "/api/diagnostics":
                self._send_json(
                    {
                        "info": diagnostics.collect_debug_info(runtime_mode=state.runtime_mode),
                        "report": diagnostics.format_debug_report(runtime_mode=state.runtime_mode),
                        "mailto": diagnostics.build_bug_report_mailto(runtime_mode=state.runtime_mode),
                    }
                )
                return

            if path == "/api/diagnostics/logs":
                payload = diagnostics.format_debug_report(runtime_mode=state.runtime_mode).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="vx-voice-input-7day-logs.txt"')
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if path == "/api/browser-bridge/commands":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.send_header("Connection", "keep-alive")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                sub_q = state.subscribe_browser_cmd()
                try:
                    self.wfile.write(b": bridge-connected\n\n")
                    self.wfile.flush()
                    while True:
                        try:
                            event = sub_q.get(timeout=10.0)
                            frame = f"event: command\ndata: {json.dumps(event)}\n\n".encode("utf-8")
                            self.wfile.write(frame)
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    state.unsubscribe_browser_cmd(sub_q)
                return

            if path == "/api/sessions":
                self._send_json({"sessions": db.list_sessions()})
                return

            if path == "/api/sessions":
                deleted_count = db.clear_all_sessions()
                self._send_json({"ok": True, "deleted": deleted_count})
                return
            if path.startswith("/api/sessions/"):
                session_id = urllib.parse.unquote(path[len("/api/sessions/"):]).strip()
                sess = db.get_session(session_id)
                if not sess:
                    self._send_json({"error": "Session not found"}, status=404)
                else:
                    self._send_json(sess)
                return

            if path == "/api/heartbeat":
                state.last_heartbeat = time.time()
                self._send_json({"ok": True})
                return

            if path == "/api/stt/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.send_header("Connection", "keep-alive")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                sub_q = state.live_stt.subscribe()
                try:
                    self.wfile.write(b": connected\n\n")
                    self.wfile.flush()
                    while True:
                        try:
                            event = sub_q.get(timeout=10.0)
                            ev_type = event.get("type", "message")
                            frame = f"event: {ev_type}\ndata: {json.dumps(event)}\n\n".encode("utf-8")
                            self.wfile.write(frame)
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    state.live_stt.unsubscribe(sub_q)
                return

            if path == "/api/open":
                qs = urllib.parse.parse_qs(parsed.query)
                url = (qs.get("url") or [""])[0].strip()
                if not (
                    url.startswith("https://")
                    or url.startswith("http://")
                    or url.startswith("mailto:")
                ):
                    self._send_json({"error": "Only http/https/mailto URLs are permitted"}, status=400)
                    return
                try:
                    if sys.platform.startswith("linux"):
                        subprocess.Popen(
                            ["xdg-open", url],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                    elif sys.platform == "darwin":
                        subprocess.Popen(
                            ["open", url],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                    else:
                        webbrowser.open(url)
                    self._send_json({"ok": True})
                except Exception:
                    self._send_json({"error": "Failed to open URL"}, status=500)
                return

            super().do_GET()

        def do_POST(self) -> None:
            if not self._require_auth():
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            data = self._read_json_body()

            if path == "/api/overlay/toggle":
                req_visible = data.get("visible") if "visible" in data else None
                visible = False
                if state.on_overlay_toggle:
                    visible = bool(state.on_overlay_toggle(req_visible))
                config_store.save_config({"overlay_enabled": visible})
                self._send_json({"ok": True, "visible": visible})
                return

            if path == "/api/data/open-folder":
                data_dir = str(get_data_dir())
                try:
                    if sys.platform == "win32":
                        os.startfile(data_dir)
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", data_dir], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    elif sys.platform.startswith("linux"):
                        subprocess.Popen(["xdg-open", data_dir], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        webbrowser.open(f"file://{data_dir}")
                    self._send_json({"ok": True, "path": data_dir})
                except Exception:
                    self._send_json({"error": "Failed to open data folder"}, status=500)
                return

            if path == "/api/clipboard":
                text = str(data.get("text") or "")
                if not text:
                    self._send_json({"ok": False, "error": "Empty text"}, status=400)
                    return
                ok = False
                if state.on_clipboard_set:
                    ok = bool(state.on_clipboard_set(text))
                if not ok:
                    ok = text_inject.copy_to_clipboard(text)
                self._send_json({"ok": ok}, status=200 if ok else 500)
                return

            if path == "/api/config/reset":
                saved = config_store.reset_config(clear_api_key=bool(data.get("clear_api_key", False)))
                pub = config_store.get_public_config(saved)
                pub["runtime_mode"] = state.runtime_mode
                if state.on_theme_change:
                    resolved = data.get("resolved_theme")
                    state.on_theme_change(resolved if resolved in ("light", "dark") else saved.get("theme", "dark"))
                self._send_json(pub)
                return

            if path == "/api/config":
                saved = config_store.save_config(data)
                pub = config_store.get_public_config(saved)
                pub["runtime_mode"] = state.runtime_mode
                if ("theme" in data or "resolved_theme" in data) and state.on_theme_change:
                    resolved = data.get("resolved_theme")
                    state.on_theme_change(resolved if resolved in ("light", "dark") else saved.get("theme", "dark"))
                self._send_json(pub)
                return

            if path == "/api/sessions":
                created = db.create_session(
                    title=str(data.get("title") or "New Dictation"),
                    content=data.get("content") if isinstance(data.get("content"), str) else "",
                    session_id=data.get("id") if isinstance(data.get("id"), str) else None,
                )
                self._send_json(created, status=201)
                return

            if path == "/api/validate-key":
                key = data.get("api_key")
                if not isinstance(key, str) or not key.strip():
                    key = config_store.load_config().get("api_key", "")
                valid, message = gemini_api.validate_api_key(key)
                self._send_json({"valid": valid, "message": message}, status=200 if valid else 400)
                return

            if path == "/api/ibus/enable":
                ok, message = ibus_setup.ensure_ibus_registered()
                self._send_json(
                    {"ok": ok, "message": message, "status": ibus_setup.get_ibus_status()},
                    status=200 if ok else 400,
                )
                return

            if path == "/api/log":
                cat = str(data.get("category") or "ui")
                msg = str(data.get("message") or "")
                lvl = str(data.get("level") or "INFO")
                if msg:
                    logger.log_event(cat, msg, level=lvl)
                self._send_json({"ok": True})
                return

            if path == "/api/browser-bridge/event":
                ev_type = str(data.get("type") or "").strip()
                ev_text = str(data.get("text") or "")
                if ev_type in ("interim", "final", "done", "error"):
                    state.emit_browser_stt({"type": ev_type, "text": ev_text})
                self._send_json({"ok": True})
                return

            if path == "/api/config/key":
                key = config_store.load_config().get("api_key", "")
                self._send_json({"api_key": key})
                return

            if path == "/api/backup/import":
                items = data.get("sessions") if isinstance(data, dict) else []
                count = db.import_backup_sessions(items if isinstance(items, list) else [])
                logger.log_event("backup", f"imported_sessions count={count}")
                self._send_json({"ok": True, "imported": count, "sessions": db.list_sessions()})
                return

            if path == "/api/rule-polish":
                cfg = config_store.load_config()
                cleaned = rule_polish.apply_rule_polish(
                    str(data.get("text") or ""),
                    lang_code=str(data.get("source_lang") or cfg.get("input_language", "ur-PK")),
                    custom_dictionary=cfg.get("custom_dictionary", []),
                    voice_commands=bool(data.get("voice_commands", cfg.get("voice_commands", True))),
                )
                self._send_json({"text": cleaned})
                return

            if path == "/api/hotkey/install":
                binding = str(data.get("binding") or hotkey.DEFAULT_BINDING).strip() or hotkey.DEFAULT_BINDING
                ok, message = hotkey.apply_hotkey(binding=binding, on_win_update=state.on_hotkey_update)
                if ok:
                    config_store.save_config({"global_hotkey": binding})
                win_reg = bool(state.on_hotkey_status()) if state.on_hotkey_status else False
                self._send_json(
                    {
                        "ok": ok,
                        "message": message,
                        "status": hotkey.get_hotkey_status(current_binding=binding, win_registered=win_reg),
                    },
                    status=200 if ok else 400,
                )
                return

            if path == "/api/updates/dismiss":
                ver = str(data.get("version") or "").strip()
                saved = config_store.save_config({"dismissed_update_version": ver})
                self._send_json({"ok": True, "dismissed_update_version": saved.get("dismissed_update_version", "")})
                return

            if path == "/api/audio/chime":
                cfg = config_store.load_config()
                kind = str(data.get("kind") or "start")
                if cfg.get("audio_chime", True):
                    chime.play_chime("start" if kind == "start" else "stop")
                self._send_json({"ok": True})
                return

            if path == "/api/polish":
                cfg = config_store.load_config()
                api_key = cfg.get("api_key", "")
                try:
                    result = gemini_api.polish_and_translate(
                        text=str(data.get("text") or ""),
                        source_lang=str(data.get("source_lang") or cfg.get("input_language", "ur-PK")),
                        target_lang=str(data.get("target_lang") or cfg.get("target_language", "none")),
                        api_key=api_key,
                        model_pref=cfg.get("translate_model", "auto"),
                        smart_polish=bool(data.get("smart_polish", cfg.get("smart_polish", True))),
                        custom_dictionary=cfg.get("custom_dictionary", []),
                        voice_commands=bool(data.get("voice_commands", cfg.get("voice_commands", True))),
                    )
                    self._send_json(result)
                except gemini_api.GeminiAPIError as exc:
                    self._send_json({"error": str(exc)}, status=exc.status_code)
                return

            if path == "/api/translate":
                cfg = config_store.load_config()
                api_key = cfg.get("api_key", "")
                try:
                    result = gemini_api.translate_text(
                        text=str(data.get("text") or ""),
                        source_lang=str(data.get("source_lang") or cfg.get("input_language", "ur-PK")),
                        target_lang=str(data.get("target_lang") or cfg.get("target_language", "en")),
                        api_key=api_key,
                        model_pref=cfg.get("translate_model", "auto"),
                    )
                    self._send_json(result)
                except gemini_api.GeminiAPIError as exc:
                    self._send_json({"error": str(exc)}, status=exc.status_code)
                return

            if path == "/api/stt/start":
                cfg = config_store.load_config()
                api_key = cfg.get("api_key", "")
                if not api_key:
                    self._send_json({"error": "Gemini API key is missing. Open Mode Setup to save your key."}, status=400)
                    return
                input_lang = str(data.get("input_language") or cfg.get("input_language", "ur-PK"))
                smart_polish = bool(data.get("smart_polish", cfg.get("smart_polish", True)))
                audio_dev = str(data.get("audio_device") or cfg.get("audio_device", "default"))
                silence_sec = int(data.get("silence_timeout_sec", cfg.get("silence_timeout_sec", 60)))
                try:
                    state.live_stt.start(
                        api_key=api_key,
                        model_pref=cfg.get("transcribe_model", "auto"),
                        input_language=input_lang,
                        smart_polish=smart_polish,
                        audio_device=audio_dev,
                        silence_timeout_sec=silence_sec,
                    )
                    self._send_json({"ok": True})
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/stt/stop":
                state.live_stt.stop()
                self._send_json({"ok": True})
                return

            if path == "/api/sessions/import":
                sessions_list = data.get("sessions", [])
                count = db.import_sessions(sessions_list if isinstance(sessions_list, list) else [])
                self._send_json({"imported": count, "sessions": db.list_sessions()})
                return

            if path == "/api/mode/switch":
                target_mode = data.get("mode")
                if target_mode not in config_store.VALID_MODES:
                    self._send_json({"error": "Invalid mode. Use 'browser' or 'api'."}, status=400)
                    return

                target_browser = data.get("browser", config_store.load_config().get("browser", "chrome"))
                if target_mode == "browser":
                    if target_browser not in config_store.VALID_BROWSERS:
                        self._send_json({"error": "Invalid browser. Use 'chrome', 'edge', or 'safari'."}, status=400)
                        return
                    available = browsers.detect_browsers()
                    if not available.get(target_browser, {}).get("installed"):
                        label = (
                            "Microsoft Edge"
                            if target_browser == "edge"
                            else ("Safari" if target_browser == "safari" else "Google Chrome")
                        )
                        self._send_json(
                            {"error": f"{label} is not installed on this system."},
                            status=400,
                        )
                        return

                updates = dict(data)
                updates["mode"] = target_mode
                updates["browser"] = target_browser
                updates["setup_completed"] = True
                saved = config_store.save_config(updates)
                pub = config_store.get_public_config(saved)
                pub["runtime_mode"] = "browser" if target_mode == "browser" else "native"

                self._send_json({"ok": True, "config": pub})

                if state.on_mode_switch:
                    state.on_mode_switch(target_mode, target_browser)
                return

            self._send_json({"error": "Not found"}, status=404)

        def do_PUT(self) -> None:
            if not self._require_auth():
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path == "/api/sessions":
                deleted_count = db.clear_all_sessions()
                self._send_json({"ok": True, "deleted": deleted_count})
                return
            if path.startswith("/api/sessions/"):
                session_id = urllib.parse.unquote(path[len("/api/sessions/"):]).strip()
                data = self._read_json_body()
                updated = db.update_session(
                    session_id,
                    title=data.get("title") if "title" in data else None,
                    content=data.get("content") if "content" in data else None,
                )
                if not updated:
                    self._send_json({"error": "Session not found"}, status=404)
                else:
                    self._send_json(updated)
                return
            self._send_json({"error": "Not found"}, status=404)

        def do_DELETE(self) -> None:
            if not self._require_auth():
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path == "/api/config/key":
                saved = config_store.save_config({"api_key": ""})
                pub = config_store.get_public_config(saved)
                pub["runtime_mode"] = state.runtime_mode
                self._send_json(pub)
                return
            if path == "/api/sessions":
                deleted_count = db.clear_all_sessions()
                self._send_json({"ok": True, "deleted": deleted_count})
                return
            if path.startswith("/api/sessions/"):
                session_id = urllib.parse.unquote(path[len("/api/sessions/"):]).strip()
                deleted = db.delete_session(session_id)
                if not deleted:
                    self._send_json({"error": "Session not found"}, status=404)
                else:
                    self._send_json({"ok": True, "id": session_id})
                return
            self._send_json({"error": "Not found"}, status=404)

    return Handler


class ReusableThreadingServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_server(
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
    state: AppState | None = None,
) -> tuple[ReusableThreadingServer, AppState]:
    db.init_db()
    app_state = state or AppState()
    handler_cls = _create_handler(app_state)
    server = ReusableThreadingServer((host, port), handler_cls)
    return server, app_state


def check_app_dir(app_dir: Path | None = None) -> bool:
    target = app_dir or DEFAULT_APP_DIR
    return os.path.isfile(target / "index.html")
