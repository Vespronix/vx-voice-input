# VX VOICE INPUT — PROJECT ROADMAP

**Repository:** `https://github.com/Vespronix/vx-voice-input`  
**Publisher:** Vespronix (`vespronix.com`, `support@vespronix.com`)  
**Latest Release:** **v3.0.0** (2027-01-01) — Linux (`.deb`), Windows (`x64-Setup.exe`), macOS (`AppleSilicon.dmg`), `SHA256SUMS.txt`

---

## Phase 0 — Pre-Training & Scaffolding
- [x] Create `vx-voice-input/` structure under `VX-Voice-Studio/`.
- [x] Lock product name (`VX Voice Input` / `vx-voice-input`), UX flow, and Gemini model router rules.
- [x] Copy legacy source into `src/` (original backup untouched).

## Phase 1 — Standalone-First Shell, Rebranding & Inline Setup UI
- [x] Standalone native desktop window (`PyQt6 WebEngine` primary, `GTK3/WebKit2` fallback).
- [x] Rebrand all strings, icons, and metadata to `VX Voice Input` / `Vespronix`.
- [x] Antigravity-style inline two-card selector (`Browser Mode` | `API Mode`).
- [x] OS-native directories (`platformdirs`) and unified SQLite `history.db`.

## Phase 2 — Gemini Live STT, Smart Polish, 99 Languages & Floating HUD
- [x] API key validation via `/v1beta/models`, Show/Hide & Clear Key controls.
- [x] Live API streaming STT (`gemini-transcribe-live-1` → `gemini-3.5-transcribe-live`) with 10-minute auto-reconnect and language-locked script rules (no Devanagari for `ur-PK`).
- [x] Smart Polish & translation router (`gemini-3.5-flash-lite` → `gemini-3.1-flash-lite`).
- [x] 99-language catalog with 1-to-1 Google Noto font profiles.
- [x] Standardized fixed-size (`256×48`) non-focus-stealing Floating HUD with waveform bars, theme sync, cancel button, and system tray.

## Phase 3 — Official IBus IME, Keyring & GitHub Release Pipeline (v2.0.0 – v2.3.0)
- [x] Official Linux `IBus` Input Method Engine (`ibus_engine.py` + `vx-voice-input.xml`) with safe Clipboard-Restore fallback.
- [x] OS Keyring secret storage (`libsecret` / `GNOME Keyring`, `Windows DPAPI`, `macOS Keychain`) with `0600` fallback.
- [x] Tabbed Settings (`General [EN/UR RTL]`, `Audio`, `Dictation`, `Privacy & Data`, `About`), SVG icons, `Copy Debug Info`, and `Report a Bug` (`mailto:support@vespronix.com`).
- [x] Auto-start (`XDG Autostart` / `HKCU Run` / `LaunchAgent`) and GitHub Releases 24h stable update checker enabled by default.
- [x] Node 24-native 3-OS GitHub Actions CI/CD workflow (`.deb`, `.exe`, `.dmg`, `SHA256SUMS.txt`) and SSH-signed commits on `Vespronix/vx-voice-input`.

## Phase 4 — Cross-OS Real-Time Typing, Diagnostics & Ephemeral IBus (v2.4.0 – v2.6.1)
- [x] Zero-loss `TranscriptAccumulator` for long-paragraph dictation (`1.8s` stop-drain, `preedit_window(220)`, `maxOutputTokens: 4096`).
- [x] Fixed 40-byte Win32 `INPUT` union, thread-safe `CF_UNICODETEXT` clipboard, `WS_EX_NOACTIVATE` pill, Inno Setup 6 Windows installer (`VX-Voice-Input-*-Windows-x64-Setup.exe`).
- [x] Real-time word-by-word `LiveCursorTyper` on Windows (`Win32 SendInput`) and macOS (`CoreGraphics CGEventKeyboardSetUnicodeString`), plus stop-only Smart Polish & Translation across Studio and Floating Mics.
- [x] OWASP/NIST SP 800-92 7-day rolling diagnostic logger (`backend/logger.py`) with automatic secret/token redaction and `Export 7-Day Logs`.
- [x] Unified multi-size icons (`.svg`, `.ico`, `.icns`), Windows `AppUserModelID`, macOS `Safari` support, and Edge error guidance.
- [x] Browser Mode Floating Mic SSE bridge (`/api/browser-bridge/*`) and offline rule-based polish (`backend/rule_polish.py`).
- [x] Ephemeral Linux `IBus` activation (`<language>other</language>`, `<symbol>VX</symbol>`) — zero permanent GNOME taskbar language bar clutter (`ur₁ / ur₂` eliminated).
- [x] Bytecode-safe secret leak guards preventing CPython `.pyc` constant-folding false positives.

## Phase 5 — Enterprise Security, Ergonomics & 3-OS Parity (v3.0.0 — Released 2027-01-01)
- [x] OWASP HTTP security headers (`Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`) and loopback `Host` header DNS-rebinding guard.
- [x] `POST /api/config/key` (`GET` returns `405`) and strict allow-list XSS HTML sanitizer (`app/sanitize.js`).
- [x] Fixed Browser Mode Floating Mic to honor Browser Mode even when a Gemini API key is saved.
- [x] Unified Browser Built-in Mic to live raw dictation while speaking with stop-only offline rule polish and translation.
- [x] Auto-Stop on Silence (`Off / 30s / 60s / 120s`, default `60s`) with PCM RMS voice activity detection in `gemini_live.py`.
- [x] English & Urdu Voice Commands (`new line`/`نئی سطر`, `new paragraph`/`نیا پیراگراف`, `question mark`/`سوالیہ نشان`, etc.) with Settings toggle.
- [x] Unified conflict-free default global **toggle** shortcut `Ctrl + Alt + Space` across Linux, Windows, and macOS (no Push-to-Talk).
- [x] Native macOS `MacOSHotkeyListener` (`Quartz CGEventTap`) and Linux KDE/XFCE non-GNOME shortcut guidance.
- [x] Live microphone RMS input level meter (`Test Mic` in `Settings -> Audio`).
- [x] WCAG 2.2 AA `@media (prefers-reduced-motion: reduce)`, `#srAnnouncer` (`aria-live="polite"`), in-app keyboard shortcuts guide (`app/shortcuts.js`), and 5-second Undo Delete toast (`app/dialogs.js`).
- [x] SQLite `PRAGMA user_version = 1` schema versioning and full JSON history backup/import (`GET /api/backup/export`, `POST /api/backup/import`).
- [x] Modular extraction (`backend/floating_pill.py`, `app/sanitize.js`, `app/dialogs.js`, `app/shortcuts.js`), logger wiring for silent errors, `workflow_dispatch` CI/CD trigger, and duplicate `src/` doc cleanup.
- [x] Full automated suite passing (**41/41** unit tests across Linux, Windows, and macOS) and verified **v3.0.0** GitHub Release with `SHA256SUMS.txt`.

---

## Next Milestone — Store Distribution & Code Signing
- [ ] Apply for free open-source Windows EV code signing (**SignPath Foundation**) to remove SmartScreen warnings.
- [ ] Publish package manifest to **Microsoft Winget**.
- [ ] Publish **Ubuntu Launchpad PPA** for seamless `apt` updates.
- [ ] Evaluate **Apple Developer ID** notarization / **Homebrew Cask** for macOS distribution.
