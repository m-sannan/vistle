#!/usr/bin/env bash
# Build Vistle.app and a .dmg on a Mac (CI runs the same steps).
# Usage: packaging/macos/build_mac.sh   (from the repo root, with requirements + pyinstaller installed)
set -euo pipefail
VERSION=$(python -c "import re;print(re.search(r'__version__\s*=\s*\"([^\"]+)\"', open('vistle/__init__.py').read()).group(1))")
python -m PyInstaller --noconfirm --clean Vistle.spec
# Ad-hoc signature over the whole bundle so macOS keeps the microphone and
# Accessibility grants stable. This is not a Developer ID signature.
codesign --force --deep --sign - dist/Vistle.app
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
DMG="dist/Vistle-${VERSION}-mac-${ARCH}-beta-unsigned.dmg"
hdiutil create -volname "Vistle ${VERSION}" -srcfolder dist/dmg -ov -format UDZO "$DMG"
echo "Built $DMG"
