@echo off
rem Voice cloning test. Everything stays inside this folder.
cd /d "%~dp0"
if exist ".venv\voice_ready.txt" goto run

echo This test needs a one time download of roughly 6 GB, and about 10 GB of disk space.
echo It installs PyTorch and Qwen3-TTS inside this folder only.
echo To undo it later, delete the .venv and models folders.
choice /c YN /m "Download and install now"
if errorlevel 2 goto stopped

py -3.12 -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --no-cache-dir torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu126
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --no-cache-dir qwen-tts==0.1.1
if errorlevel 1 goto failed
echo ready> ".venv\voice_ready.txt"

:run
".venv\Scripts\python.exe" tools\voice_test.py
if errorlevel 1 goto failed
echo.
echo Finished.
pause
exit /b 0

:stopped
echo Nothing was downloaded.
pause
exit /b 0

:failed
echo.
echo Something went wrong. Copy the last lines above into the chat.
pause
exit /b 1
