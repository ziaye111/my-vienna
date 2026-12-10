@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0configure-google.ps1"
pause
