# Changelog

All notable changes to **VX Voice Input** are documented in this file.

## [3.0.1] - 2027-01-01
### Added
- **Microsoft Store MSIX Packaging:** Added `packaging/windows/AppxManifest.xml.in` and `packaging/windows/build-msix.ps1` using Partner Center identity `Vespronix.VXVoiceInput` (`Store ID: 9NWFQR3T8HGQ`), generating required Store tile assets and `.msix` packages on Windows CI builds.
- **Automated Microsoft Store Publishing Workflow:** Added `.github/workflows/publish-msstore.yml` powered by `microsoft/microsoft-store-apppublisher@v1.4` (safely skips until API secrets are configured) plus setup guide `packaging/windows/MICROSOFT_STORE.md`.
- **Store Certification Compliance:** Added `paths.is_msix_packaged()` (`GetCurrentPackageFullName`) so MSIX builds automatically disable external GitHub update prompts (`Policy 10.2.7`) and skip `HKCU\Run` registry edits (relying on `<desktop:StartupTask>`).

### Fixed
- **PyInstaller Antivirus Hygiene:** Disabled UPX compression (`upx=False`) in `packaging/windows/vx-voice-input.spec`.

## [3.0.0] - 2027-01-01
### Added
- **OWASP Security Hardening:** Added `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, loopback `Host` header DNS-rebinding protection, `POST /api/config/key` (`GET` returns `405`), and modular XSS allow-list HTML sanitizer (`app/sanitize.js`).
- **Auto-Stop on Silence:** Configurable `silence_timeout_sec` (`Off`, `30s`, `60s`, `120s`; default `60s`) with PCM RMS voice activity detection in `gemini_live.py` to protect user API quota.
- **Voice Commands (EN + UR):** Offline and AI-mode formatting commands (`new line`/`نئی سطر`, `new paragraph`/`نیا پیراگراف`, `question mark`/`سوالیہ نشان`, `exclamation mark`, `period`, `comma`) with Settings toggle.
- **Cross-OS Global Toggle Shortcut (`Ctrl + Alt + Space`):** Unified conflict-free default toggle shortcut across Linux, Windows, and macOS, plus native macOS `MacOSHotkeyListener` (`Quartz CGEventTap`) and KDE/XFCE desktop-aware guidance on Linux.
- **Live Microphone Test Meter:** Added `sample_input_level()` (`GET /api/audio/level`) and `Test Mic` RMS level bar in `Settings -> Audio`.
- **WCAG 2.2 AA & ISO 9241 Ergonomics:** Added `@media (prefers-reduced-motion: reduce)`, `#srAnnouncer` (`aria-live="polite"`), in-app keyboard shortcuts (`app/shortcuts.js`: `Ctrl+N`, `Ctrl+F`, `Ctrl+Shift+C`, `Esc`, `?`), and 5-second Undo Delete toast (`app/dialogs.js`) for both paragraphs and sessions.
- **Full JSON History Backup & SQLite Schema Versioning:** Added `PRAGMA user_version = 1`, `GET /api/backup/export`, and `POST /api/backup/import` with `Settings -> Privacy & Data` UI controls.
- **Modular Architecture & CI/CD:** Extracted `backend/floating_pill.py`, `app/sanitize.js`, `app/dialogs.js`, and `app/shortcuts.js`; wired silent error paths to `logger.py`; added `workflow_dispatch` to `.github/workflows/build-release.yml`; removed duplicate legacy docs under `src/`.

### Fixed
- **Browser Mode Floating Mic With Saved API Key:** Changed `window.py` check from `if is_browser_mode and not cfg.get("api_key"):` to `if is_browser_mode:`.
- **Browser Built-in Mic Consistency:** Switched Browser Built-in Mic to live raw dictation while speaking, with stop-only offline rule polish and stop-only translation.

## [2.6.1] - 2026-12-25
### Fixed
- **Ephemeral Linux IBus Engine (No Permanent GNOME Language Bar Clutter):** Removed permanent addition of `('ibus', 'vx-voice-input')` to `org.gnome.desktop.input-sources` and added automatic cleanup on startup. During active Floating Mic dictation on GNOME Wayland, `vx-voice-input` is activated temporarily and immediately removed from the taskbar language switcher on stop, keeping only the user's own keyboards (`en`, `ur`).
- **IBus Engine Metadata Hygiene:** Changed `<language>ur</language>` to `<language>other</language>` and added `<symbol>VX</symbol>` in `vx-voice-input.xml` (and `ibus_engine.py`) so it never collides with a user's Urdu keyboard (`ur₁` / `ur₂`).
- **Windows CI Logger Teardown:** Added `logger.close_logger()` and called it in `tests/test_v26_features.py` `tearDown()` to eliminate `WinError 32` file-lock errors on Windows.

