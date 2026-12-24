# Changelog

All notable changes to **VX Voice Input** are documented in this file.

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
