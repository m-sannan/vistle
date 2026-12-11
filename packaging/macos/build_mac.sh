#!/usr/bin/env bash
# Build Vistle.app and a .dmg on a Mac (CI runs the same steps).
# Usage: packaging/macos/build_mac.sh   (from the repo root, with requirements + pyinstaller installed)
set -euo pipefail
VERSION=$(python -c "import re;print(re.search(r'__version__\s*=\s*\"([^\"]+)\"', open('vistle/__init__.py').read()).group(1))")
python -m PyInstaller --noconfirm --clean Vistle.spec
APP=dist/Vistle.app
IDENTITY="${VISTLE_CODESIGN_IDENTITY:-}"
if [ -z "$IDENTITY" ]; then
  # Default: ad-hoc signature over the whole bundle so macOS keeps the microphone
  # and Accessibility grants stable. This is not a Developer ID signature.
  codesign --force --deep --sign - "$APP"
else
  # Developer ID (CI sets VISTLE_CODESIGN_IDENTITY when the signing secrets exist).
  # Notarization needs the hardened runtime and a timestamp on every binary, so
  # sign from the inside out: loose Mach-O files, then nested frameworks, then the app.
  ENTITLEMENTS=packaging/macos/entitlements.plist
  SIGN=(codesign --force --options runtime --timestamp --sign "$IDENTITY")
  while IFS= read -r -d '' f; do
    if file -b "$f" | grep -q "Mach-O"; then "${SIGN[@]}" "$f"; fi
  done < <(find "$APP/Contents" -type f ! -path "$APP/Contents/MacOS/Vistle" -print0)
  # Deepest frameworks first.
  find "$APP/Contents" -type d -name "*.framework" | awk '{ print length, $0 }' | sort -rn | cut -d' ' -f2- |
    while IFS= read -r fw; do "${SIGN[@]}" "$fw"; done
  "${SIGN[@]}" --entitlements "$ENTITLEMENTS" "$APP"
  codesign --verify --strict --deep --verbose=2 "$APP"
fi
rm -rf dist/dmg && mkdir -p dist/dmg
cp -R dist/Vistle.app dist/dmg/
cp LICENSE dist/dmg/LICENSE.txt
ln -s /Applications dist/dmg/Applications
# numpy/scipy ship separate arm64 and x86_64 wheels, so there is no universal2
# build: one dmg per architecture, built on a runner of that architecture.
case "$(uname -m)" in
  arm64) ARCH=arm64 ;;
  x86_64) ARCH=intel ;;
  *) ARCH=$(uname -m) ;;
esac
if [ -z "$IDENTITY" ]; then
  DMG="dist/Vistle-${VERSION}-mac-${ARCH}-beta-unsigned.dmg"
else
  DMG="dist/Vistle-${VERSION}-mac-${ARCH}-beta.dmg"
fi
hdiutil create -volname "Vistle ${VERSION}" -srcfolder dist/dmg -ov -format UDZO "$DMG"
if [ -n "$IDENTITY" ]; then
  codesign --force --timestamp --sign "$IDENTITY" "$DMG"
fi
echo "Built $DMG"
