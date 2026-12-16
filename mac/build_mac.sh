#!/bin/bash
# Builds Monotone for Mac into mac/dist:
#   Monotone for Mac/   Monotone.app + "Install Monotone.command" + READ ME.txt
#   Monotone-Mac.zip    that folder, zipped (also what in-app updates download)
# Usage:  ./mac/build_mac.sh   (from anywhere)
set -euo pipefail
cd "$(dirname "$0")/.."      # repository root: the app code is shared with Windows

PY="${PYTHON:-python3}"
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
  if command -v brew >/dev/null; then
    echo "==> Installing Python 3.12 (needed to build)"
    brew install python@3.12 && PY="$(brew --prefix)/bin/python3.12"
  fi
  if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    echo "Python 3.10+ is required. Install it from https://www.python.org/downloads/ and run this again."; exit 1
  fi
fi

echo "==> Creating build environment"
"$PY" -m venv .venv
source .venv/bin/activate
python -m pip install -q --upgrade pip wheel
python -m pip install -q -r requirements.txt pyinstaller

echo "==> Rendering icon"
python mac/make_icns.py

DENO_BIN="$(python -c 'import deno; print(deno.find_deno_bin())')"
FFMPEG_BIN="$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')"
mkdir -p build/bin
cp "$DENO_BIN" build/bin/deno
cp "$FFMPEG_BIN" build/bin/ffmpeg
chmod +x build/bin/deno build/bin/ffmpeg

echo "==> Building Monotone.app"
pyinstaller --noconfirm --clean --windowed \
  --distpath mac/dist --workpath build/pyinstaller-mac \
  --name Monotone \
  --icon build/Monotone.icns \
  --osx-bundle-identifier app.monotone.player \
  --add-binary "build/bin/deno:bin" \
  --add-binary "build/bin/ffmpeg:bin" \
  --collect-all yt_dlp \
  --collect-all yt_dlp_ejs \
  --collect-data certifi \
  --hidden-import mutagen \
  --collect-submodules packaging \
  --copy-metadata yt-dlp --copy-metadata yt-dlp-ejs --copy-metadata requests \
  --copy-metadata urllib3 --copy-metadata certifi --copy-metadata charset-normalizer \
  --copy-metadata idna --copy-metadata websockets --copy-metadata mutagen \
  --copy-metadata brotli --copy-metadata pycryptodomex --copy-metadata packaging \
  --copy-metadata deno --copy-metadata imageio-ffmpeg --copy-metadata PySide6 \
  --exclude-module PySide6.QtWebEngineCore \
  --exclude-module PySide6.QtWebEngineWidgets \
  --exclude-module PySide6.Qt3DCore \
  --exclude-module PySide6.QtQuick3D \
  --exclude-module tkinter \
  --exclude-module imageio_ffmpeg \
  run.py

# Retina + dark-mode friendly Info.plist keys
PLIST="mac/dist/Monotone.app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :NSHighResolutionCapable bool true" "$PLIST" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :LSApplicationCategoryType string public.app-category.video" "$PLIST" 2>/dev/null || true
VERSION="$(python -c 'import monotone; print(monotone.APP_VERSION)')"
AUTHOR="$(python -c 'import monotone; print(monotone.APP_AUTHOR)')"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$PLIST" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $VERSION" "$PLIST" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :NSHumanReadableCopyright string Developed by $AUTHOR" "$PLIST" 2>/dev/null \
  || /usr/libexec/PlistBuddy -c "Set :NSHumanReadableCopyright Developed by $AUTHOR" "$PLIST" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :CFBundleGetInfoString string Monotone $VERSION, developed by $AUTHOR" "$PLIST" 2>/dev/null || true
codesign --force --deep --sign - "mac/dist/Monotone.app" >/dev/null 2>&1 || true

echo "==> Putting everything in one folder"
PKG="mac/dist/Monotone for Mac"
rm -rf "$PKG" mac/dist/Monotone-Mac.zip
mkdir -p "$PKG"
ditto mac/dist/Monotone.app "$PKG/Monotone.app"
cp "mac/Install Monotone.command" "$PKG/Install Monotone.command"
chmod +x "$PKG/Install Monotone.command"
sed "s/{VERSION}/$VERSION/" "mac/READ ME.txt" > "$PKG/READ ME.txt"
ditto -c -k --sequesterRsrc --keepParent "$PKG" mac/dist/Monotone-Mac.zip

echo
echo "Done. Monotone $VERSION for Mac:"
echo "  mac/dist/Monotone for Mac/   ← double-click \"Install Monotone.command\" inside"
echo "  mac/dist/Monotone-Mac.zip    ← the same folder, zipped, to share"
