@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The voice tool is not installed yet. Run voice_test.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" voice.py %*
if "%~1"=="" pause
