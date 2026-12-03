@echo off
rem One-time setup for Windows (only needed when running from source, not for the .exe download).
cd /d "%~dp0"
chcp 65001 >nul

set PY=
where py >nul 2>&1 && set PY=py -3
if "%PY%"=="" (where python >nul 2>&1 && set PY=python)
if "%PY%"=="" (
  echo Python 3 is not installed. Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) and run this again.
  pause
  exit /b 1
)

echo Installing... this can take a few minutes.
%PY% -m venv venv
if errorlevel 1 goto fail
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail

echo.
echo Done. Double-click run_windows.bat to start.
pause
exit /b 0

:fail
echo Setup failed. Check the messages above.
pause
exit /b 1
