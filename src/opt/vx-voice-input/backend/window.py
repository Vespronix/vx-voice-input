"""Standalone-first native desktop window (PyQt6 WebEngine + Standardized Fixed-Size HUD + Tray)."""
from __future__ import annotations

import os
import queue
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import browsers, chime, config_store, db, gemini_api, hotkey, ibus_setup, languages, logger, rule_polish, text_inject
from .gemini_live import TranscriptAccumulator
from .server import AppState, DEFAULT_APP_DIR


def _format_lang_badge(cfg: dict) -> str:
    src = str(cfg.get("input_language") or "ur-PK").split("-")[0].upper()
    tgt_raw = str(cfg.get("target_language") or "none").strip()
    if tgt_raw and tgt_raw != "none":
        tgt = tgt_raw.split("-")[0].upper()
        if tgt != src:
            return f"{src}→{tgt}"
    return src


def _save_floating_dictation(text: str) -> None:
    clean = (text or "").strip()
    if not clean:
        return
    try:
        sessions = db.list_sessions()
        target_id = None
        for s in sessions:
            if (s.get("title") or "").strip() == "Floating Mic Dictation":
                target_id = s.get("id")
                break
        if target_id:
            existing = db.get_session(target_id)
            prev_content = (existing.get("content") or "").strip() if existing else ""
            new_content = f"{prev_content}\n{clean}".strip() if prev_content else clean
            db.update_session(target_id, content=new_content)
        else:
            db.create_session(title="Floating Mic Dictation", content=clean)
    except Exception:
        pass


def _show_missing_dependency_error(message: str) -> None:
    print(f"[VX Voice Input] Missing runtime dependency: {message}", file=sys.stderr)
    print(
        "Install on Ubuntu/Debian with:\n"
        "  sudo apt install python3-pyqt6.qtwebengine python3-platformdirs gir1.2-ibus-1.0 gir1.2-secret-1",
        file=sys.stderr,
    )
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "VX Voice Input — Missing Dependency",
            f"{message}\n\n"
            "Install on Ubuntu/Debian:\n"
            "sudo apt install python3-pyqt6.qtwebengine python3-platformdirs gir1.2-ibus-1.0 gir1.2-secret-1",
        )
        root.destroy()
    except Exception:
        pass


def check_qt_webengine() -> tuple[bool, str]:
    try:
        from PyQt6 import QtWebEngineWidgets, QtWidgets  # noqa: F401

        return True, ""
    except Exception as exc:
        return False, str(exc)


def check_gtk_webkit() -> tuple[bool, str]:
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("WebKit2", "4.1")
        from gi.repository import Gtk, WebKit2  # noqa: F401

        return True, ""
    except Exception as exc:
        return False, str(exc)


class _BrowserLifecycleMixin:
    """Shared browser process cleanup for Qt and GTK desktop controllers."""

    def _app_url(self, host_mode: str) -> str:
        tok = self.state.auth_token
        if tok:
            return f"http://127.0.0.1:{self.port}/?host={host_mode}&token={tok}"
        return f"http://127.0.0.1:{self.port}/?host={host_mode}"

    def _terminate_browser(self) -> None:
        with self._lock:
            proc = self.browser_proc
            self.browser_proc = None
        if proc and proc.poll() is None:
            try:
                if hasattr(os, "killpg"):
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                else:
                    proc.terminate()
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass


