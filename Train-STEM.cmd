@echo off
setlocal
echo Close the Qwen server first. This CPU training job may take hours.
echo It uses the downloaded model and included examples. Your readings stay out of training.
echo Run this again to resume feature extraction. The base model remains unchanged.
choice /c YN /m "Train a separate STEM adapter"
if errorlevel 2 exit /b 0
"%~dp0python-embed\python.exe" "%~dp0stem\fit_head.py" %*
pause
