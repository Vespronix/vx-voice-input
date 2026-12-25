#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT"

VERSION="$(awk -F': ' '/^Version:/ {print $2}' src/DEBIAN/control)"
DMG_OUT="dist/VX-Voice-Input-${VERSION}-macOS-AppleSilicon.dmg"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

if grep -rnE --exclude-dir=__pycache__ --exclude="*.pyc" "AIza[0-9A-Za-z_-]{20,}" src/opt/vx-voice-input; then
    echo "FAIL: Hardcoded API key pattern detected!" >&2
    exit 1
fi

if command -v brew >/dev/null 2>&1; then
    brew install portaudio
    PORTAUDIO_PREFIX="$(brew --prefix portaudio)"
    export CFLAGS="-I${PORTAUDIO_PREFIX}/include ${CFLAGS:-}"
    export LDFLAGS="-L${PORTAUDIO_PREFIX}/lib ${LDFLAGS:-}"
fi

if command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
    ICONSET="$STAGE/vx-voice-input.iconset"
    mkdir -p "$ICONSET"
    SRC_PNG="src/opt/vx-voice-input/app/icon.png"
    for SZ in 16 32 64 128 256; do
        sips -z "$SZ" "$SZ" "$SRC_PNG" --out "$ICONSET/icon_${SZ}x${SZ}.png" >/dev/null
    done
    cp "$ICONSET/icon_32x32.png" "$ICONSET/icon_16x16@2x.png"
    cp "$ICONSET/icon_64x64.png" "$ICONSET/icon_32x32@2x.png"
    cp "$ICONSET/icon_256x256.png" "$ICONSET/icon_128x128@2x.png"
    sips -z 512 512 "$SRC_PNG" --out "$ICONSET/icon_256x256@2x.png" >/dev/null
    sips -z 512 512 "$SRC_PNG" --out "$ICONSET/icon_512x512.png" >/dev/null
    iconutil -c icns "$ICONSET" -o packaging/macos/vx-voice-input.icns || true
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
