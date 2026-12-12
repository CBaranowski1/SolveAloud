@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Lumen - First setup
echo Lumen for Quest 3 and Windows x64
set "verifyOnly=0"
if /I "%~1"=="--check" set "verifyOnly=1"
if not exist "%~dp0Lumen-Quest.apk" goto extract
if not exist "%~dp0SHA256SUMS.txt" goto extract
set "LUMEN_PACKAGE_DIR=%~dp0"
set "shell=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
"%shell%" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $dir=$env:LUMEN_PACKAGE_DIR; $expected=(Get-Content -LiteralPath (Join-Path $dir 'SHA256SUMS.txt') -TotalCount 1).Split(' ')[0]; if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $dir 'Lumen-Quest.apk')).Hash -ne $expected) { exit 1 }"
if errorlevel 1 goto corrupt
echo Quest package checksum matches.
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
set "LUMEN_FROM_PS=1"
call "%~dp0Install-on-Windows.cmd"
if errorlevel 1 goto fail
call "%~dp0Start-Qwen-on-Windows.cmd"
exit /b %errorlevel%
:corrupt
echo The Quest package could not be verified. Get a fresh copy of the whole project.
goto fail
:vc
if "%verifyOnly%"=="1" goto fail
echo The Microsoft Visual C++ x64 runtime is missing.
echo Install it from Microsoft, then run Setup-Lumen again.
echo https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
choice /c YN /m "Open the Microsoft instructions"
if not errorlevel 2 start "" https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
goto fail
:extract
echo See README.md to prepare the Windows runtime and Lumen-Quest.apk first.
:fail
if "%verifyOnly%"=="1" exit /b 1
pause
exit /b 1
