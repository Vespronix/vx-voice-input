# macOS Packaging Guide (`.app` / `.dmg`)

Official macOS architecture targets for **VX Voice Input**:
- **Direct Text Injection:** `InputMethodKit` (`IMKInputController`: `setMarkedText` / `insertText`) with Accessibility `AXUIElement` / `CGEventKeyboardSetUnicodeString` fallback.
- **Secret Storage:** macOS **Keychain Services**.
- **Privacy & TCC:** Mandatory `NSMicrophoneUsageDescription` (already defined in `Info.plist`) and Hardened Runtime entitlements (`entitlements.plist`).
- **Signing & Notarization:** Sign with Apple Developer ID certificate, submit via `xcrun notarytool submit`, staple ticket via `xcrun stapler staple`, and distribute as `.dmg`.
