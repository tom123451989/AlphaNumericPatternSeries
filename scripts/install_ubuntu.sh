#!/usr/bin/env bash
# Dependency check & installer script for Ubuntu / Debian Linux
# Checks system Qt/XCB libraries, Python 3, pip, venv, and requirements.txt.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(dirname "$SCRIPT_DIR")"
SRC_DIR="$APP_ROOT/source"

echo "============================================================"
echo " AlphaNumeric Pattern Series Generator - Ubuntu Setup"
echo "============================================================"

MISSING_PKGS=()
REQUIRED_SYS_PKGS=(
  libgl1
  libegl1
  libxkbcommon-x11-0
  libxcb-cursor0
  libxcb-icccm4
  libxcb-image0
  libxcb-keysyms1
  libxcb-randr0
  libxcb-render-util0
  libxcb-shape0
  libxcb-xinerama0
  libdbus-1-3
  libfontconfig1
  python3
  python3-venv
  python3-pip
)

for pkg in "${REQUIRED_SYS_PKGS[@]}"; do
  if dpkg -s "$pkg" >/dev/null 2>&1; then
    echo "[OK] $pkg is installed."
  else
    echo "[MISSING] $pkg"
    MISSING_PKGS+=("$pkg")
  fi
done

if [ ${#MISSING_PKGS[@]} -gt 0 ]; then
  echo ""
  echo "Installing missing system & Python packages via apt..."
  sudo apt-get update
  sudo apt-get install -y "${MISSING_PKGS[@]}"
fi

if [ -d "$SRC_DIR" ] && [ -f "$SRC_DIR/requirements.txt" ]; then
  read -r -p "Install Python source dependencies into $SRC_DIR/.venv? [Y/n]: " REPLY
  REPLY=${REPLY:-Y}
  if [[ "$REPLY" =~ ^[Yy]$ ]]; then
    if [ ! -d "$SRC_DIR/.venv" ]; then
      python3 -m venv "$SRC_DIR/.venv"
    fi
    "$SRC_DIR/.venv/bin/pip" install --upgrade pip
    "$SRC_DIR/.venv/bin/pip" install -r "$SRC_DIR/requirements.txt"
    echo "[OK] Source virtual environment ready at: $SRC_DIR/.venv"
    echo "     Run from source anytime with: $SRC_DIR/.venv/bin/python $SRC_DIR/main.py"
  fi
fi

echo ""
echo "All dependencies verified! Launch the app via: alphanumeric-pattern-series"
