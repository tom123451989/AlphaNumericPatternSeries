#!/usr/bin/env bash
# Dependency check & developer environment installer for macOS
# Double-click in Finder or run from Terminal to check/install Python 3 and source dependencies.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$SCRIPT_DIR/source"
if [ ! -d "$SRC_DIR" ]; then
  SRC_DIR="$(dirname "$SCRIPT_DIR")/source"
fi

echo "============================================================"
echo " AlphaNumeric Pattern Series Generator - macOS Setup"
echo "============================================================"

if command -v python3 >/dev/null 2>&1; then
  echo "[OK] Python found: $(python3 --version)"
else
  echo "[MISSING] Python 3 not found."
  if command -v brew >/dev/null 2>&1; then
    echo "[*] Installing Python 3.13 via Homebrew..."
    brew install python@3.13
  else
    echo "[*] Installing Homebrew or Xcode Command Line Tools..."
    echo "    Please allow any macOS prompt or install Python from https://www.python.org/downloads/macos/"
    xcode-select --install || true
    exit 1
  fi
fi

if [ -d "$SRC_DIR" ] && [ -f "$SRC_DIR/requirements.txt" ]; then
  echo "[*] Setting up Python virtual environment in: $SRC_DIR/.venv"
  if [ ! -d "$SRC_DIR/.venv" ]; then
    python3 -m venv "$SRC_DIR/.venv"
  fi
  "$SRC_DIR/.venv/bin/pip" install --upgrade pip
  "$SRC_DIR/.venv/bin/pip" install -r "$SRC_DIR/requirements.txt"
  echo "[OK] All source dependencies installed!"
  echo "     Run from source anytime with: \"$SRC_DIR/.venv/bin/python\" \"$SRC_DIR/main.py\""
else
  echo "[OK] Standalone .app already bundles all Python & Qt dependencies!"
fi

echo ""
echo "Setup complete. Press Enter to close..."
read -r
