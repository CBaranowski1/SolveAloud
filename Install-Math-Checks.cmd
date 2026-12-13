@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "status=0"
if not exist "%~dp0python-embed\python.exe" goto missing
if not exist "%~dp0Get-MathRuntime.ps1" goto missing
set "shell=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
echo.
echo Optional checks run locally. Close the PC tutor before installing.
echo Review Get-MathRuntime.ps1 before confirming. Downloads are hash checked.
echo A  All checks, including Lean 4 proofs. About 900 MB to download. Allow 6 GB free.
echo S  Symbolic calculations with SymPy only. About 7 MB to download.
echo N  Skip this installation. The tutor can still run.
choice /c ASN /m "Install optional math checks"
if errorlevel 3 goto finish
if errorlevel 2 goto symbolic
if not errorlevel 1 goto finish
"%shell%" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "%~dp0Get-MathRuntime.ps1"
if errorlevel 1 goto failed
goto finish
:symbolic
"%shell%" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "%~dp0Get-MathRuntime.ps1" -SkipLean
if errorlevel 1 goto failed
goto finish
:missing
echo Extract the full package and run Setup-SolveAloud.cmd first.
:failed
set "status=1"
echo Some optional checks are unavailable. Run Install-Math-Checks.cmd to retry.
:finish
if /I not "%~1"=="--setup" pause
exit /b %status%
