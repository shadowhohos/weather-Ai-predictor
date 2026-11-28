@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found on PATH.
  echo Run: python desktop_app.py
  pause
  exit /b 1
)
start "WeatherMind local server" /min python "%~dp0desktop_app.py"
