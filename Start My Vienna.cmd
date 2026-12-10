@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0start-db.ps1"
if errorlevel 1 (
  pause
  exit /b 1
)
powershell.exe -NoProfile -File "%~dp0start-app.ps1"
pause
