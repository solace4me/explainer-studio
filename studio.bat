@echo off
title Explainer Studio
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run voice_test.bat once first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" tools\window.py
pause
