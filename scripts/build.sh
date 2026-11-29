#!/bin/sh
# Produce a standalone app; Python is bundled, so recipients need no installation.
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
.venv/bin/python -m pip install -r requirements-build.txt
# Keep PyInstaller's cache inside the project rather than the user's Library.
export PYINSTALLER_CONFIG_DIR="$(pwd)/build/pyinstaller-cache"
.venv/bin/python -m PyInstaller \
    --noconfirm --clean --windowed --name Sleepy \
    --osx-bundle-identifier com.sleepyapp.sleepy \
    --hidden-import Quartz --hidden-import AppKit \
    run_sleepy.py
echo "Built: $(pwd)/dist/Sleepy.app"
