# Windows Packaging Guide (`.exe` / `MSIX`)

Official Windows architecture targets for **VX Voice Input**:
- **Direct Text Injection:** Win32 `SendInput` with `KEYEVENTF_UNICODE` (zero clipboard usage) and future **Text Services Framework (TSF)** provider.
- **Secret Storage:** Windows **DPAPI** (`win32crypt` / `keyring`).
- **Audio Capture:** WASAPI via `PyAudio` / `sounddevice`.
- **Global Hotkey:** Win32 `RegisterHotKey`.
- **Packaging:** PyInstaller (`--windowed --icon=app.ico`) wrapped with **Inno Setup** or **MSIX** and signed with **Authenticode / Azure Trusted Signing**.

Build command (on Windows):
```powershell
pyinstaller --noconfirm --windowed --name "VX Voice Input" `
  --add-data "src\opt\vx-voice-input\app;app" `
  src\opt\vx-voice-input\launcher.py
```
