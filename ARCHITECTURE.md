# VX VOICE INPUT — ARCHITECTURE SPECIFICATION (v3.0.0)

## 1. High-Level Dual-Mode Architecture

```text
+----------------------------------------------------------------------+
|                      VX Voice Input Desktop Shell                    |
|  - Primary: PyQt6 WebEngine (standalone native window + System Tray) |
|  - Fallback: GTK3 / WebKit2 (Linux)                                  |
|  - Floating HUD: Fixed-size (256x48), non-focus-stealing overlay     |
|  - UI Modules: i18n.js -> sanitize.js -> dialogs.js -> shortcuts.js  |
|                -> main.js (99 languages + Google Noto typography)    |
+---------------------------------+------------------------------------+
                                  |
                   Local Loopback REST + SSE Server
                        (127.0.0.1:8989, Auth Token)
                                  |
                 +----------------+----------------+
                 |                                 |
                 v                                 v
   [Browser Mode Backend]              [Gemini API Mode Backend]
   - Linux/Win: Chrome, Edge           - User-supplied BYOK key
   - macOS: Safari, Chrome, Edge       - Live WebSocket STT Router:
   - Dedicated --app= window             Primary: gemini-transcribe-live-1
   - W3C webkitSpeechRecognition         Backup:  gemini-3.5-transcribe-live
   - SSE Floating Mic Bridge           - Smart Polish & Translate Router:
     (/api/browser-bridge/*)             Primary: gemini-3.5-flash-lite
   - Offline rule_polish.py +            Backup:  gemini-3.1-flash-lite
     EN/UR voice commands              - Zero-loss TranscriptAccumulator
   - Zero API key required             - Auto-Stop on Silence (RMS VAD)
```

---

## 2. Audio, Dictation & Post-Processing Pipeline

- **Streaming Audio Capture (API Mode):** 16 kHz, 16-bit mono PCM streamed to Gemini Live WebSocket with automatic 10-minute session reconnection and `1.8s` stop-drain buffer.
- **Zero-Loss Long Paragraphs:** `TranscriptAccumulator` preserves finalized clauses across breath/pause interim resets while keeping Linux IBus preedit bounded to `preedit_window(220)`.
- **Auto-Stop on Silence:** Configurable `silence_timeout_sec` (`0` [Off], `30`, `60` [default], `120`) measures PCM RMS voice activity (`>= 180`) and transcript events to protect user API quota.
- **Stop-Only Polish & Translate:** Across both Studio Built-in Mic and Floating Mic HUD, raw spoken words stay live while speaking. Smart Polish (`API Mode`) or offline rule polish (`Browser Mode`) and optional Translation execute cleanly once on Stop.
- **Voice Commands (EN + UR):** Supports `new line`/`نئی سطر`, `new paragraph`/`نیا پیراگراف`, `question mark`/`سوالیہ نشان`, `exclamation mark`, `period`, and `comma` with a Settings toggle.
- **Live Mic Level Meter:** `backend/audio_devices.py` samples brief PCM RMS input levels (`GET /api/audio/level`) for the `Test Mic` bar in `Settings -> Audio`.

---

## 3. Cross-OS Text Injection & Global Toggle Shortcut

- **Floating Mic Text Injection (`backend/text_inject.py`):**
  - **Linux (Ubuntu GNOME Wayland):** Ephemeral official `IBus` IME (`ibus_engine.py`, `<language>other</language>`, `<symbol>VX</symbol>`) activates only during active dictation and removes itself from `org.gnome.desktop.input-sources` immediately on Stop so the user's taskbar language bar stays clean (`en`, `ur`). Falls back to `wl-copy` / `xclip` / `xdotool` clipboard restore when needed.
  - **Windows:** Real-time word-by-word `LiveCursorTyper` using properly aligned 40-byte Win32 `SendInput` (`KEYEVENTF_UNICODE`) + thread-safe `CF_UNICODETEXT` clipboard fallback.
  - **macOS:** Real-time word-by-word `LiveCursorTyper` using `CoreGraphics CGEventKeyboardSetUnicodeString` + clipboard fallback.
