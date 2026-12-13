@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud - Windows
pushd "%~dp0.." || exit /b 1
set "status=0"
if /i "%~1"=="--demo-test" goto demotest
if /i "%~1"=="--check" goto check
if /i "%~1"=="--demo" goto demo
:menu
echo.
echo   SolveAloud   /   Windows
echo   -----------------------------------------------------------------
echo    1   Try a sample study session    Temporary readings and charts
echo    2   Open my dashboard             Save my own readings locally
echo    3   Talk to Qwen4                 Local AI on this computer
echo    4   Set up Quest 3                Install the headset app over USB
echo    5   Run computer checks           Show hardware and setup status
echo    6   Install optional math tools   SymPy and Lean
echo    7   Connect a paired Quest        Start USB tutor and dashboard
echo    Q   Quit
echo.
echo   First use installs a private Windows x64 runtime. Allow 400 MB.
echo   Options 1 and 2 need no model or headset. Try 1 first.
echo   Qwen4 asks before its separate 35.52 GB model download.
echo.
"%SystemRoot%\System32\choice.exe" /c 1234567Q /n /m "  Select 1-7 or Q: "
if errorlevel 8 goto done
if errorlevel 7 goto connect
if errorlevel 6 goto math
if errorlevel 5 goto diagnostics
if errorlevel 4 goto quest
if errorlevel 3 goto tutor
if errorlevel 2 goto personal
if errorlevel 1 goto demo
goto done

:ensure
if exist python-embed\python.exe exit /b 0
echo Installing SHA-256 checked Python, NumPy and llama.cpp under this Windows account.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File ".\Get-WindowsRuntime.ps1"
exit /b %errorlevel%

:demo
call :ensure
if errorlevel 1 goto failed
echo Opening a temporary study vault. Return here and press Enter to finish.
call scripts\run-python.cmd demo.py
goto result

:personal
call :ensure
if errorlevel 1 goto failed
echo Keep this window open while studying. Press Ctrl+C to stop the dashboard.
call Start-Dashboard.cmd
goto result

:tutor
call :ensure
if errorlevel 1 goto failed
call Setup-Desktop.cmd --tutor --check
if errorlevel 1 goto missing
call Start-Desktop.cmd
goto result

:quest
echo Use a USB data cable and approve debugging on your own Quest 3.
echo Install Google's Android Platform Tools first. Keep Lumen installed for old readings.
"%SystemRoot%\System32\choice.exe" /c YN /m "Continue to the headset installer"
if errorlevel 2 goto menu
if not errorlevel 1 goto menu
call Setup-SolveAloud.cmd
goto result

:diagnostics
call :ensure
if errorlevel 1 goto failed
call scripts\run-python.cmd start_tutor.py --diagnose
goto result

:math
call :ensure
if errorlevel 1 goto failed
call Install-Math-Checks.cmd --setup
goto result

:connect
call :ensure
if errorlevel 1 goto failed
call Start-Qwen-on-Windows.cmd --dashboard
goto result

:result
if errorlevel 1 goto failed
if /i "%~1"=="--demo" goto done
goto menu

:demotest
call :ensure
if errorlevel 1 goto failed
call scripts\run-python.cmd demo.py --no-open
if errorlevel 1 goto failed
goto done

:check
call Setup-Desktop.cmd --tutor --check
if errorlevel 1 goto failed
call Install-on-Windows.cmd --check
if errorlevel 1 goto failed
echo SolveAloud desktop, tutor runtime and Quest package checks passed.
goto done

:missing
echo Check the Microsoft Visual C++ x64 runtime if llama.cpp failed to load.
echo https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
:failed
set "status=1"
echo SolveAloud could not finish. Review the message above.
echo Help: https://github.com/CBaranowski1/SolveAloud/blob/main/docs/PLATFORMS.md
:done
popd
exit /b %status%
