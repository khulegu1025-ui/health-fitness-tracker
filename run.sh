#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
    echo "Creating a virtual environment in .venv ..."
    python3 -m venv .venv || {
        echo "Could not create a virtual environment. Install Python 3.10+ (on Debian/Ubuntu also: sudo apt install python3-venv python3-tk)."
        exit 1
    }
fi

if ! cmp -s requirements.txt .venv/requirements-installed.txt; then
    echo "Installing the requirements ..."
    .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
    cp requirements.txt .venv/requirements-installed.txt
fi

exec .venv/bin/python main.py "$@"