class QtDesktopController(_BrowserLifecycleMixin):
    """Chromium-backed native desktop shell with Fixed-Size Floating HUD & System Tray."""

    def __init__(self, port: int, state: AppState, app_dir: Path | None = None, start_minimized: bool = False) -> None:
        self.port = port
        self.state = state
        self.app_dir = app_dir or DEFAULT_APP_DIR
        self.start_minimized = start_minimized
        self.browser_proc: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()
        self._quitting = False
        self._cancel_requested = False
        self._window = None
        self._webview = None
        self._pill = None
        self._pill_listening = False
        self._previous_ibus_engine: str | None = None
        self._control_server: hotkey.ControlSocketServer | None = None
        self._win_hotkey: hotkey.WindowsHotkeyListener | None = None

    def run(self) -> int:
        from PyQt6.QtCore import QObject, QPoint, Qt, QTimer, QUrl, pyqtSignal
        from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPen
        from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        from PyQt6.QtWidgets import (
            QApplication,
            QFileDialog,
            QHBoxLayout,
            QLabel,
            QMainWindow,
            QMenu,
            QPushButton,
            QSystemTrayIcon,
            QWidget,
        )

        controller = self

        class _Bridge(QObject):
            mode_switch = pyqtSignal(str, str)
            overlay_toggle = pyqtSignal(object)
            theme_changed = pyqtSignal(str)
            clipboard_set = pyqtSignal(str)
            pill_status = pyqtSignal(str)
            pill_state = pyqtSignal(str)  # idle | listening | processing | error
            pill_lang = pyqtSignal(str)
            control_cmd = pyqtSignal(str)

        bridge = _Bridge()

        app = QApplication.instance() or QApplication(sys.argv)
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("com.vespronix.vx-voice-input")
            except Exception:
                pass
        app.setApplicationName("VX Voice Input")
        app.setDesktopFileName("vx-voice-input")
        app.setQuitOnLastWindowClosed(False)

        icon_png = self.app_dir / "icon.png"
        icon_svg = self.app_dir / "icon.svg"
        app_icon = QIcon(str(icon_png)) if icon_png.exists() else QIcon(str(icon_svg))
        app.setWindowIcon(app_icon)

        tray_available = QSystemTrayIcon.isSystemTrayAvailable()

        class _HudIconButton(QPushButton):
            """Crisp vector-painted button (zero emojis) for the Floating HUD."""

            def __init__(self, kind: str, parent=None) -> None:
                super().__init__(parent)
                self.kind = kind
                self.mode = "idle"
                self.theme = "dark"
                self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                if kind == "mic":
                    self.setFixedSize(34, 34)
                else:
                    self.setFixedSize(26, 26)

            def paintEvent(self, _event) -> None:  # noqa: N802
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                w, h = self.width(), self.height()
                is_dark = self.theme != "light"

                if self.kind == "mic":
                    if self.mode == "listening":
                        bg = QColor("#EF4444")
                        fg = QColor("#FFFFFF")
                    elif self.mode == "processing":
                        bg = QColor("#F59E0B")
                        fg = QColor("#05130F")
                    elif self.mode == "error":
                        bg = QColor("#B91C1C")
                        fg = QColor("#FFFFFF")
                    else:
                        bg = QColor("#22B887" if is_dark else "#097352")
                        fg = QColor("#05130F" if is_dark else "#FFFFFF")
                    p.setBrush(bg)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(0, 0, w, h)

                    if self.mode == "listening":
                        # Draw crisp Stop square
                        p.setBrush(fg)
                        p.drawRoundedRect(12, 12, 10, 10, 2, 2)
                    else:
                        # Draw crisp minimalist Microphone glyph
                        pen = QPen(fg, 2.0)
                        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                        p.setPen(pen)
                        p.setBrush(fg)
                        p.drawRoundedRect(14, 8, 6, 11, 3, 3)
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.drawArc(10, 12, 14, 11, 180 * 16, 180 * 16)
                        p.drawLine(17, 23, 17, 26)
                        p.drawLine(13, 26, 21, 26)
                else:
                    if self.underMouse():
                        p.setBrush(QColor("#123027" if is_dark else "#DAEBE3"))
                        p.setPen(Qt.PenStyle.NoPen)
                        p.drawEllipse(0, 0, w, h)
                    fg = QColor("#B6C7C0" if is_dark else "#374942")
                    pen = QPen(fg, 1.8)
                    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    p.setPen(pen)
                    if self.kind == "expand":
                        p.drawLine(9, 17, 17, 9)
                        p.drawLine(11, 9, 17, 9)
                        p.drawLine(17, 9, 17, 15)
                    elif self.kind == "close":
                        p.drawLine(9, 9, 17, 17)
                        p.drawLine(17, 9, 9, 17)
                p.end()

        class _WaveformBars(QWidget):
            """Compact 3-bar audio activity indicator (color + motion, WCAG 1.4.1)."""

            def __init__(self, parent=None) -> None:
                super().__init__(parent)
                self.setFixedSize(16, 18)
                self.active = False
                self.phase = 0
                self.theme = "dark"
                self._timer = QTimer(self)
                self._timer.timeout.connect(self._tick)

            def set_active(self, active: bool) -> None:
                self.active = active
                if active:
                    self._timer.start(140)
                else:
                    self._timer.stop()
                    self.phase = 0
                self.update()

            def _tick(self) -> None:
                self.phase = (self.phase + 1) % 4
                self.update()

            def paintEvent(self, _event) -> None:  # noqa: N802
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                if self.active:
                    color = QColor("#22C58E" if self.theme != "light" else "#097352")
                    heights = [
                        (6, 14, 8),
                        (12, 8, 15),
                        (16, 12, 6),
                        (8, 16, 10),
                    ][self.phase]
                else:
                    color = QColor("#628A7C" if self.theme != "light" else "#4E6E63")
                    heights = (5, 9, 5)
                p.setBrush(color)
                p.setPen(Qt.PenStyle.NoPen)
                for i, bh in enumerate(heights):
                    x = i * 5 + 1
                    y = (18 - bh) // 2
                    p.drawRoundedRect(x, y, 3, bh, 1.5, 1.5)
                p.end()

        class _FloatingMicPill(QWidget):
            """Fixed-size (256x48), sticky, non-focus-stealing HUD following HIG standards."""

            def __init__(self) -> None:
                base_type = Qt.WindowType.Tool if sys.platform == "darwin" else Qt.WindowType.Window
                super().__init__(
                    None,
                    base_type
                    | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowStaysOnTopHint
                    | Qt.WindowType.WindowDoesNotAcceptFocus,
                )
                self._drag_pos: QPoint | None = None
                self._dragged = False
                self._theme = config_store.load_config().get("theme", "dark")
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
                if sys.platform == "darwin":
                    self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
                self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                self.setFixedSize(296, 48)
                self.setWindowTitle("VX Floating Mic")

                outer = QHBoxLayout(self)
                outer.setContentsMargins(0, 0, 0, 0)

                self.frame = QWidget(self)
                self.frame.setObjectName("vxPillFrame")
                row = QHBoxLayout(self.frame)
                row.setContentsMargins(7, 6, 8, 6)
                row.setSpacing(6)

                self.mic_btn = _HudIconButton("mic", self.frame)
                self.mic_btn.setToolTip("Start / Stop Voice Dictation")
                self.mic_btn.clicked.connect(controller._toggle_pill_dictation)

                self.lang_badge = QLabel(_format_lang_badge(config_store.load_config()), self.frame)
                self.lang_badge.setObjectName("vxLangBadge")
                self.lang_badge.setCursor(Qt.CursorShape.SizeAllCursor)
                self.lang_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

                self.wave = _WaveformBars(self.frame)
                self.wave.setCursor(Qt.CursorShape.SizeAllCursor)

                self.status_lbl = QLabel("VX Mic Ready", self.frame)
                self.status_lbl.setFixedWidth(112)
                self.status_lbl.setCursor(Qt.CursorShape.SizeAllCursor)
                self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
                self.frame.setCursor(Qt.CursorShape.SizeAllCursor)

                self.expand_btn = _HudIconButton("expand", self.frame)
                self.expand_btn.setToolTip("Open VX Voice Input Studio")
                self.expand_btn.clicked.connect(controller._show_main_window)

                self.close_btn = _HudIconButton("close", self.frame)
                self.close_btn.setToolTip("Cancel Dictation / Hide Floating Mic")
                self.close_btn.clicked.connect(controller._on_pill_close_clicked)

                row.addWidget(self.mic_btn)
                row.addWidget(self.lang_badge)
                row.addWidget(self.wave)
                row.addWidget(self.status_lbl)
                row.addWidget(self.expand_btn)
                row.addWidget(self.close_btn)
                outer.addWidget(self.frame)

                self.apply_theme(self._theme)
                self._restore_position()

            def apply_theme(self, theme: str) -> None:
                self._theme = "light" if theme == "light" else "dark"
                if self._theme == "light":
                    bg, border, fg = "#F5FBF8", "#097352", "#101D18"
                    badge_bg, badge_fg = "#DAEBE3", "#097352"
                else:
                    bg, border, fg = "#0B211B", "#22C58E", "#FFFFFF"
                    badge_bg, badge_fg = "#123027", "#22C58E"
                self.frame.setStyleSheet(
                    f"""
                    #vxPillFrame {{
                        background-color: {bg};
                        border: 1.5px solid {border};
                        border-radius: 24px;
                    }}
                    QLabel {{
                        color: {fg};
                        font-family: 'Inter', 'Noto Sans', sans-serif;
                        font-size: 12px;
                        font-weight: 600;
                    }}
                    #vxLangBadge {{
                        background-color: {badge_bg};
                        color: {badge_fg};
                        border-radius: 8px;
                        padding: 2px 6px;
                        font-size: 10px;
                        font-weight: 700;
                    }}
                    """
                )
                for btn in (self.mic_btn, self.expand_btn, self.close_btn):
                    btn.theme = self._theme
                    btn.update()
                self.wave.theme = self._theme
                self.wave.update()

            def set_lang_badge(self, text: str) -> None:
                self.lang_badge.setText(text or "UR")

            def _restore_position(self) -> None:
                screen = app.primaryScreen()
                if not screen:
                    return
                geo = screen.availableGeometry()
                cfg = config_store.load_config()
                saved_x = cfg.get("pill_x")
                saved_y = cfg.get("pill_y")
                if isinstance(saved_x, int) and isinstance(saved_y, int):
                    x = max(geo.left(), min(saved_x, geo.right() - self.width()))
                    y = max(geo.top(), min(saved_y, geo.bottom() - self.height()))
                    self.move(x, y)
                else:
                    self.move(max(geo.left(), geo.right() - self.width() - 24), max(geo.top(), geo.bottom() - self.height() - 28))

            def set_state(self, state_name: str) -> None:
                self.mic_btn.mode = state_name
                self.mic_btn.update()
                self.wave.set_active(state_name == "listening")

            def set_status(self, text: str) -> None:
                display = (text or "VX Mic Ready").strip()
                if len(display) > 18:
                    display = display[:17] + "…"
                self.status_lbl.setText(display)

            def mousePressEvent(self, event) -> None:  # noqa: N802
                if event.button() == Qt.MouseButton.LeftButton:
                    self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    self._dragged = False
                    event.accept()

            def mouseMoveEvent(self, event) -> None:  # noqa: N802
                if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
                    self.move(event.globalPosition().toPoint() - self._drag_pos)
                    self._dragged = True
                    event.accept()

            def mouseReleaseEvent(self, event) -> None:  # noqa: N802
                if self._dragged:
                    try:
                        config_store.save_config({"pill_x": self.x(), "pill_y": self.y()})
                    except Exception:
                        pass
                self._drag_pos = None
                self._dragged = False
                event.accept()

        pill = _FloatingMicPill()
        self._pill = pill
        self._bridge = bridge

        bridge.pill_status.connect(pill.set_status)
        bridge.pill_state.connect(pill.set_state)
        bridge.pill_lang.connect(pill.set_lang_badge)
        bridge.theme_changed.connect(pill.apply_theme)

        def _handle_control_cmd(cmd: str) -> None:
            if cmd == "toggle_mic":
                self._toggle_pill_dictation()
            elif cmd == "show":
                self._show_main_window()

        bridge.control_cmd.connect(_handle_control_cmd)
        if sys.platform == "win32":
            win_hk = hotkey.WindowsHotkeyListener(
                on_trigger=lambda: bridge.control_cmd.emit("toggle_mic"),
                binding=config_store.load_config().get("global_hotkey", hotkey.DEFAULT_BINDING),
            )
            win_hk.start()
            self._win_hotkey = win_hk
            self.state.on_hotkey_update = win_hk.update_binding
            self.state.on_hotkey_status = lambda: bool(win_hk.registered)
        else:
            ctrl_srv = hotkey.ControlSocketServer(on_command=lambda cmd: bridge.control_cmd.emit(cmd))
            try:
                ctrl_srv.start()
                self._control_server = ctrl_srv
            except Exception:
                self._control_server = None

        class _AppWindow(QMainWindow):
            def closeEvent(self, event) -> None:  # noqa: N802
                try:
                    config_store.save_config({"window_w": self.width(), "window_h": self.height()})
                except Exception:
                    pass
                if controller._quitting or not tray_available:
                    controller._quitting = True
                    controller.state.live_stt.stop()
                    controller._terminate_browser()
                    event.accept()
                    app.quit()
                else:
                    event.ignore()
                    self.hide()
                    pill.show()
                    pill.raise_()

        class _AppPage(QWebEnginePage):
            def __init__(self, parent=None) -> None:
                super().__init__(parent)
                self.featurePermissionRequested.connect(self._on_permission_requested)

            def _on_permission_requested(self, origin: QUrl, feature) -> None:
                policy = (
                    QWebEnginePage.PermissionPolicy.PermissionGrantedByUser
                    if feature == QWebEnginePage.Feature.MediaAudioCapture
                    else QWebEnginePage.PermissionPolicy.PermissionDeniedByUser
                )
                self.setFeaturePermission(origin, feature, policy)

        window = _AppWindow()
        window.setWindowTitle("VX Voice Input")
        window.setMinimumSize(960, 540)
        screen = app.primaryScreen()
        cfg_win = config_store.load_config()
        default_w, default_h = 1280, 720
        if screen:
            geo = screen.availableGeometry()
            max_w = max(960, int(geo.width() * 0.85))
            max_h = max(540, int(geo.height() * 0.85))
            default_w = min(default_w, max_w)
            default_h = min(default_h, max_h)
        saved_w = cfg_win.get("window_w")
        saved_h = cfg_win.get("window_h")
        window.resize(
            int(saved_w) if isinstance(saved_w, int) and saved_w >= 960 else default_w,
            int(saved_h) if isinstance(saved_h, int) and saved_h >= 540 else default_h,
        )
        window.setWindowIcon(app_icon)

        webview = QWebEngineView(window)
        page = _AppPage(webview)
        webview.setPage(page)
        page.setBackgroundColor(QColor("#05130F"))

        settings = webview.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        if hasattr(QWebEngineSettings.WebAttribute, "JavascriptClipboardPaste"):
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptClipboardPaste, True)

        def _on_download_requested(download) -> None:
            suggested = download.downloadFileName() or "dictation.txt"
            target_path, _ = QFileDialog.getSaveFileName(
                window,
                "Export Dictation Session",
                os.path.join(os.path.expanduser("~"), suggested),
                "All Files (*);;Text Files (*.txt);;Markdown Files (*.md)",
            )
            if not target_path:
                download.cancel()
                return
            download.setDownloadDirectory(os.path.dirname(target_path))
            download.setDownloadFileName(os.path.basename(target_path))
            download.accept()

        page.profile().downloadRequested.connect(_on_download_requested)

        window.setCentralWidget(webview)
        self._window = window
        self._webview = webview
        self._app = app

        def _quit_completely() -> None:
            self._quitting = True
            self.state.live_stt.stop()
            if self._control_server is not None:
                self._control_server.stop()
            if self._win_hotkey is not None:
                self._win_hotkey.stop()
            if self._previous_ibus_engine:
                ibus_setup.restore_engine(self._previous_ibus_engine)
                self._previous_ibus_engine = None
            self._terminate_browser()
            pill.hide()
            window.close()
            app.quit()

        if tray_available:
            tray = QSystemTrayIcon(app_icon, window)
            tray.setToolTip("VX Voice Input")
            menu = QMenu()
            act_open = QAction("Open VX Voice Input", menu)
            act_open.triggered.connect(self._show_main_window)
            act_pill = QAction("Show / Hide Floating Mic", menu)
            act_pill.triggered.connect(lambda: pill.hide() if pill.isVisible() else pill.show())
            act_quit = QAction("Quit VX Voice Input", menu)
            act_quit.triggered.connect(_quit_completely)
            menu.addAction(act_open)
            menu.addAction(act_pill)
            menu.addSeparator()
            menu.addAction(act_quit)
            tray.setContextMenu(menu)
            tray.activated.connect(
                lambda reason: self._show_main_window()
                if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick)
                else None
            )
            tray.show()

        def _apply_mode_switch(mode: str, browser: str) -> None:
            if mode == "browser":
                self.state.runtime_mode = "browser"
                self.state.last_heartbeat = time.time()
                self._terminate_browser()
                try:
                    proc = browsers.launch_browser_app(browser, self._app_url("browser"))
                    with self._lock:
                        self.browser_proc = proc
                    window.hide()
                except Exception as exc:
                    self.state.runtime_mode = "native"
                    print(f"[VX Voice Input] Failed to launch browser: {exc}", file=sys.stderr)
            else:
                self.state.runtime_mode = "native"
                self._terminate_browser()
                webview.setUrl(QUrl(self._app_url("native")))
                window.show()
                window.raise_()
                window.activateWindow()

        def _apply_overlay_toggle(req_visible) -> None:
            if req_visible == "reset":
                pill._restore_position()
                pill.show()
                pill.raise_()
                return
            target = (not pill.isVisible()) if req_visible is None else bool(req_visible)
            if target:
                pill.show()
                pill.raise_()
            else:
                pill.hide()

        bridge.mode_switch.connect(_apply_mode_switch)
        bridge.overlay_toggle.connect(_apply_overlay_toggle)
        bridge.clipboard_set.connect(lambda txt: text_inject.copy_to_clipboard(txt, qt_clipboard=app.clipboard()))
        self.state.on_mode_switch = lambda m, b: bridge.mode_switch.emit(m, b)
        self.state.on_theme_change = lambda t: bridge.theme_changed.emit(t)
        self.state.on_clipboard_set = lambda txt: (bridge.clipboard_set.emit(txt) or True)

        def _handle_overlay_toggle(req_visible) -> bool:
            if req_visible == "reset":
                bridge.overlay_toggle.emit("reset")
                return True
            target = (not pill.isVisible()) if req_visible is None else bool(req_visible)
            bridge.overlay_toggle.emit(target)
            return target

        self.state.on_overlay_toggle = _handle_overlay_toggle

        watchdog = QTimer(window)

        def _check_browser_heartbeat() -> None:
            if self._quitting or self.state.runtime_mode != "browser":
                return
            idle_secs = time.time() - self.state.last_heartbeat
            proc_dead = self.browser_proc is not None and self.browser_proc.poll() is not None
            if (proc_dead and idle_secs > 15) or idle_secs > 30:
                _quit_completely()

        watchdog.timeout.connect(_check_browser_heartbeat)
        watchdog.start(2500)

        webview.setUrl(QUrl(self._app_url("native")))
        if not self.start_minimized or not tray_available:
            window.show()

        if self.start_minimized or config_store.load_config().get("overlay_enabled", True):
            pill.show()
            if sys.platform == "win32":
                try:
                    import ctypes

                    hwnd = int(pill.winId())
                    GWL_EXSTYLE = -20
                    WS_EX_NOACTIVATE = 0x08000000
                    WS_EX_TOPMOST = 0x00000008
                    user32 = ctypes.windll.user32
                    ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_NOACTIVATE | WS_EX_TOPMOST)
                except Exception:
                    pass
            pill.raise_()

        return app.exec()

    def _show_main_window(self) -> None:
        if self._window:
            self._window.show()
            self._window.raise_()
            self._window.activateWindow()

    def _on_pill_close_clicked(self) -> None:
        if self._pill_listening:
            # Frictionless cancel during active dictation without committing text
            self._cancel_requested = True
            self._bridge.pill_status.emit("Canceling...")
            self.state.live_stt.stop()
            text_inject.send_ibus_preedit("")
        elif self._pill:
            self._pill.hide()

    def _toggle_pill_dictation(self) -> None:
        cfg = config_store.load_config()
        is_browser_mode = self.state.runtime_mode == "browser" or cfg.get("mode") == "browser"

        if self._pill_listening:
            self._bridge.pill_state.emit("processing")
            self._bridge.pill_status.emit("Finishing...")
            if is_browser_mode and self.state.has_browser_bridge():
                self.state.emit_browser_cmd("stop")
            else:
                self.state.live_stt.stop()
            return

        if is_browser_mode and not cfg.get("api_key"):
            if not self.state.has_browser_bridge():
                logger.log_event("hud", "browser_bridge_unavailable", level="WARN")
                self._bridge.pill_state.emit("error")
                self._bridge.pill_status.emit("Open Browser")
                self._show_main_window()
                return
            self._cancel_requested = False
            self._pill_listening = True
            self._bridge.pill_lang.emit(_format_lang_badge(cfg))
            self._bridge.pill_state.emit("listening")
            self._bridge.pill_status.emit("Listening...")
            if cfg.get("audio_chime", True):
                chime.play_chime("start")
            injection_mode = (cfg.get("injection_mode") or "auto").strip().lower()
            prev_engine = ibus_setup.activate_for_dictation() if injection_mode in ("auto", "ibus") else None
            self._previous_ibus_engine = prev_engine
            sub_q = self.state.subscribe_browser_stt()
            self.state.emit_browser_cmd("start")
            logger.log_event("hud", f"floating_mic_start mode=browser lang={cfg.get('input_language', 'ur-PK')}")

            def _browser_loop() -> None:
                acc = TranscriptAccumulator()
                live_typer = (
                    text_inject.LiveCursorTyper()
                    if (sys.platform in ("win32", "darwin") and injection_mode != "clipboard")
                    else None
                )
                translated_final = ""
                try:
                    while True:
                        try:
                            ev = sub_q.get(timeout=0.5)
                        except queue.Empty:
                            continue
                        et = ev.get("type")
                        txt = str(ev.get("text") or "").strip()
                        if et == "interim" and txt:
                            acc.on_interim(txt)
                            if sys.platform.startswith("linux"):
                                text_inject.send_ibus_preedit(acc.preedit_window(220))
                            elif live_typer is not None:
                                live_typer.update_live(acc.full_text())
                            self._bridge.pill_status.emit(txt)
                        elif et == "final" and txt:
                            acc.on_final(txt)
                            if sys.platform.startswith("linux"):
                                text_inject.send_ibus_preedit(acc.preedit_window(220))
                            elif live_typer is not None:
                                live_typer.update_live(acc.full_text())
                            self._bridge.pill_status.emit(txt)
                        elif et == "error":
                            logger.log_event("hud", f"browser_stt_error {txt}", level="ERROR")
                            self._bridge.pill_state.emit("error")
                            self._bridge.pill_status.emit(txt or "Browser error")
                            break
                        elif et == "done":
                            translated_final = txt
                            break
                finally:
                    self.state.unsubscribe_browser_stt(sub_q)
                    self._pill_listening = False

                if self._cancel_requested:
                    if sys.platform.startswith("linux"):
                        text_inject.send_ibus_preedit("")
                    elif live_typer is not None and live_typer.typed_text:
                        live_typer.cancel()
                    if cfg.get("audio_chime", True):
                        chime.play_chime("stop")
                    ibus_setup.restore_engine(prev_engine)
                    self._previous_ibus_engine = None
                    self._bridge.pill_state.emit("idle")
                    self._bridge.pill_status.emit("Canceled")
                    return

                raw = translated_final or acc.finalize()
                if not raw:
                    if sys.platform.startswith("linux"):
                        text_inject.send_ibus_preedit("")
                    elif live_typer is not None and live_typer.typed_text:
                        live_typer.cancel()
                    if cfg.get("audio_chime", True):
                        chime.play_chime("stop")
                    ibus_setup.restore_engine(prev_engine)
                    self._previous_ibus_engine = None
                    self._bridge.pill_state.emit("idle")
                    self._bridge.pill_status.emit("VX Mic Ready")
                    return

                final_text = rule_polish.apply_rule_polish(
                    raw,
                    lang_code=cfg.get("target_language") if (translated_final and cfg.get("target_language") != "none") else cfg.get("input_language", "ur-PK"),
                    custom_dictionary=cfg.get("custom_dictionary", []),
                )

                def _gui_cb(val: str) -> bool:
                    self._bridge.clipboard_set.emit(val)
                    return True

                if live_typer is not None and live_typer.active:
                    ok = live_typer.commit_final(final_text)
                    status_msg = ("Typed (Win32)" if sys.platform == "win32" else "Typed (macOS)") if ok else "Error"
                    if not ok:
                        ok, status_msg = text_inject.inject_text(final_text, injection_mode=injection_mode, clipboard_setter=_gui_cb)
                else:
                    ok, status_msg = text_inject.inject_text(final_text, injection_mode=injection_mode, clipboard_setter=_gui_cb)

                if ok and cfg.get("save_floating_history", True):
                    _save_floating_dictation(final_text)
                if cfg.get("audio_chime", True):
                    chime.play_chime("stop")
                if prev_engine:
                    time.sleep(0.15)
                    ibus_setup.restore_engine(prev_engine)
                    self._previous_ibus_engine = None
                logger.log_event("hud", f"floating_mic_done mode=browser ok={ok} status={status_msg}")
                self._bridge.pill_state.emit("idle" if ok else "error")
                self._bridge.pill_status.emit(status_msg)

            threading.Thread(target=_browser_loop, daemon=True).start()
            return

        api_key = cfg.get("api_key", "")
        if not api_key:
            logger.log_event("hud", "missing_api_key", level="WARN")
            self._bridge.pill_state.emit("error")
            self._bridge.pill_status.emit("Add API Key")
            self._show_main_window()
            return

        logger.log_event("hud", f"floating_mic_start mode=api lang={cfg.get('input_language', 'ur-PK')}")

        self._cancel_requested = False
        self._pill_listening = True
        self._bridge.pill_lang.emit(_format_lang_badge(cfg))
        self._bridge.pill_state.emit("listening")
        self._bridge.pill_status.emit("Listening...")

        if cfg.get("audio_chime", True):
            chime.play_chime("start")

        injection_mode = (cfg.get("injection_mode") or "auto").strip().lower()
        prev_engine: str | None = None
        if injection_mode in ("auto", "ibus"):
            prev_engine = ibus_setup.activate_for_dictation()
            self._previous_ibus_engine = prev_engine

        sub_q = self.state.live_stt.subscribe()

        def _listen_loop() -> None:
            acc = TranscriptAccumulator()
            live_typer = (
                text_inject.LiveCursorTyper()
                if (sys.platform in ("win32", "darwin") and injection_mode != "clipboard")
                else None
            )
            try:
                while True:
                    try:
                        event = sub_q.get(timeout=0.5)
                    except queue.Empty:
                        if not self.state.live_stt.running:
                            break
                        continue
                    etype = event.get("type")
                    if etype == "status":
                        self._bridge.pill_status.emit(str(event.get("message") or "Listening..."))
                    elif etype == "interim":
                        txt = str(event.get("text") or "").strip()
                        if txt:
                            acc.on_interim(txt)
                            if sys.platform.startswith("linux"):
                                text_inject.send_ibus_preedit(acc.preedit_window(220))
                            elif live_typer is not None:
                                live_typer.update_live(acc.full_text())
                            self._bridge.pill_status.emit(txt)
                    elif etype == "final":
                        chunk = str(event.get("text") or "").strip()
                        if chunk:
                            acc.on_final(chunk)
                            if sys.platform.startswith("linux"):
                                text_inject.send_ibus_preedit(acc.preedit_window(220))
                            elif live_typer is not None:
                                live_typer.update_live(acc.full_text())
                            self._bridge.pill_status.emit(chunk)
                    elif etype == "turn_complete":
                        acc.on_turn_complete()
                        if sys.platform.startswith("linux"):
                            text_inject.send_ibus_preedit(acc.preedit_window(220))
                        elif live_typer is not None:
                            live_typer.update_live(acc.full_text())
                    elif etype == "error":
                        self._bridge.pill_state.emit("error")
                        self._bridge.pill_status.emit(str(event.get("message") or "Error"))
                    elif etype == "stopped":
                        break
            finally:
                self.state.live_stt.unsubscribe(sub_q)
                self._pill_listening = False

            if self._cancel_requested:
                if sys.platform.startswith("linux"):
                    text_inject.send_ibus_preedit("")
                elif live_typer is not None and live_typer.typed_text:
                    live_typer.cancel()
                if cfg.get("audio_chime", True):
                    chime.play_chime("stop")
                ibus_setup.restore_engine(prev_engine)
                self._previous_ibus_engine = None
                self._bridge.pill_state.emit("idle")
                self._bridge.pill_status.emit("Canceled")
                return

            raw_text = acc.finalize()
            if not raw_text:
                if sys.platform.startswith("linux"):
                    text_inject.send_ibus_preedit("")
                elif live_typer is not None and live_typer.typed_text:
                    live_typer.cancel()
                if cfg.get("audio_chime", True):
                    chime.play_chime("stop")
                ibus_setup.restore_engine(prev_engine)
                self._previous_ibus_engine = None
                self._bridge.pill_state.emit("idle")
                self._bridge.pill_status.emit("VX Mic Ready")
                return

            self._bridge.pill_state.emit("processing")
            final_text = raw_text
            try:
                self._bridge.pill_status.emit("Polishing...")
                res = gemini_api.polish_and_translate(
                    text=raw_text,
                    source_lang=cfg.get("input_language", "ur-PK"),
                    target_lang=cfg.get("target_language", "none"),
                    api_key=api_key,
                    model_pref=cfg.get("translate_model", "auto"),
                    smart_polish=bool(cfg.get("smart_polish", True)),
                    custom_dictionary=cfg.get("custom_dictionary", []),
                )
                final_text = (res.get("text") or raw_text).strip()
            except Exception:
                pass

            # Thread-safe clipboard setter dispatched onto the Qt GUI thread if fallback is needed.
            def _gui_clipboard_set(val: str) -> bool:
                self._bridge.clipboard_set.emit(val)
                return True

            if live_typer is not None and live_typer.active:
                ok = live_typer.commit_final(final_text)
                if ok:
                    status_msg = "Typed (Win32)" if sys.platform == "win32" else "Typed (macOS)"
                else:
                    ok, status_msg = text_inject.inject_text(
                        final_text,
                        qt_clipboard=None,
                        injection_mode=injection_mode,
                        clipboard_setter=_gui_clipboard_set,
                    )
            else:
                ok, status_msg = text_inject.inject_text(
                    final_text,
                    qt_clipboard=None,
                    injection_mode=injection_mode,
                    clipboard_setter=_gui_clipboard_set,
                )
            if ok and cfg.get("save_floating_history", True):
                _save_floating_dictation(final_text)
            if cfg.get("audio_chime", True):
                chime.play_chime("stop")
            if prev_engine:
                time.sleep(0.15)
                ibus_setup.restore_engine(prev_engine)
                self._previous_ibus_engine = None
            logger.log_event("hud", f"floating_mic_done mode=api ok={ok} status={status_msg}")
            self._bridge.pill_state.emit("idle" if ok else "error")
            self._bridge.pill_status.emit(status_msg)

        threading.Thread(target=_listen_loop, daemon=True).start()
        try:
            self.state.live_stt.start(
                api_key=api_key,
                model_pref=cfg.get("transcribe_model", "auto"),
                input_language=cfg.get("input_language", "ur-PK"),
                smart_polish=bool(cfg.get("smart_polish", True)),
                audio_device=cfg.get("audio_device", "default"),
            )
        except Exception as exc:
            self._pill_listening = False
            self._bridge.pill_state.emit("error")
            self._bridge.pill_status.emit(str(exc))


