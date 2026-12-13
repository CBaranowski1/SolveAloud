@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud - STEM checks
call "%~dp0scripts\run-python.cmd" "%~dp0stem\evaluate.py" %*
set "status=%errorlevel%"
pause
exit /b %status%