## [2.6.0] - 2026-12-25
### Added
- **7-Day OWASP / NIST SP 800-92 Rolling Diagnostic Logger (`backend/logger.py`):** Daily rotation (`backupCount=7`), auto secret/token redaction, `Copy Debug Info` copies full 7-day logs by default, `Report a Bug` auto-populates recent errors & last 25 events in email AND copies full 7-day logs to clipboard, plus `Export 7-Day Logs` download button in `About`.
- **Unified 3-OS Icons:** Added multi-size Windows `vx-voice-input.ico` (`16`–`256px` wired into PyInstaller `spec`, Inno Setup `SetupIconFile`, and Win32 `AppUserModelID`) and macOS `vx-voice-input.icns` (wired into `spec`, `Info.plist`, and `build-macos.sh`).
- **macOS Safari Support:** Added built-in `Safari` detection and browser card shown exclusively on macOS (keeping Chrome & Edge on Linux/Windows).
- **Browser Mode Floating Mic Bridge & Offline Rule-Based Polish (`backend/rule_polish.py`):** Zero-API-key floating mic dictation across Linux/Windows/macOS using the active Browser Mode tab's `webkitSpeechRecognition` + offline rule-based cleanup (whitespace, stutters, `Custom Dictionary`, basic punctuation).

### Improved
- **Microsoft Edge Error Guidance:** Clear actionable status message and diagnostic log when Edge's speech backend returns a `network` error.

## [2.5.0] - 2026-12-25
### Added
- **Real-Time Word-by-Word Floating Mic Typing (Windows & macOS):** Added `LiveCursorTyper` (common-prefix diff with backspace + Unicode insertion) using `Win32 SendInput` on Windows and `CoreGraphics CGEventKeyboardSetUnicodeString` on macOS. Raw spoken text now appears live at the cursor while speaking and is cleanly replaced in-place with Smart Polish (+ Translation if enabled) on Stop.
- **macOS Native HUD & Permissions Polish:** Configured `Tool` + `WA_MacAlwaysShowToolWindow` (`NSPanel`) for the Floating Mic on macOS, added `NSAppleEventsUsageDescription` to `Info.plist`, switched `/api/open` on macOS to native `open`, hid disabled shortcut inputs per Apple HIG, and added Gatekeeper first-launch note in `README.md`.

### Changed
- **Stop-Only Polish & Translate (Studio & Floating Mics):** Removed mid-speech `turn_complete` auto-polish/translation in Studio API Mode so spoken words always remain live and visible in the spoken language while speaking; Smart Polish (and Translation when enabled) executes cleanly once when the user clicks Stop.

## [2.4.0] - 2026-12-25
### Fixed
- **Zero-Loss Long-Paragraph Dictation (Linux, Windows, macOS):** Added `TranscriptAccumulator` to preserve earlier clauses across breath/pause interim resets, flush on `turn_complete` and stop, extend stop-drain timeout to `1.8s`, cap IBus `preedit` window at `220` chars without losing full memory buffer, and raise Smart Polish `maxOutputTokens` to `4096`.
- **Windows Floating Mic Direct Typing & Copy:** Fixed Win32 `INPUT` union alignment (`40` bytes on 64-bit instead of broken `32` bytes), added batched `SendInput(KEYEVENTF_UNICODE)`, added thread-safe native Win32 `CF_UNICODETEXT` clipboard writer (eliminating Qt worker-thread clipboard drops), and applied `WS_EX_NOACTIVATE` on the floating pill HWND.
- **Windows Browser Detection:** Added `chrome.exe` / `msedge.exe` detection via `Program Files`, `LOCALAPPDATA`, and Registry `App Paths` (plus macOS `/Applications/*.app` detection).
- **Windows Global Shortcut:** Implemented native `Win32 RegisterHotKey` listener so custom shortcuts work system-wide on Windows without restart.
- **Cross-OS Audio Chimes & Single-Instance Lock:** Added Windows `winsound.PlaySound`, macOS `afplay`, Windows `CreateMutexW`, and native `os.startfile` / `open` data folder opening.

### Changed
- **OS-Aware Clean UI:** Completely hid Linux `IBus` settings and options on Windows and macOS; dynamically matched injection mode labels and keyring hints (`Windows DPAPI` / `macOS Keychain` / `Linux libsecret`).
- **Traditional Windows Setup Installer:** Added Inno Setup 6 script (`packaging/windows/installer.iss`) producing `VX-Voice-Input-2.4.0-Windows-x64-Setup.exe`.
- **Clear macOS Artifact Name:** Renamed output disk image to `VX-Voice-Input-2.4.0-macOS-AppleSilicon.dmg`.

## [2.3.0] - 2026-12-24
### Added
- **Custom Global Shortcut Recorder** in `Settings → Dictation` to capture and apply any custom key combination (default `<Control><Alt>v`).
- **Cross-Platform Native Windows & macOS Support:**
  - Windows: Win32 `SendInput(KEYEVENTF_UNICODE)` direct typing, `DPAPI` API key encryption, and `HKCU\...\Run` autostart.
  - macOS: `Keychain` secret storage, `LaunchAgent` autostart, and Accessibility paste with clipboard restore.
