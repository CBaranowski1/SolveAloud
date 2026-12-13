@echo off
setlocal EnableExtensions DisableDelayedExpansion
echo Stop the regular tutor before running the math check.
echo Default: 32 problems with adaptive tutoring and formula selection.
echo This checks the exact base GGUF file. Results stay on this PC.
echo To resume an interrupted check, repeat the same command with --resume.
call "%~dp0scripts\run-python.cmd" "%~dp0stem\math_check.py" %*
set "status=%errorlevel%"
pause
exit /b %status%
