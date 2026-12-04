@echo off
wsl --cd "%~dp0." -- bash run.sh %*
set "run_status=%errorlevel%"
pause
exit /b %run_status%