- **3-OS GitHub Actions Release Pipeline** (`ubuntu-latest`, `windows-latest`, `macos-latest`) building `.deb`, `.exe`, and `.dmg` plus `SHA256SUMS.txt` automatically on `v*` tags.
- `requirements.txt`, `packaging/windows/{vx-voice-input.spec,build-windows.ps1}`, and `packaging/macos/{vx-voice-input.spec,build-macos.sh}`.

### Changed
- **Auto-start** (`autostart: True`) and **Automatic Update Checks** (`auto_check_updates: True`) are now **ON by default**, including after `Reset Defaults` (users can disable anytime in `Settings → General`).

## [2.2.0] - 2026-12-24
### Added
- `DEBIAN/postinst` and `postrm` hooks running `ibus write-cache --system`.
- `backend/ibus_setup.py` for automatic `GNOME Input Sources` registration, engine switching on mic start, and keyboard restoration on stop.
- Continuous live `preedit` streaming (`collected + current_interim`) at the cursor with underlined IBus attribute and `do_process_key_event` keyboard pass-through.
- XDG Autostart (`--background`), local control IPC socket (`--toggle-mic` / `--show`), real start/stop audio chimes, Custom Dictionary, Floating Mic language badge, and non-intrusive GitHub Releases stable update checker.

### Changed
- Pinned `#sessionHeader` (`Copy Session`, `Select`, Contextual Action Bar) outside `#mainContentScroll`.
- Balanced `Noto Nastaliq Urdu` typography (`font_scale: 1.06`, `line_height: 2.1`), `max-width: 880px` editor measure, calmer card action buttons, and compact single-row topbar.

## [2.1.0] - 2026-12-24
### Fixed
- Enabled `JavascriptCanAccessClipboard` and native `/api/clipboard` endpoint so `Copy`, `Copy Session`, `Copy Selected`, and `Copy Debug Info` work reliably inside PyQt6 WebEngine.
- Connected `downloadRequested` to native `QFileDialog` so `Export Session (TXT/MD)` saves cleanly to disk.

### Changed
- Default theme switched to `System (Auto)` (`prefers-color-scheme`) with manual `Dark` / `Light` override.
- Standard 16:9 default window sizing (`1280×720`, clamped to 85% of screen, minimum `960×540`) with persisted `window_w` / `window_h`.
- Optical typography refined: `15px` Latin base and `1.25×` (~`18.75px`, `2.45` line-height) `Noto Nastaliq Urdu`.
- Converted Settings & About from popup modal into an inline 2-column Settings page.
- Replaced bottom floating action buttons with top pinned header bar + Contextual Action Bar (`X of Y selected`, `Select All / Deselect All`, `Done` + `Esc`) and moved selection checkboxes to Leading + Top-Aligned (`inset-inline-start`).
- Added sidebar `Search Sessions` and `Today / Yesterday / Older` date grouping.
- Added 4-way `SizeAllCursor` on draggable Floating HUD surfaces.

## [2.0.0] - 2026-12-24
### Added
- Official Linux **IBus Input Method Engine** (`ibus_engine.py` + `vx-voice-input.xml`) for zero-clipboard direct cursor typing (`preedit` + `commit_text`).
- Safe **Clipboard-Backup-and-Restore** fallback when IBus is not active.
- OS Keyring secret storage via `libsecret` (`GNOME Keyring` / `KWallet`) with `0600` file fallback.
- Standardized fixed-size (`256×48`) non-focus-stealing **Floating HUD** with animated waveform bars, vector icons, Dark/Light theme sync, and cancel-without-paste.
- Tabbed **Settings** (`General`, `Audio`, `Dictation`, `Privacy & Data`, `About`).
- **About** section with `Vespronix` branding, `Copy Debug Info`, and one-click `Report a Bug` (`mailto:support@vespronix.com`).
- Bilingual **English / Urdu (RTL)** UI internationalization (`i18n.js`).
- Microphone device selector (`PipeWire` / `PulseAudio` / `PyAudio`).
- Permanent `unittest` suite (`tests/`), AppStream metadata, GitHub templates/CI workflow, and multi-OS `packaging/` scaffolds (Linux, Windows, macOS).

## [1.2.0] - 2026-12-24
- Sticky, non-focus-stealing floating mic pill with saved coordinates (`pill_x`, `pill_y`) and XWayland support.

## [1.1.0] - 2026-12-23
- Floating Mic Pill, system tray, ephemeral port + `HttpOnly` session token, custom dialogs, and API key Show/Clear controls.

## [1.0.0] - 2026-12-23
- Standalone-first PyQt6 WebEngine shell, dual-mode inline card selector, 99-language Google Noto font catalog, Gemini Live STT + Smart Polish with HTTP 429 fallback, and unified SQLite `history.db`.
