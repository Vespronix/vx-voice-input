# VX VOICE INPUT — ARCHITECTURE SPECIFICATION

## 1. High-Level Dual-Mode Architecture

```text
+-------------------------------------------------------------------+
|                        VX Voice Input UI                          |
|  - Inline 2-Card Setup: [Browser Mode] | [API Mode]               |
|  - Multi-Session Editor (RTL/LTR auto, Copy/Select, Dark/Light)   |
+------------------------------+------------------------------------+
                               |
              +----------------+----------------+
              |                                 |
              v                                 v
  [Browser Mode Backend]              [Gemini API Mode Backend]
  - Launches Chrome/Edge              - Official google-genai SDK
    --app=http://127.0.0.1:PORT       - Live WebSocket STT Router:
    --user-data-dir=...                 Primary: gemini-transcribe-live-1
  - Uses W3C webkitSpeechRecognition    Backup:  gemini-3.5-transcribe-live
  - Zero API key required             - Translation Router:
                                        Primary: gemini-3.5-flash-lite
                                        Backup:  gemini-3.1-flash-lite
```

---

## 2. Audio & Translation Pipeline (API Mode)
- **Audio Input:** 16 kHz, 16-bit mono PCM streamed directly to the Gemini Live API WebSocket.
- **Session Continuity:** `gemini-transcribe-live-1` allows up to 10 minutes per continuous streaming session; client automatically reconnects seamlessly on session boundary without losing text.
- **Reality Check on Rate Limits:** At 25 audio tokens/sec, 1 minute of continuous human speech consumes only `1,500` tokens. Thus `50K TPM` handles ~33.3 minutes of speech per minute, and automatic fallback to `gemini-3.5-transcribe-live` (`20K TPM`, separate quota bucket) adds resilience against transient `HTTP 429` or server load spikes.
- **Key Validation:** On clicking `Save & Start`, validate the user's API key via `GET /v1beta/models` without leaking the key in logs or console output.

---

## 3. OS-Native Storage & Cross-Mode History Sync
Use Python's `platformdirs` so every platform obeys its official international standard:
- **Config (`config.json`, `0600`):**
  - Linux (XDG): `~/.config/vx-voice-input/config.json`
  - Windows: `%APPDATA%\VX-Voice-Input\config\config.json`
  - macOS: `~/Library/Application Support/VX-Voice-Input/config.json`
- **Unified History Database (`history.db` — SQLite):**
  - Linux (XDG): `~/.local/share/vx-voice-input/history.db`
  - Windows: `%APPDATA%\VX-Voice-Input\data\history.db`
  - macOS: `~/Library/Application Support/VX-Voice-Input/data/history.db`
  - Shared by `API Mode`, `Chrome`, and `Edge` via local backend REST endpoints (`/api/sessions`), replacing isolated browser `localStorage`.
- **Cache & Logs:**
  - Cache: `~/.cache/vx-voice-input/` (Linux) / `%LOCALAPPDATA%\VX-Voice-Input\cache\` (Windows)
  - Logs: `~/.local/state/vx-voice-input/` (Linux) / `%LOCALAPPDATA%\VX-Voice-Input\logs\` (Windows)
- **Stored Config Fields:**
  - `mode`: `"browser" | "api"`
  - `browser`: `"chrome" | "edge"`
  - `transcribe_model`: `"auto" | "gemini-transcribe-live-1" | "gemini-3.5-transcribe-live"`
  - `translate_model`: `"auto" | "gemini-3.5-flash-lite" | "gemini-3.1-flash-lite"`
  - `api_key`: User-supplied key (never embedded in repo or package)
  - `theme`: `"light" | "dark"`
  - `overlay_enabled`: `true | false`

---

## 4. Standalone-First Windowing & Floating Overlay
- **First Launch:** Opens a lightweight native desktop window (no Chrome/Edge launched).
- **Browser Mode:** Launches Chrome/Edge `--app=http://127.0.0.1:PORT` only on explicit user choice.
- **API Mode Floating Overlay:** Compact always-on-top mic pill with source/target quick selector and expand-to-studio action.
- **Text Injection Strategy:**
  - Windows: Clipboard + `SendInput` auto-paste.
  - Linux X11: `xclip` / `xdotool`.
  - Linux Wayland: Safe `wl-copy` + toast notification by default; optional user-consented `ydotool` / `wtype`.
- **No Unnecessary System Dependencies:** Keep packaging lightweight and explicit for Ubuntu/Debian (`python3`, required audio libs only when API Mode is enabled).
