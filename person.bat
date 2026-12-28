@echo off
cd /d "%~dp0"
if not exist ".venv\voice_ready.txt" (
  echo Run voice_test.bat first. This tool shares its NVIDIA files.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" tools\person.py %*
pause
