# VX Voice Input

**Speak in any language, write in any language.**

A standalone-first, cross-platform multilingual voice dictation and translation studio by **Vespronix** ([vespronix.com](https://vespronix.com)) — featuring **99 world languages**, per-language **Google Noto** typography, **Smart Polish** self-correction, a sticky non-focus-stealing **Floating Mic HUD**, **official direct cursor typing**, and privacy-first OS keyring storage.

- **Repository:** `https://github.com/vespronix/vx-voice-input`
- **Support:** `support@vespronix.com`
- **License:** MIT

---

## Features

- **Dual Mode:**
  - **Browser Mode (Free, Zero API Key):** Runs inside Google Chrome / Microsoft Edge using the W3C Web Speech API.
  - **API Mode (Standalone BYOK):** Uses your personal Gemini API key with live streaming STT (`gemini-transcribe-live-1` → `gemini-3.5-transcribe-live` fallback) and Smart Polish + Translation (`gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` HTTP 429 fallback).
- **Direct Cursor Typing (No Ctrl+V Needed):**
  - **Linux:** Official `IBus` Input Method Engine (`preedit` live preview + `commit_text`) with automatic `GNOME Input Sources` registration and keyboard restore.
  - **Windows:** Native Win32 `SendInput(KEYEVENTF_UNICODE)` zero-clipboard typing for all Unicode scripts including Urdu.
  - **macOS:** Accessibility-assisted paste with automatic clipboard backup & restore.
- **99 World Languages + 1-to-1 Google Noto Fonts:** Strict script lock (no Devanagari output for `ur-PK`), balanced `Noto Nastaliq Urdu` (`1.06×`, `2.1` line-height).
- **Smart Polish & Custom Dictionary:** Automatically resolves spoken self-corrections (e.g., *"laptop, sorry, tablet"* → *"tablet"*), fixes orthography/punctuation, and preserves exact spellings for user-defined terms.
- **Cross-Platform Autostart & Secure Key Storage:**
  - Auto-start enabled by default (`XDG Autostart` on Linux, `HKCU\...\Run` on Windows, `LaunchAgent` on macOS) — toggleable anytime in `Settings → General`.
  - Secrets stored in `libsecret` (`GNOME Keyring`), Windows `DPAPI`, or macOS `Keychain` with `0600` fallback.
- **Customizable Global Shortcut:** Record and apply any shortcut (default `Ctrl+Alt+V`) in `Settings → Dictation`.
- **Non-Intrusive Update Checker:** Checks GitHub Releases for stable versions every 24h (enabled by default) with a slim dismissible banner.
- **Bilingual UI (EN / UR RTL):** Full English LTR and Urdu RTL interface with `System (Auto)` / `Dark` / `Light` theme support.

---

## Downloads & Installation

All official builds are automatically produced for Linux, Windows, and macOS via **GitHub Actions** and published to the [latest GitHub Release](https://github.com/Vespronix/vx-voice-input/releases/latest) with `SHA256SUMS.txt`.

### Ubuntu / Debian (`.deb`)
```bash
sudo apt install ./vx-voice-input_<version>_all.deb
```

### Windows (`.exe`)
Download `VX-Voice-Input-<version>-Windows-x64-Setup.exe` from the [latest GitHub Release](https://github.com/Vespronix/vx-voice-input/releases/latest) and run the installer.

### macOS (`.dmg`)
Download `VX-Voice-Input-<version>-macOS-AppleSilicon.dmg` from the [latest GitHub Release](https://github.com/Vespronix/vx-voice-input/releases/latest), open it, and drag **VX Voice Input** into **Applications**. Grant Microphone & Accessibility permissions when prompted. *First launch (unsigned open-source build): Right-click **VX Voice Input** in Applications and choose **Open** once to allow Gatekeeper.*

---

## Local Development & Testing

```bash
# Run from source
python3 src/opt/vx-voice-input/launcher.py

# Compile check
python3 -m compileall -q src/opt/vx-voice-input

# Run unit tests
python3 -m unittest discover -s tests -v

# Build Linux .deb locally
bash packaging/linux/build-deb.sh
```

---

## Privacy & API Tier Notice

- **Zero Telemetry:** Vespronix collects no analytics, audio, transcripts, or keys.
- **Local History:** Dictation sessions are stored locally in SQLite (`history.db`).
- **Gemini API Free Tier:** Google AI Studio Free Tier prompts may be used by Google to improve products (**Paid Tier: No**). Exceeding Free Tier limits returns `HTTP 429` and never auto-charges.
