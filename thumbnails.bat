@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" tools\thumbnails.py %*
) else (
  py -3 tools\thumbnails.py %*
)
pause
