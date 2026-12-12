@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Lumen - Qwen over USB
if exist "%~dp0python-embed\python.exe" goto embedded
py -3 -c "import sys;sys.exit(sys.version_info < (3,8))" >nul 2>&1
if not errorlevel 1 goto py
python -c "import sys;sys.exit(sys.version_info < (3,8))" >nul 2>&1
if not errorlevel 1 goto python
echo Install current Python 3 from https://www.python.org/downloads/windows/
echo Then launch this file again. No pip packages are needed.
pause
exit /b 1
:embedded
"%~dp0python-embed\python.exe" "%~dp0start_tutor.py" %*
goto done
:py
py -3 "%~dp0start_tutor.py" %*
goto done
:python
python "%~dp0start_tutor.py" %*
:done
set "status=%errorlevel%"
if not "%status%"=="0" pause
exit /b %status%
