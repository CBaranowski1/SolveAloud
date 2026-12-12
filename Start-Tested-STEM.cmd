@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Lumen - STEM checks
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
"%~dp0python-embed\python.exe" "%~dp0stem\evaluate.py" --launch %*
goto done
:py
py -3 "%~dp0stem\evaluate.py" --launch %*
goto done
:python
python "%~dp0stem\evaluate.py" --launch %*
:done
set "status=%errorlevel%"
if not "%status%"=="0" pause
exit /b %status%
