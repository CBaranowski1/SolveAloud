@echo off
setlocal EnableExtensions DisableDelayedExpansion
"%~dp0scripts\run-python.cmd" "%~dp0dashboard_server.py" %*
