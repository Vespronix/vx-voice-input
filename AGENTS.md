# VX VOICE INPUT — AI AGENT RULES

## 1. Product Identity
- **Product Name:** `VX Voice Input`
- **Debian Package Name:** `vx-voice-input`
- **Brand:** Vespronix Technologies (SMC-Private) Limited (`vespronix.com`)
- **Tagline / Vision:** *"Speak in any language, write in any language."*
- **Source Root:** `./src`

---

## 2. Locked Hybrid Mode UX (Antigravity-Style Inline Card Selector)
Do NOT use separate popups for onboarding or mode switching. Inside the main window, present two mutually exclusive inline cards:

1. **Card A — `Browser Mode` (Free, Zero API Key)**
   - Selecting it deselects `API Mode` and expands two inline sub-cards directly below:
     - **`Google Chrome`** | **`Microsoft Edge`**
   - Bottom button: **`Apply & Connect`**
   - Official behavior: Launches a dedicated browser app window (`--app=http://127.0.0.1:PORT --user-data-dir=...`) using W3C `webkitSpeechRecognition`. **NEVER** claim or attempt to extract Chrome/Edge's internal proprietary Speech API key.

2. **Card B — `API Mode` (Standalone, Bring Your Own Gemini API Key)**
   - Selecting it deselects `Browser Mode` and expands inline controls directly below:
     - Personal **`Gemini API Key`** password input (stored locally in `~/.config/vx-voice-input/`, never hardcoded).
     - **`Transcribe Model`** dropdown (live dictation / STT).
     - **`Translate Model`** dropdown (text-to-text translation).
     - One-line privacy notice: Free Tier prompts may be used by Google to improve products (`Paid Tier: No`). Free Tier stops at `HTTP 429` and never auto-charges.
     - Bottom button: **`Save & Start`**

---

## 3. Verified Gemini Model Routing & Auto-Fallback Policy
Per-model quotas (`RPM`, `TPM`, `RPD`) are enforced **independently per model** within each Google AI Studio project. Never dump raw `models.list` output into dropdowns; expose only the verified compatible models below:

### Dropdown 1: Transcribe (`Speech-to-Text`, Streaming `response_modalities=["TEXT"]`)
- **Default:** `auto` — Label: `Auto — Smart Fallback (Recommended)`
- **Primary:** `gemini-transcribe-live-1` — Label: `Gemini Transcribe Live 1 (Latest — 50K TPM)`
- **Backup 1:** `gemini-3.5-transcribe-live` — Label: `Gemini 3.5 Transcribe Live (Backup — 20K TPM)`

### Dropdown 2: Translate (`Text-to-Text`, High-Volume Translation)
- **Default:** `auto` — Label: `Auto — Smart Fallback (Recommended)`
- **Primary:** `gemini-3.5-flash-lite` — Label: `Gemini 3.5 Flash-Lite (Latest & Fast — 15 RPM / 250K TPM / 500 RPD)`
- **Backup 1:** `gemini-3.1-flash-lite` — Label: `Gemini 3.1 Flash-Lite (Backup — 15 RPM / 250K TPM / 500 RPD)`

### Strictly Excluded Models (Do NOT Wire for Dictation)
- `gemini-4-live`, `gemini-3.8-live`, `gemini-3.8-live-extended-thinking`, `gemini-3-flash-live`, `gemini-2.5-flash-native-audio-preview-12-2025` (conversational audio-to-audio agents, not pure STT).
- `gemini-4-live-translate`, `gemini-3.5-live-translate` (belong to `vx-live-translate`, not text dictation).
- `gemini-live-1` (20 RPD), `gemini-live-duplex-1` (5 RPD), `gemini-3.5-transcribe` (25 RPD).

---

## 4. Standalone-First Launch, Unified Data Storage & Overlay Policy
- **Standalone-First Launch:** On startup and first run, ALWAYS open `VX Voice Input` as a **standalone native desktop window** (zero Chrome/Edge required). Launch `google-chrome` / `msedge` (`--app=http://127.0.0.1:PORT`) **ONLY** when the user explicitly selects `Browser Mode`. Switching back to `API Mode` closes the browser window and reopens the native standalone window.
- **OS-Native International Directories (XDG / APPDATA / HIG via `platformdirs`):**
  - Config / Settings (`config.json`, `0600`): Linux `~/.config/vx-voice-input/`, Windows `%APPDATA%\VX-Voice-Input\config\`, macOS `~/Library/Application Support/VX-Voice-Input/`
  - User Data / History (`history.db` — SQLite): Linux `~/.local/share/vx-voice-input/`, Windows `%APPDATA%\VX-Voice-Input\data\`, macOS `~/Library/Application Support/VX-Voice-Input/data/`
  - Cache: Linux `~/.cache/vx-voice-input/`, Windows `%LOCALAPPDATA%\VX-Voice-Input\cache\`, macOS `~/Library/Caches/VX-Voice-Input/`
  - Logs / State: Linux `~/.local/state/vx-voice-input/`, Windows `%LOCALAPPDATA%\VX-Voice-Input\logs\`, macOS `~/Library/Logs/VX-Voice-Input/`
- **100% Unified Cross-Mode History:** NEVER rely on browser `localStorage` as the source of truth. Both `API Mode` and `Browser Mode` (`Chrome` / `Edge`) MUST read/write the same local SQLite database (`history.db`) via the local backend API (`/api/sessions`).
- **Floating Always-on-Top Overlay (`API Mode`):** Provide a compact floating mic pill (mic toggle, quick language switcher, expand-to-studio button) usable over any focused app.
- **Cross-Platform Text Injection:**
  - Windows: Clipboard + `SendInput` auto-paste.
  - Linux X11: `xclip` / `xdotool`.
  - Linux Wayland: Safe `wl-copy` + toast notification by default; optional user-consented auto-paste (`ydotool` / `wtype`) — NEVER request `input` group permissions silently.

---

## 5. Branding, Accessibility & Packaging Rules
- Maintain consistent `VX Voice Input` / `vx-voice-input` / `Vespronix` branding across all source files, UI, and packaging metadata.
- Support dynamic RTL/LTR per paragraph (`ur`, `ar` → `dir="rtl"`; `en`, `es`, `fr`, `zh`, `ru`, `hi` → `dir="ltr"`).
- Meet **WCAG 2.2 AA** contrast (`>= 4.5:1` text, `>= 3:1` UI borders) in both Light and Dark modes using `vespronix-brand-core` color tokens.
- Keep `src/` clean for both Linux `.deb` (Launchpad PPA-ready Debian source package) and Windows packaging.
- Always auto-reconnect `gemini-transcribe-live-1` sessions before the 10-minute continuous streaming limit.
