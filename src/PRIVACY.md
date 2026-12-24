# Privacy Policy — VX Voice Input

**Effective Date:** December 2026  
**Publisher:** Vespronix Technologies (SMC-Private) Limited (`vespronix.com`)

## Overview
VX Voice Input prioritizes user privacy and local data ownership. This document outlines how voice data, API keys, and dictation history are handled across both modes.

## Speech-to-Text & Translation Data
- **Browser Mode (Google Chrome / Microsoft Edge):** Uses the browser's native Web Speech API (`webkitSpeechRecognition`). Voice audio is processed by Google's servers (when using Chrome) or Microsoft's servers (when using Edge) under their respective privacy policies.
- **API Mode (Bring Your Own Gemini API Key):** Sends audio and translation requests directly from your local machine to Google's Gemini API using your own personal key.
  - **Free Tier Transparency:** Prompts sent on Google AI Studio Free Tier may be used by Google to improve products (`Paid Tier: No`). Exceeding Free Tier limits returns `HTTP 429 RESOURCE_EXHAUSTED` and stops cleanly; it never auto-charges without a linked billing account.

## Local Storage & Zero Hardcoded Keys
- **Zero Hardcoded Credentials:** VX Voice Input never embeds or ships any API key, token, or credential. Your personal Gemini API key is stored locally in your OS configuration directory (`~/.config/vx-voice-input/config.json` with `0600` owner-only permissions on Linux).
- **Unified Local History:** All dictation sessions are stored locally on your machine in an OS-native SQLite database (`~/.local/share/vx-voice-input/history.db` on Linux).
- **Zero Telemetry:** Vespronix Technologies does not collect, log, or transmit any analytics, telemetry, audio, or dictated text.

## Permissions
VX Voice Input requires **Microphone** permission strictly during active dictation. You may revoke this permission at any time through your OS or browser settings.
