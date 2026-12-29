@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv-avatar\ready.txt" (
  echo Run avatar_test.bat first. MuseTalk reuses its face detector and the voice tool's CUDA installation.
  goto failed
)
if not exist ".venv-musetalk\Scripts\python.exe" (
  py -3.12 -m venv .venv-musetalk
  if errorlevel 1 goto failed
)
".venv-musetalk\Scripts\python.exe" -c "from pathlib import Path; Path('.venv-musetalk/Lib/site-packages/studio_shared.pth').write_text(str(Path('.venv-avatar/Lib/site-packages').resolve())+'\n'+str(Path('.venv/Lib/site-packages').resolve())+'\n')"
if errorlevel 1 goto failed
".venv-musetalk\Scripts\python.exe" -m pip install --disable-pip-version-check --no-cache-dir -r tools\musetalk_requirements.txt
if errorlevel 1 goto failed
".venv-musetalk\Scripts\python.exe" -m pip install --disable-pip-version-check --no-cache-dir --no-deps torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu126
if errorlevel 1 goto failed
".venv-musetalk\Scripts\python.exe" tools\musetalk_setup.py
if errorlevel 1 goto failed
set USE_TF=0
".venv-musetalk\Scripts\python.exe" -c "import torch; from diffusers import AutoencoderKL, UNet2DConditionModel; from transformers import WhisperModel; assert torch.cuda.is_available(), 'NVIDIA CUDA is not available'; print('CUDA ready:', torch.cuda.get_device_name(0))"
if errorlevel 1 goto failed
echo ready> ".venv-musetalk\ready.txt"
echo MuseTalk 1.5 is ready. Run her_video.bat to make a video with the presenter.
if /I not "%~1"=="--no-pause" pause
exit /b 0

:failed
echo Setup stopped. Existing models are kept so a retry can resume downloads.
if /I not "%~1"=="--no-pause" pause
exit /b 1
