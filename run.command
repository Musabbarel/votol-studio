#!/usr/bin/env bash
# VotolStudio launcher for macOS: double-click in Finder.
# First run creates a private Python environment in .venv and installs PyQt6 + pyserial.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
    if ! command -v python3 >/dev/null 2>&1; then
        echo "Python 3 was not found. Install it from https://www.python.org/downloads/"
        read -r -p "Press Enter to close." _; exit 1
    fi
    echo "First run: preparing VotolStudio, this takes a minute..."
    python3 -m venv .venv && .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt \
        || { read -r -p "Something went wrong. Press Enter to close." _; exit 1; }
fi
exec .venv/bin/python main.py "$@"
