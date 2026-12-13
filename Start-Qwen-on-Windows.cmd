@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud - Qwen over USB
call "%~dp0scripts\run-python.cmd" "%~dp0start_tutor.py" %*
set "status=%errorlevel%"
if not "%status%"=="0" pause
exit /b %status%
