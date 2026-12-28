@echo off
cd /d "%~dp0"
if not exist ".venv-avatar\ready.txt" (
  echo Run avatar_test.bat first.
  pause
  exit /b 1
)
".venv-avatar\Scripts\python.exe" tools\presenter_test.py %*
echo Finished.
pause
