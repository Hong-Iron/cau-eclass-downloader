@echo off
rem Opens the lecture studio window.
if not exist "%~dp0venv\Scripts\pythonw.exe" (
  echo Setup is not finished. Double-click setup_studio.bat first.
  pause
  exit /b 1
)
start "" "%~dp0venv\Scripts\pythonw.exe" "%~dp0eclass_studio.py"
