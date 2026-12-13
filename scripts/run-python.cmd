@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "root=%~dp0..\"
if exist "%root%python-embed\python.exe" goto embedded
py -3 -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto py
python -c "import sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 goto python
echo SolveAloud needs Python 3.9 or newer. Install Python or run Setup-Desktop.cmd --tutor
exit /b 1
:embedded
"%root%python-embed\python.exe" %*
goto done
:py
py -3 %*
goto done
:python
python %*
:done
exit /b %errorlevel%
