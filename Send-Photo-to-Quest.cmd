@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud - Send one exported photo by USB
if not "%~2"=="" (
    echo Select one exported photo at a time.
    pause
    exit /b 1
)
if exist "%~dp0python-embed\python.exe" goto embedded
where py.exe >nul 2>&1
if not errorlevel 1 goto launcher
where python.exe >nul 2>&1
if not errorlevel 1 goto systempython
echo Prepare the Windows runtime with Get-WindowsRuntime.ps1 first.
pause
exit /b 1
:embedded
"%~dp0python-embed\python.exe" "%~dp0send_photo.py" "%~1"
goto done
:launcher
py -3 "%~dp0send_photo.py" "%~1"
goto done
:systempython
python "%~dp0send_photo.py" "%~1"
:done
set "status=%errorlevel%"
pause
exit /b %status%
