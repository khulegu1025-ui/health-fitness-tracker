#!/usr/bin/env sh
# Health & Fitness Tracker - one-command start for macOS and Linux.
# First run: creates a virtual environment in .venv and installs the requirements.
# Extra arguments are passed on, e.g.  sh run.sh --db data/demo.db --seed
set -e
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
    echo "Creating a virtual environment in .venv ..."
    python3 -m venv .venv || {
        echo "Could not create a virtual environment. Install Python 3.10+ (on Debian/Ubuntu also: sudo apt install python3-venv python3-tk)."
        exit 1
    }
fi

if [ ! -f ".venv/requirements-installed.txt" ]; then
    echo "Installing the requirements ..."
    .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
    echo installed > .venv/requirements-installed.txt
fi

exec .venv/bin/python main.py "$@"
