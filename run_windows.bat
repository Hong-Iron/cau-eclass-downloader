@echo off
rem Starts the downloader window (run setup_windows.bat once before the first start).
cd /d "%~dp0"

if not exist venv\Scripts\pythonw.exe (
  echo Run setup_windows.bat once first.
  pause
  exit /b 1
)

start "" venv\Scripts\pythonw.exe eclass_gui.py
