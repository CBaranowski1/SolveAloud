@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud - STEM checks
call "%~dp0scripts\run-python.cmd" "%~dp0stem\evaluate.py" --launch %*
set "status=%errorlevel%"
if not "%status%"=="0" pause
exit /b %status%
