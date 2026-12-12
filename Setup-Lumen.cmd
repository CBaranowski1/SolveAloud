@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Lumen - First setup
echo Lumen for Quest 3 and Windows x64
echo Connect one Quest 3 with USB debugging enabled. Keep the cable connected.
echo This installs the headset app and starts the PC tutor.
if not exist "%~dp0python-embed\python.exe" goto extract
if not exist "%~dp0llama.cpp\llama-server.exe" goto extract
if not exist "%~dp0Lumen-Quest.apk" goto extract
if not exist "%SystemRoot%\System32\MSVCP140.dll" goto vc
if not exist "%SystemRoot%\System32\VCRUNTIME140_1.dll" goto vc
set "LUMEN_FROM_PS=1"
call "%~dp0Install-on-Windows.cmd"
if errorlevel 1 goto fail
call "%~dp0Start-Qwen-on-Windows.cmd"
exit /b %errorlevel%
:vc
echo The Microsoft Visual C++ x64 runtime is missing.
echo Install it from Microsoft, then run Setup-Lumen again.
echo https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
choice /c YN /m "Open the Microsoft instructions"
if not errorlevel 2 start "" https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
goto fail
:extract
echo See README.md to prepare the Windows runtime and Lumen-Quest.apk first.
:fail
pause
exit /b 1
