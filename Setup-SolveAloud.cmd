@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud - First setup
echo SolveAloud for Quest 3 and Windows x64
set "verifyOnly=0"
if /I "%~1"=="--check" set "verifyOnly=1"
if not exist "%~dp0Install-on-Windows.cmd" goto extract
call "%~dp0Install-on-Windows.cmd" --check
if errorlevel 1 goto fail
set "shell=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if exist "%~dp0python-embed\python.exe" goto runtime
if "%verifyOnly%"=="1" goto extract
if exist "%~dp0python-embed" goto extract
if exist "%~dp0llama.cpp" goto extract
if not exist "%~dp0Get-WindowsRuntime.ps1" goto extract
echo First setup needs Python, NumPy and llama.cpp in this project folder.
echo Review Get-WindowsRuntime.ps1 before confirming. Each download is hash checked.
choice /c YN /m "Download and prepare the Windows runtime now"
if errorlevel 2 goto extract
if not errorlevel 1 goto extract
"%shell%" -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Get-WindowsRuntime.ps1"
if errorlevel 1 goto extract
:runtime
if not exist "%~dp0python-embed\python.exe" goto extract
if not exist "%~dp0llama.cpp\llama-server.exe" goto extract
if not exist "%SystemRoot%\System32\MSVCP140.dll" goto vc
if not exist "%SystemRoot%\System32\VCRUNTIME140_1.dll" goto vc
if "%verifyOnly%"=="1" exit /b 0
if not exist "%~dp0Install-Math-Checks.cmd" goto connect
if not exist "%~dp0python-embed\sympy-1.14.0.dist-info" goto math
if not exist "%~dp0python-embed\mpmath-1.3.0.dist-info" goto math
if exist "%~dp0lean-runtime\bin\lean.exe" goto connect
:math
call "%~dp0Install-Math-Checks.cmd" --setup
:connect
echo Connect one Quest 3 with USB debugging enabled. Keep the cable connected.
echo This installs the headset app and starts the PC tutor.
set "SOLVEALOUD_FROM_PS=1"
call "%~dp0Install-on-Windows.cmd"
if errorlevel 1 goto fail
call "%~dp0Start-Qwen-on-Windows.cmd"
exit /b %errorlevel%
:vc
if "%verifyOnly%"=="1" goto fail
echo The Microsoft Visual C++ x64 runtime is missing.
echo Install it from Microsoft, then run Setup-SolveAloud again.
echo https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
choice /c YN /m "Open the Microsoft instructions"
if not errorlevel 2 start "" https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
goto fail
:extract
echo See README.md to prepare the Windows runtime and SolveAloud-Quest.apk first.
:fail
if "%verifyOnly%"=="1" exit /b 1
pause
exit /b 1
