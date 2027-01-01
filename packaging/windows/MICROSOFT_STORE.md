# Microsoft Store Publishing Guide (MSIX)

This guide documents how **VX Voice Input** is packaged as a Microsoft Store-signed `.msix` (eliminating Windows 11 Smart App Control & SmartScreen blocks for free) and published automatically via GitHub Actions.

## 1. Verified Microsoft Partner Center Identity
- **Package/Identity/Name:** `Vespronix.VXVoiceInput`
- **Package/Identity/Publisher:** `CN=E5B7898F-1557-4894-8298-6E5F76AA577D`
- **Package/Properties/PublisherDisplayName:** `Vespronix`
- **Package Family Name (PFN):** `Vespronix.VXVoiceInput_amp8658mb9pxg`
- **Store ID:** `9NWFQR3T8HGQ`

## 2. First-Time Manual Submission (One-Time Setup)
Microsoft's Store API requires the first submission to be completed once in Partner Center:
1. Download `VX-Voice-Input-3.0.1-Windows-x64.msix` from the latest GitHub Release.
2. Open **Microsoft Partner Center → Apps and games → VX Voice Input → Start your submission**.
3. Under **Packages**, upload `VX-Voice-Input-3.0.1-Windows-x64.msix`.
4. Under **Properties → Restricted capabilities (`runFullTrust`)**, paste:
   > VX Voice Input is a desktop voice dictation and translation studio packaged with PyQt6 WebEngine that uses Win32 SendInput and RegisterHotKey to type dictated text directly into the user's active cursor and manage global toggle shortcuts.
5. Fill in **Store listings** (description, screenshots, privacy policy URL `https://github.com/Vespronix/vx-voice-input/blob/main/PRIVACY.md`), **Pricing** (`Free`), **Age ratings**, and click **Submit to the Store**.

## 3. Enable 100% Automatic Future Uploads (GitHub Actions)
Once the first submission is live, every new GitHub Release can automatically publish to the Microsoft Store via `.github/workflows/publish-msstore.yml`:

1. In **Partner Center → Account settings → User management → Microsoft Entra applications**, register/link an Entra ID app with the **Manager** role.
2. Add these **4 Repository Secrets** in GitHub (`Settings → Secrets and variables → Actions`):
   - `AZURE_AD_TENANT_ID` — Entra ID Tenant ID
   - `AZURE_AD_CLIENT_ID` — App registration Client ID
   - `AZURE_AD_CLIENT_SECRET` — App registration Client Secret value
   - `SELLER_ID` — Partner Center Seller ID (`Account settings → Developer settings → Identifiers`)
3. Optional overrides (defaults already match `Vespronix.VXVoiceInput`):
   - `MSSTORE_IDENTITY_NAME`
   - `MSSTORE_PUBLISHER_ID`
   - `MSSTORE_PUBLISHER_DISPLAY_NAME`

*(While the 4 API secrets are not set, `publish-msstore.yml` safely skips without failing any release.)*

## 4. Store Certification Compliance Notes
- **Policy 10.2.7 (No External Self-Updater):** When running inside an MSIX package, `backend/paths.py:is_msix_packaged()` detects `GetCurrentPackageFullName` and `backend/updater.py` automatically disables GitHub external update prompts so Microsoft Store manages updates.
- **Startup Handling:** `backend/autostart.py` skips `HKCU\Run` registry edits inside MSIX and relies on the declared `<desktop:StartupTask>` extension.
- **Clean Binaries:** `packaging/windows/vx-voice-input.spec` disables UPX compression (`upx=False`) to prevent antivirus false positives.
