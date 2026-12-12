@echo off
setlocal EnableExtensions DisableDelayedExpansion
call "%~dp0Start-Qwen-on-Windows.cmd" --download-only %*
if errorlevel 1 exit /b 1
echo You can now start the tutor when your headset is connected.
pause
