#!/bin/bash
# Double-click in Finder to run Monotone without building an .app
cd "$(dirname "$0")/.."   # repository root
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -r requirements.txt
fi
exec .venv/bin/python run.py