class DesktopController(_BrowserLifecycleMixin):
    """Primary entrypoint: uses PyQt6 WebEngine if installed, else GTK3 + WebKit2GTK 4.1."""

    def __init__(self, port: int, state: AppState, app_dir: Path | None = None, start_minimized: bool = False) -> None:
        self.port = port
        self.state = state
        self.app_dir = app_dir or DEFAULT_APP_DIR
        self.start_minimized = start_minimized
        self.browser_proc: subprocess.Popen[bytes] | None = None
        self.window = None
        self.webview = None
        self._lock = threading.Lock()
        self._switching_to_browser = False
        self._quitting = False

    def request_mode_switch(self, mode: str, browser: str) -> None:
        from gi.repository import GLib

        GLib.idle_add(self._apply_mode_switch_on_ui_thread, mode, browser)

    def _apply_mode_switch_on_ui_thread(self, mode: str, browser: str) -> bool:
        if mode == "browser":
            self._switching_to_browser = True
            self.state.runtime_mode = "browser"
            self.state.last_heartbeat = time.time()
            self._terminate_browser()
            try:
                proc = browsers.launch_browser_app(browser, self._app_url("browser"))
                with self._lock:
                    self.browser_proc = proc
                if self.window:
                    self.window.hide()
            except Exception as exc:
                self._switching_to_browser = False
                self.state.runtime_mode = "native"
                print(f"[VX Voice Input] Failed to launch browser: {exc}", file=sys.stderr)
        else:
            self._switching_to_browser = False
            self.state.runtime_mode = "native"
            self._terminate_browser()
            if self.window and self.webview:
                self.webview.load_uri(self._app_url("native"))
                self.window.show_all()
                self.window.present()
        return False

    def _start_heartbeat_watchdog(self) -> None:
        def _watch() -> None:
            from gi.repository import GLib

            while not self._quitting:
                time.sleep(2.5)
                if self.state.runtime_mode != "browser":
                    continue
                idle_secs = time.time() - self.state.last_heartbeat
                proc_dead = self.browser_proc is not None and self.browser_proc.poll() is not None
                if (proc_dead and idle_secs > 15) or idle_secs > 30:
                    self._quitting = True
                    GLib.idle_add(self._quit_app)
                    break

        threading.Thread(target=_watch, daemon=True).start()

    def _quit_app(self) -> bool:
        from gi.repository import Gtk

        self._quitting = True
        self.state.live_stt.stop()
        self._terminate_browser()
        Gtk.main_quit()
        return False

    def _run_gtk(self) -> int:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("WebKit2", "4.1")
        from gi.repository import Gdk, Gtk, WebKit2

        self.state.on_mode_switch = self.request_mode_switch

        window = Gtk.Window(title="VX Voice Input")
        window.set_default_size(1120, 760)
        window.set_size_request(820, 620)
        window.set_position(Gtk.WindowPosition.CENTER)
        window.set_wmclass("vx-voice-input", "vx-voice-input")

        icon_png = self.app_dir / "icon.png"
        icon_svg = self.app_dir / "icon.svg"
        if icon_png.exists():
            try:
                window.set_icon_from_file(str(icon_png))
            except Exception:
                pass
        elif icon_svg.exists():
            try:
                window.set_icon_from_file(str(icon_svg))
            except Exception:
                pass

        settings = WebKit2.Settings()
        settings.set_enable_javascript(True)
        settings.set_enable_media_stream(True)
        settings.set_enable_webaudio(True)
        settings.set_enable_developer_extras(False)
        if hasattr(WebKit2, "HardwareAccelerationPolicy"):
            settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)

        webview = WebKit2.WebView.new_with_settings(settings)

        def on_permission_request(_view, request) -> bool:
            if isinstance(request, WebKit2.UserMediaPermissionRequest):
                request.allow()
                return True
            return False

        def on_decide_policy(_view, decision, decision_type) -> bool:
            if decision_type == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
                decision.ignore()
                return True
            return False

        def on_delete_event(_win, _event) -> bool:
            self._quit_app()
            return True

        webview.connect("permission-request", on_permission_request)
        webview.connect("decide-policy", on_decide_policy)
        window.connect("delete-event", on_delete_event)

        rgba = Gdk.RGBA()
        rgba.parse("#05130F")
        webview.set_background_color(rgba)

        window.add(webview)
        webview.load_uri(self._app_url("native"))

        self.window = window
        self.webview = webview
        window.show_all()

        self._start_heartbeat_watchdog()
        Gtk.main()
        return 0

    def run(self) -> int:
        qt_ok, _qt_err = check_qt_webengine()
        if qt_ok:
            return QtDesktopController(
                port=self.port,
                state=self.state,
                app_dir=self.app_dir,
                start_minimized=self.start_minimized,
            ).run()

        gtk_ok, gtk_err = check_gtk_webkit()
        if gtk_ok:
            print(
                "[VX Voice Input] Using GTK3/WebKit2 fallback. "
                "Install python3-pyqt6.qtwebengine for Chromium fonts & Floating HUD.",
                file=sys.stderr,
            )
            return self._run_gtk()

        _show_missing_dependency_error(f"Neither PyQt6 WebEngine nor GTK3/WebKit2GTK 4.1 is available ({gtk_err}).")
        return 1
