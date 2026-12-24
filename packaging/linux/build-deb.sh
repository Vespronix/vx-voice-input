#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC="$REPO_ROOT/src"
DIST="$REPO_ROOT/dist"
VERSION="$(awk -F': ' '/^Version:/ {print $2}' "$SRC/DEBIAN/control")"
OUT="$DIST/vx-voice-input_${VERSION}_all.deb"
STAGE="$(mktemp -d)"

trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$STAGE/usr/share/doc/vx-voice-input" "$DIST"

cp -a "$SRC/DEBIAN" "$STAGE/"
cp -a "$SRC/opt" "$STAGE/"
cp -a "$SRC/usr" "$STAGE/"

for doc in README.md PRIVACY.md CONTRIBUTING.md LICENSE; do
    if [[ -f "$REPO_ROOT/$doc" ]]; then
        cp "$REPO_ROOT/$doc" "$STAGE/usr/share/doc/vx-voice-input/"
    elif [[ -f "$SRC/$doc" ]]; then
        cp "$SRC/$doc" "$STAGE/usr/share/doc/vx-voice-input/"
    fi
done

find "$STAGE" -name "__pycache__" -type d -exec rm -rf {} +
find "$STAGE" -name "*.pyc" -type f -delete

find "$STAGE" -type d -exec chmod 0755 {} +
find "$STAGE" -type f -exec chmod 0644 {} +
chmod 0755 \
    "$STAGE/DEBIAN/postinst" \
    "$STAGE/DEBIAN/postrm" \
    "$STAGE/usr/bin/vx-voice-input" \
    "$STAGE/opt/vx-voice-input/launcher.py" \
    "$STAGE/opt/vx-voice-input/ibus_engine.py"

if grep -rn "AIza" "$STAGE"; then
    echo "FAIL: Hardcoded API key pattern detected!" >&2
    exit 1
fi

dpkg-deb --root-owner-group --build "$STAGE" "$OUT"
echo "Built: $OUT"
