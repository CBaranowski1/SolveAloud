@echo off
setlocal EnableExtensions DisableDelayedExpansion
"%~dp0scripts\run-python.cmd" "%~dp0start_tutor.py" --desktop %*