- **Global Toggle Shortcut (`backend/hotkey.py`):**
  - Default conflict-free toggle binding across **all 3 OSes**: `Ctrl + Alt + Space` (`<Control><Alt>space`) — press once to start, press again to stop (no Push-to-Talk).
  - **Linux:** GNOME custom keybinding IPC (`control.sock`); desktop-aware guidance for KDE Plasma / XFCE.
  - **Windows:** Native Win32 `RegisterHotKey` listener.
  - **macOS:** Native Quartz `CGEventTap` listener (`MacOSHotkeyListener`, requires Accessibility permission).

---

## 4. Security, Privacy & Diagnostics Model

- **Loopback-Only Binding:** Server binds strictly to `127.0.0.1`.
- **DNS-Rebinding Guard:** Validates `Host` header against `127.0.0.1`, `localhost`, and `[::1]`; rejects external hosts with `403`.
- **Per-Launch Session Auth:** Random `secrets.token_urlsafe(24)` enforced via `X-VX-Token` header or `HttpOnly; SameSite=Strict` cookie.
- **OWASP Security Headers:** Sends `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer` on every response.
- **API Key Protection:** Retrieved only via `POST /api/config/key` (`GET` returns `405`). Stored in OS Keyring (`libsecret` / `DPAPI` / `Keychain`) with `0600` file fallback. Zero keys embedded in source, packages, or logs.
- **XSS Defense:** `app/sanitize.js` enforces an allow-list HTML sanitizer on session loads, restores, and imports.
- **7-Day Rolling Diagnostic Logger (`backend/logger.py`):** OWASP / NIST SP 800-92 `TimedRotatingFileHandler` (`backupCount=7`, `0600`) with runtime secret/token redaction (constructed without literal `"AIza"` in source or `.pyc` bytecode). Powers `Copy Debug Info`, `Export 7-Day Logs`, and auto-populated `Report a Bug` emails.

---

## 5. OS-Native Storage & Modular Layout

- **Config (`config.json`, `0600` via `platformdirs`):**
  - Linux: `~/.config/vx-voice-input/config.json`
  - Windows: `%APPDATA%\VX-Voice-Input\config\config.json`
  - macOS: `~/Library/Application Support/VX-Voice-Input/config.json`
- **Unified History Database (`history.db` — SQLite WAL, `PRAGMA user_version = 1`):**
  - Shared across API Mode, Chrome, Edge, and Safari via `/api/sessions`.
  - Full versioned JSON export/import via `GET /api/backup/export` and `POST /api/backup/import`.
- **Key Modular Files:**
  - `backend/floating_pill.py` — Floating HUD badge formatting & history persistence helpers.
  - `app/sanitize.js` — Allow-list HTML XSS sanitizer.
  - `app/dialogs.js` — Screen-reader announcer (`#srAnnouncer`) & 5-second Undo Delete toast.
  - `app/shortcuts.js` — In-app keyboard shortcuts (`Ctrl+N`, `Ctrl+F`, `Ctrl+Shift+C`, `Esc`, `?`).
- **Accessibility & Ergonomics (WCAG 2.2 AA / ISO 9241):**
  - `@media (prefers-reduced-motion: reduce)` support, `aria-live="polite"` status announcements, full EN/UR (LTR/RTL) UI separation, and System/Light/Dark themes.
- **CI/CD & Packaging (`.github/workflows/build-release.yml`):**
  - Node 24-native actions across `ubuntu-latest`, `windows-latest`, and `macos-latest` with `workflow_dispatch`, compiling, running all 41 unit tests, secret-scanning source & bytecode, and publishing `.deb`, `.exe`, `.dmg`, and `SHA256SUMS.txt`.
