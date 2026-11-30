#!/usr/bin/env bash
# Baut Pulse als AppImage.
# Voraussetzungen: python3 mit pip, libxcb-cursor0 (Debian/Ubuntu) bzw. xcb-util-cursor (Arch/Fedora)
# Aufruf:  ./build-appimage.sh            -> dist/Pulse-Taskmanager-x86_64.AppImage
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"
ROOT="$PWD"
BUILD="$ROOT/build"
OUT="$ROOT/dist"
ARCH="$(uname -m)"
VERSION="${VERSION:-dev}"

rm -rf "$BUILD"
mkdir -p "$BUILD" "$OUT"

echo ">> Python-Abhängigkeiten installieren"
python3 -m pip install --upgrade -r requirements.txt pyinstaller

echo ">> Mit PyInstaller bündeln"
python3 -m PyInstaller --noconfirm --clean --onedir --windowed --name pulse \
    --exclude-module tkinter --exclude-module PySide6 \
    --distpath "$BUILD/pyi-dist" --workpath "$BUILD/pyi-work" --specpath "$BUILD" \
    taskmanager.py

echo ">> AppDir zusammenstellen"
APPDIR="$BUILD/Pulse.AppDir"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -r "$BUILD/pyi-dist/pulse" "$APPDIR/usr/bin/"
install -m 755 packaging/AppRun "$APPDIR/AppRun"
cp packaging/pulse-taskmanager.desktop "$APPDIR/"
cp packaging/pulse-taskmanager.desktop "$APPDIR/usr/share/applications/"
cp packaging/pulse-taskmanager.png "$APPDIR/"
cp packaging/pulse-taskmanager.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/"
cp packaging/pulse-taskmanager.png "$APPDIR/.DirIcon"

echo ">> appimagetool holen"
TOOL="$BUILD/appimagetool"
curl -fsSL -o "$TOOL" \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage"
chmod +x "$TOOL"

echo ">> AppImage erzeugen"
TARGET="$OUT/Pulse-Taskmanager-${ARCH}.AppImage"
rm -f "$TARGET"
ARCH="$ARCH" VERSION="$VERSION" "$TOOL" --appimage-extract-and-run "$APPDIR" "$TARGET"
echo ">> Fertig: $TARGET"
