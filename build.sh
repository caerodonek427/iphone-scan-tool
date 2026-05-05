#!/usr/bin/env bash
# PyInstaller one-shot build for macOS / Linux.
# Produces dist/<os>-<arch>/scan_iphone_media (single file, no deps).
# PyInstaller does NOT cross-compile: run on the same OS+arch you want a binary for.

set -euo pipefail

if ! command -v python3 >/dev/null 2>&1; then
    echo "[error] python3 not found."
    echo "  macOS:   brew install python"
    echo "  Linux:   sudo apt install python3 python3-pip  (or distro equivalent)"
    exit 1
fi

OS=$(uname -s | tr '[:upper:]' '[:lower:]')
case "$OS" in
    darwin) OS=macos ;;
    linux)  OS=linux ;;
    *)      echo "[error] unsupported OS: $OS (use build.bat on Windows)"; exit 1 ;;
esac

ARCH=$(uname -m)
case "$ARCH" in
    x86_64|amd64) ARCH=x86_64 ;;
    arm64|aarch64) ARCH=arm64 ;;
esac

OUTDIR="dist/${OS}-${ARCH}"
echo "[build] target=$OUTDIR"

echo "[build] installing build deps (PyInstaller, Pillow, hachoir) ..."
python3 -m pip install --upgrade pip >/dev/null
python3 -m pip install --quiet --user pyinstaller Pillow hachoir || \
    python3 -m pip install --quiet pyinstaller Pillow hachoir

rm -rf build "$OUTDIR"

echo "[build] running PyInstaller ..."
python3 -m PyInstaller \
    --onefile \
    --name scan_iphone_media \
    --distpath "$OUTDIR" \
    --workpath build \
    --specpath build \
    --clean \
    --noconfirm \
    scan_iphone_media.py

BIN="$OUTDIR/scan_iphone_media"
echo
echo "[done] binary = $BIN"
ls -lh "$BIN"

if [ "$OS" = "macos" ]; then
    echo
    echo "[note] macOS Gatekeeper: first run will prompt; approve via"
    echo "       System Settings -> Privacy & Security -> 'Allow Anyway'"
    echo "       or remove quarantine:   xattr -d com.apple.quarantine '$BIN'"
fi
