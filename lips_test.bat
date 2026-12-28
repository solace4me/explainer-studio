@echo off
rem Relaxes both faces, then makes them speak. Downloads nothing.
cd /d "%~dp0"
".venv\Scripts\python.exe" tools\person.py relax 1
if errorlevel 1 goto failed
".venv\Scripts\python.exe" tools\person.py relax 3
if errorlevel 1 goto failed
".venv-avatar\Scripts\python.exe" tools\presenter_test.py 1 3
if errorlevel 1 goto failed
echo Finished.
pause
exit /b 0

:failed
echo.
echo It stopped. Tell Claude, and the saved details will show why.
pause
exit /b 1
