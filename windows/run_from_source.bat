@echo off
rem Runs Monotone straight from the source code (no build needed).
cd /d "%~dp0.."
if not exist .venv\Scripts\python.exe (
  echo Setting up for the first time...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  .venv\Scripts\python.exe -m pip install -q --upgrade pip
  .venv\Scripts\python.exe -m pip install -q -r requirements.txt
)
start "" .venv\Scripts\pythonw.exe run.py
