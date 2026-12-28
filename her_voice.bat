@echo off
cd /d "%~dp0"
if not exist ".venv\voice_ready.txt" (
  echo Run voice_test.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" tools\her_voice.py
pause
