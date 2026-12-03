#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "A macOS host is required to build SmartMouse.app." >&2
  exit 1
fi
# Builds for the architecture of this Mac's Python (arm64 or x86_64).
# Build separately on each architecture when both packages are needed.
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m PyInstaller --noconfirm --clean --windowed --onedir \
  --name SmartMouse --osx-bundle-identifier com.smartmouse.desktop \
  --icon smartmouse/assets/app_icon.png \
  --add-data 'smartmouse/assets:smartmouse/assets' \
  --exclude-module keyring app.py
test -d dist/SmartMouse.app
arch_name="$(.venv/bin/python -c 'import platform; print(platform.machine())')"
ditto -c -k --sequesterRsrc --keepParent dist/SmartMouse.app "dist/SmartMouse-macOS-${arch_name}.zip"
echo "Built dist/SmartMouse.app and dist/SmartMouse-macOS-${arch_name}.zip"
