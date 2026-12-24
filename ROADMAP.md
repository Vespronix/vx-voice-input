# VX VOICE INPUT — PROJECT ROADMAP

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

## Phase 3 — International Standards, Official IBus IME, Tests & Multi-OS Packaging (v2.0.0)
- [x] Official Linux `IBus` Input Method Engine (`ibus_engine.py` + `vx-voice-input.xml`) with safe Clipboard-Restore fallback.
- [x] OS Keyring secret storage (`libsecret` / `GNOME Keyring`) with `0600` fallback.
- [x] Tabbed Settings (`General [EN/UR RTL]`, `Audio`, `Dictation`, `Privacy & Data`, `About`), SVG icons, `Copy Debug Info`, and `Report a Bug` (`mailto:support@vespronix.com`).
- [x] Automated `unittest` suite (`tests/`), AppStream XML, GitHub repo files & CI workflow, and multi-OS `packaging/` scaffolds (Linux, Windows, macOS).
- [x] Build & verify clean `vx-voice-input_2.2.0_all.deb` (IBus auto-setup + live preedit, XDG autostart, Ctrl+Alt+V hotkey, audio chime, custom dictionary, pinned session header, balanced Nastaliq sizing, GitHub stable release updater).

## Next Milestone — Public Release (v2.3.0) & Store Distribution
- [x] Cross-platform backend support: Windows (`SendInput` + `DPAPI` + `Run` registry) and macOS (`Keychain` + `LaunchAgent` + Accessibility paste).
- [x] Defaults enabled out-of-the-box: `autostart=True`, `auto_check_updates=True`, and Custom Global Shortcut recorder.
- [x] 3-OS GitHub Actions CI/CD workflow (`.deb`, `.exe`, `.dmg`, `SHA256SUMS.txt`) targeting `vespronix/vx-voice-input`.
- [x] Build & verify clean local `vx-voice-input_2.3.0_all.deb`.
- [ ] Push `v2.3.0` tag to `https://github.com/vespronix/vx-voice-input` to publish `.deb`, `.exe`, and `.dmg` on GitHub Releases.
- [ ] Publish Ubuntu Launchpad PPA and code-sign Windows/macOS binaries.
