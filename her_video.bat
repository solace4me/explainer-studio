@echo off
cd /d "%~dp0"
if not exist ".venv-musetalk\ready.txt" (
  echo MuseTalk is not set up in this folder.
  pause
  exit /b 1
)
echo Making the video with her. Please keep this window open.
echo If it stops, run it again. Finished steps are kept.
".venv\Scripts\python.exe" tools\her_video.py %*
if errorlevel 1 (
  echo It stopped. Tell Claude: her video stopped.
) else if "%~1"=="" (
  start "" "projects\video-03\exports"
)
pause
