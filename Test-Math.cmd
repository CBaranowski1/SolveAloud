@echo off
setlocal EnableExtensions DisableDelayedExpansion
echo Stop the regular tutor before running the math check.
echo Default: 32 problems with adaptive tutoring and formula selection.
echo This checks the exact base GGUF file. Results stay on this PC.
if not exist "%~dp0python-embed\python.exe" (
  echo Follow README.md to install the Windows runtime.
  pause
  exit /b 1
)
"%~dp0python-embed\python.exe" "%~dp0stem\math_check.py" %*
set "status=%errorlevel%"
if "%status%"=="0" echo Report saved to "%USERPROFILE%\Lumen\math-report.json" unless a custom output was selected.
pause
exit /b %status%
