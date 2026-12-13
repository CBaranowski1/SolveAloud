@echo off
setlocal EnableExtensions DisableDelayedExpansion
echo Close the Qwen server first. This CPU training job may take hours.
echo It uses the downloaded model and included examples. Your readings stay out of training.
echo Run this again to resume feature extraction. The base model remains unchanged.
if not exist "%~dp0python-embed\python.exe" (
  echo Run Setup-SolveAloud.cmd first.
  pause
  exit /b 1
)
if not "%~1"=="" goto custom
echo V  Verified math. 60 training and 12 development examples.
echo A  All subjects. 397 training and 60 development examples.
echo N  Cancel and keep using the original model.
choice /c VAN /m "Train and reload a separate adapter"
if errorlevel 3 exit /b 0
if errorlevel 2 goto general
if not errorlevel 1 exit /b 0
"%~dp0python-embed\python.exe" "%~dp0stem\fit_head.py" --focus verified --test-reload
goto done
:general
"%~dp0python-embed\python.exe" "%~dp0stem\fit_head.py" --focus all --test-reload
goto done
:custom
choice /c YN /m "Train a separate STEM adapter using your command-line options"
if errorlevel 2 exit /b 0
if not errorlevel 1 exit /b 0
"%~dp0python-embed\python.exe" "%~dp0stem\fit_head.py" %*
:done
set "status=%errorlevel%"
pause
exit /b %status%
