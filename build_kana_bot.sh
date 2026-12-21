#!/bin/bash

set -euo pipefail

APP_NAME="Kana Bot"
BUNDLE_ID="com.kanabot.app"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_FILE="${1:-$SCRIPT_DIR/main.py}"
OUTPUT_DIR="$SCRIPT_DIR/dist"
OUTPUT_APP="$OUTPUT_DIR/$APP_NAME.app"

if [ ! -f "$SOURCE_FILE" ]; then
    echo "Error: source file not found: $SOURCE_FILE"
    echo "Pass the path to your Python file as the first argument."
    exit 1
fi

# Pick a Python that has tkinter (needed for the desktop window).
# Override with: PYTHON=/path/to/python3 ./build_kana_bot.sh
if [ -z "${PYTHON:-}" ]; then
    for cand in python3 \
        /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
        python3.13 python3.12 python3.11 python3.10 /usr/bin/python3; do
        if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import tkinter" >/dev/null 2>&1; then
            PYTHON="$cand"
            break
        fi
    done
fi
if [ -z "${PYTHON:-}" ]; then
    if ! command -v python3 >/dev/null 2>&1; then
        echo "Error: python3 is not installed or not on your PATH."
        exit 1
    fi
    PYTHON=python3
    echo "Warning: no Python with tkinter found; the app will open the web panel instead."
    echo "         (Homebrew: brew install python-tk, or install Python from python.org)"
fi
echo "==> Using $PYTHON ($("$PYTHON" --version 2>&1))"

BUILD_DIR="$(mktemp -d)"
cleanup() {
    rm -rf "$BUILD_DIR"
}
trap cleanup EXIT

unset PLAYWRIGHT_BROWSERS_PATH

echo "==> Creating temporary virtual environment..."
"$PYTHON" -m venv "$BUILD_DIR/venv"
source "$BUILD_DIR/venv/bin/activate"

echo "==> Installing dependencies (playwright, pyinstaller)..."
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r "$SCRIPT_DIR/requirements.txt" pyinstaller

echo "==> Installing the Playwright Chromium browser..."
python -m playwright install chromium

cat > "$BUILD_DIR/rthook_playwright.py" << 'PYEOF'
import os
import sys
from pathlib import Path

if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
    if sys.platform == "darwin":
        browsers_path = Path.home() / "Library" / "Caches" / "ms-playwright"
    elif sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        browsers_path = base / "ms-playwright"
    else:
        browsers_path = Path.home() / ".cache" / "ms-playwright"
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_path)
PYEOF

echo "==> Building $APP_NAME.app with PyInstaller..."
# --windowed makes a real macOS app: double-clicking it opens only the
# Kana Bot window, no Terminal.
python -m PyInstaller \
    --noconfirm \
    --clean \
    --windowed \
    --name "$APP_NAME" \
    --osx-bundle-identifier "$BUNDLE_ID" \
    --icon "$SCRIPT_DIR/assets/kana_bot.icns" \
    --collect-all playwright \
    --add-data "$SCRIPT_DIR/kana_bot/ui/web:kana_bot/ui/web" \
    --paths "$SCRIPT_DIR" \
    --runtime-hook "$BUILD_DIR/rthook_playwright.py" \
    --distpath "$BUILD_DIR/dist" \
    --workpath "$BUILD_DIR/build" \
    --specpath "$BUILD_DIR" \
    "$SOURCE_FILE"

if [ ! -d "$BUILD_DIR/dist/$APP_NAME.app" ]; then
    echo "Error: build finished but $APP_NAME.app was not found."
    exit 1
fi

mkdir -p "$OUTPUT_DIR"
echo "==> Placing $APP_NAME.app in $OUTPUT_DIR ..."
if [ -e "$OUTPUT_APP" ]; then
    echo "    Existing $APP_NAME.app found - replacing it."
    rm -rf "$OUTPUT_APP"
fi

ditto "$BUILD_DIR/dist/$APP_NAME.app" "$OUTPUT_APP"

echo ""
echo "Done! App created at:"
echo "    $OUTPUT_APP"
echo "Double-click it in Finder, or drag it into your Applications folder."
