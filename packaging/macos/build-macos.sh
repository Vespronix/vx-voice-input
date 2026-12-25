#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT"

VERSION="$(awk -F': ' '/^Version:/ {print $2}' src/DEBIAN/control)"
DMG_OUT="dist/VX-Voice-Input-${VERSION}-macOS-AppleSilicon.dmg"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

if grep -rn "AIza" src/opt/vx-voice-input; then
    echo "FAIL: Hardcoded API key pattern detected!" >&2
    exit 1
fi

if command -v brew >/dev/null 2>&1; then
    brew install portaudio
    PORTAUDIO_PREFIX="$(brew --prefix portaudio)"
    export CFLAGS="-I${PORTAUDIO_PREFIX}/include ${CFLAGS:-}"
    export LDFLAGS="-L${PORTAUDIO_PREFIX}/lib ${LDFLAGS:-}"
fi

python3 -m pip install --upgrade pip pyinstaller -r requirements.txt
python3 -m PyInstaller --noconfirm --clean packaging/macos/vx-voice-input.spec

APP_BUNDLE="dist/VX Voice Input.app"
if [[ ! -d "$APP_BUNDLE" ]]; then
    echo "FAIL: Expected bundle not found: $APP_BUNDLE" >&2
    exit 1
fi

cp -R "$APP_BUNDLE" "$STAGE/"
ln -s /Applications "$STAGE/Applications"

rm -f "$DMG_OUT"
hdiutil create -volname "VX Voice Input" -srcfolder "$STAGE" -ov -format UDZO "$DMG_OUT"
echo "Built: $DMG_OUT"
