# VX Voice Input

*Speak in any language, write in any language.*

**VX Voice Input** (`vx-voice-input`) is a standalone-first, dual-mode voice dictation and real-time text translation studio developed by **Vespronix Technologies (SMC-Private) Limited** (`vespronix.com`).

## Key Features
- **Standalone-First Native Desktop Window:** Opens directly as a lightweight GTK 3 + WebKit2GTK 4.1 desktop window without forcing an external browser on launch.
- **Dual-Mode Engine Selector (Inline Cards):**
  - **Browser Mode (Free, Zero API Key):** Launches a dedicated Google Chrome or Microsoft Edge app window (`--app=http://127.0.0.1:PORT`) using the W3C `webkitSpeechRecognition` API.
  - **API Mode (BYOK Gemini API):** Bring your own personal Gemini API key stored locally (`0600` permissions) with verified smart auto-fallback model routing (`gemini-transcribe-live-1` -> `gemini-3.5-transcribe-live`; `gemini-3.5-flash-lite` -> `gemini-3.1-flash-lite`).
- **Unified Cross-Mode History:** All dictation sessions are stored in a single OS-native SQLite database (`history.db` via `platformdirs`), shared seamlessly across API Mode, Google Chrome, and Microsoft Edge.
- **Dynamic RTL/LTR & WCAG 2.2 AA/AAA:** Automatic paragraph direction for Urdu, Arabic, and LTR languages with Vespronix Sovereign Jade-Emerald Dark and Light themes.

## Developer
Developed by **Vespronix Technologies (SMC-Private) Limited**.  
Website: [vespronix.com](https://vespronix.com)  
Contact: support@vespronix.com
