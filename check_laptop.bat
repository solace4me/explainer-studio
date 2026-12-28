@echo off
rem Reads hardware and software versions. Installs nothing and sends nothing.
cd /d "%~dp0"
if not exist reports mkdir reports
set OUT=reports\laptop.txt
echo Checking your laptop, please wait...
echo Laptop check > %OUT%
echo. >> %OUT%
echo [Processor] >> %OUT%
powershell -NoProfile -Command "(Get-CimInstance Win32_Processor).Name" >> %OUT% 2>&1
echo [Memory in GB] >> %OUT%
powershell -NoProfile -Command "[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1)" >> %OUT% 2>&1
echo [Windows] >> %OUT%
powershell -NoProfile -Command "(Get-CimInstance Win32_OperatingSystem).Caption" >> %OUT% 2>&1
echo [NVIDIA card, driver, total memory, free memory] >> %OUT%
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv,noheader >> %OUT% 2>&1
echo [Free disk space in GB] >> %OUT%
powershell -NoProfile -Command "[math]::Round((Get-PSDrive C).Free/1GB,1)" >> %OUT% 2>&1
echo [Python] >> %OUT%
python --version >> %OUT% 2>&1
py -0p >> %OUT% 2>&1
echo [FFmpeg] >> %OUT%
where ffmpeg >> %OUT% 2>&1
ffmpeg -hide_banner -version >> %OUT% 2>&1
echo [Git] >> %OUT%
git --version >> %OUT% 2>&1
echo.
type %OUT%
echo.
echo Saved to %OUT%
pause
