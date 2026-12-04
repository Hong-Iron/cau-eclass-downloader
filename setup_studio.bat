@echo off
rem Lecture Notes setup: double-click. Runs setup_studio.ps1 without changing the PowerShell policy.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_studio.ps1" %*
