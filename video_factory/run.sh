#!/usr/bin/env bash
# Linux/macOS launcher (Windows: run.bat)
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
cmp -s requirements.txt .venv/requirements.installed || { .venv/bin/python -m pip install -q -r requirements.txt && cp requirements.txt .venv/requirements.installed; }
exec .venv/bin/python -m app
