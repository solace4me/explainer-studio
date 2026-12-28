@echo off
rem Talking photo test. Everything stays inside this folder.
cd /d "%~dp0"
if exist ".venv-avatar\ready.txt" goto run
if not exist ".venv\voice_ready.txt" (
  echo Run voice_test.bat first. This test shares its NVIDIA files.
  pause
  exit /b 1
)

echo This test needs a one time download of roughly 600 MB.
echo It installs the talking photo tool inside this folder only.
echo To undo it later, delete the .venv-avatar and models\talkinghead folders.
choice /c YN /m "Download and install now"
if errorlevel 2 goto stopped

py -3.12 -m venv .venv-avatar
if errorlevel 1 goto failed
rem Share PyTorch with the voice tool instead of downloading it again.
".venv-avatar\Scripts\python.exe" -c "import pathlib; pathlib.Path('.venv-avatar/Lib/site-packages/voice_packages.pth').write_text(str(pathlib.Path('.venv/Lib/site-packages').resolve()))"
if errorlevel 1 goto failed
".venv-avatar\Scripts\python.exe" -m pip install --no-cache-dir "ampixa-talkinghead @ git+https://github.com/Ampixa/talkinghead.git@887c7fc0581cd58ec68ab5f3951722befa861109"
if errorlevel 1 goto failed
".venv-avatar\Scripts\python.exe" -c "import torch, ampixa_talkinghead; print('NVIDIA card ready:', torch.cuda.is_available())"
if errorlevel 1 goto failed
echo ready> ".venv-avatar\ready.txt"

:run
".venv-avatar\Scripts\python.exe" tools\avatar_test.py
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
echo Something went wrong. Tell Claude, and copy the last lines above into the chat.
pause
exit /b 1
