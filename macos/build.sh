#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/native
swiftc native/MacIdentity.swift -o build/native/MacIdentity
"${PYTHON:-python3}" -m PyInstaller --noconfirm --windowed --collect-data tkinterdnd2 --collect-data pypdfium2 --collect-all pypdfium2_raw --name "Firmador de PDF" \
    --osx-bundle-identifier es.firmadordepdf.desktop --icon icon.png --add-binary "build/native/MacIdentity:." app.py
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
ditto "dist/Firmador de PDF.app" "$stage/Firmador de PDF.app"
ln -s /Applications "$stage/Applications"
hdiutil create -ov -volname "Firmador de PDF" -srcfolder "$stage" -format UDZO "dist/Firmador-de-PDF-0.2.5-macOS-$(uname -m).dmg"
