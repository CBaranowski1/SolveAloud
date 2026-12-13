@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud - Desktop setup
rem A check must never trigger downloads. Only explicit installs do.
if not "%~1"=="" goto options
if exist "%~dp0python-embed\python.exe" goto verify
py -3 -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto verify
python -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto verify
echo Python 3.9 or newer is missing. To install Python alone, see https://www.python.org/downloads/
choice /c YN /m "Install the bundled Windows x64 runtime with Python, NumPy and llama.cpp here"
if errorlevel 2 exit /b 1
if not errorlevel 1 exit /b 1
goto install
:options
if /i not "%~1"=="--tutor" goto verify
if not "%~2"=="" goto verify
if exist "%~dp0llama.cpp\llama-server.exe" goto verify
:install
echo Installing verified Python, NumPy and llama.cpp for Windows x64 in this folder.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "%~dp0Get-WindowsRuntime.ps1"
if errorlevel 1 exit /b 1
:verify
"%~dp0scripts\run-python.cmd" "%~dp0desktop_setup.py" %*
