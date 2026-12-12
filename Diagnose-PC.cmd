@echo off
call "%~dp0Start-Qwen-on-Windows.cmd" --diagnose
if not errorlevel 1 pause
