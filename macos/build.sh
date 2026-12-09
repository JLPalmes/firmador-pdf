#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/native
swiftc native/MacIdentity.swift -o build/native/MacIdentity
"${PYTHON:-python3}" collect_notices.py build/third-party-notices
"${PYTHON:-python3}" -m PyInstaller --noconfirm --windowed --collect-data tkinterdnd2 --collect-data pypdfium2 --collect-all pypdfium2_raw --name "Firmador de PDF" \
    --osx-bundle-identifier es.firmadordepdf.desktop --icon icon.png --add-data "LICENSE:." --add-data "build/third-party-notices:third-party-notices" --add-binary "build/native/MacIdentity:." app.py
bundle="dist/Firmador de PDF.app"
"${PYTHON:-python3}" - "$bundle/Contents/Info.plist" <<'PY'
import plistlib
from pathlib import Path
import sys

path = Path(sys.argv[1])
info = plistlib.loads(path.read_bytes())
info["CFBundleDevelopmentRegion"] = "es"
info["CFBundleLocalizations"] = ["es"]
path.write_bytes(plistlib.dumps(info))
PY
codesign --force --sign - "$bundle"
codesign --verify --deep --strict "$bundle"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
ditto "$bundle" "$stage/Firmador de PDF.app"
ln -s /Applications "$stage/Applications"
hdiutil create -ov -volname "Firmador de PDF" -srcfolder "$stage" -format UDZO "dist/Firmador-de-PDF-1.0.6-macOS-$(uname -m).dmg"
