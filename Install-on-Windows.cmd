@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud for Quest 3
echo SolveAloud for Quest 3 ^| USB installation
set "apk=%~dp0SolveAloud-Quest.apk"
set "sums=%~dp0SHA256SUMS.txt"
set "download=https://developer.android.com/tools/releases/platform-tools/"
set "status=1"
set "probe="
if /i "%~1"=="--check" set "SOLVEALOUD_FROM_PS=1"
if not exist "%apk%" goto missing
if not exist "%sums%" goto missing
rem Use .NET directly so nested shells do not depend on the parent PSModulePath.
rem Verify the named artifact before launching USB tools, even when run directly.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $line=[IO.File]::ReadAllLines($env:sums)[0]; $sha=[Security.Cryptography.SHA256]::Create(); $file=[IO.File]::OpenRead($env:apk); try { $hash=[BitConverter]::ToString($sha.ComputeHash($file)).Replace('-','').ToLowerInvariant() } finally { $file.Dispose(); $sha.Dispose() }; if ($line -cne ($hash + '  SolveAloud-Quest.apk')) { exit 1 }"
if errorlevel 1 goto corrupt
echo Quest package checksum matches.
if /i "%~1"=="--check" exit /b 0
set "adb=%SOLVEALOUD_ADB%"
if not defined adb set "adb=%LUMEN_ADB%"
if defined adb goto check
if defined ANDROID_HOME if exist "%ANDROID_HOME%\platform-tools\adb.exe" set "adb=%ANDROID_HOME%\platform-tools\adb.exe"
if not defined adb if defined ANDROID_SDK_ROOT if exist "%ANDROID_SDK_ROOT%\platform-tools\adb.exe" set "adb=%ANDROID_SDK_ROOT%\platform-tools\adb.exe"
if not defined adb if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" set "adb=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
if not defined adb if exist "%~dp0platform-tools\adb.exe" set "adb=%~dp0platform-tools\adb.exe"
if not defined adb for %%G in (adb.exe) do set "adb=%%~$PATH:G"
if defined adb goto check
echo Get Android SDK Platform-Tools for Windows from Google.
echo %download%
echo Review the terms and extract the downloaded ZIP.
echo Move the platform-tools folder next to this installer.
choice /c YN /m "Open the official download page"
if errorlevel 2 goto finish
start "" "%download%"
echo Once platform-tools is in place, return here.
pause
set "adb=%~dp0platform-tools\adb.exe"
:check
if not exist "%adb%" goto noadb
set "scratch=%TEMP%\SolveAloud-%RANDOM%-%RANDOM%-%RANDOM%"
md "%scratch%" 2>nul
if errorlevel 1 goto tempError
set "probe=%scratch%\result.txt"
echo Checking for one authorized USB headset...
"%adb%" -d get-serialno > "%probe%"
if errorlevel 1 goto usb
rem Validate all lines before treating the serial as a command argument.
"%SystemRoot%\System32\findstr.exe" /r /x /v "[a-zA-Z0-9][a-zA-Z0-9]*" "%probe%" >nul
if errorlevel 2 goto usb
if not errorlevel 1 goto usb
set "serial="
set /p "serial=" < "%probe%"
if not defined serial goto usb
if /i "%serial%"=="unknown" goto usb
"%adb%" -s "%serial%" get-state > "%probe%"
if errorlevel 1 goto usb
"%SystemRoot%\System32\findstr.exe" /x /l /c:"device" "%probe%" >nul
if errorlevel 1 goto usb
"%adb%" -s "%serial%" shell getprop ro.product.model > "%probe%"
if errorlevel 1 goto usb
"%SystemRoot%\System32\findstr.exe" /i /x /l /c:"Quest 3" /c:"Meta Quest 3" /c:"Oculus Quest 3" /c:"Quest_3" "%probe%" >nul
if not errorlevel 1 goto install
"%adb%" -s "%serial%" shell getprop ro.product.device > "%probe%"
if errorlevel 1 goto usb
"%SystemRoot%\System32\findstr.exe" /i /l /x /c:"eureka" "%probe%" >nul
if errorlevel 1 goto wrong
:install
echo Installing SolveAloud on Quest 3. Your existing Lumen app and its data stay separate.
"%adb%" -s "%serial%" install -r "%apk%" > "%probe%"
if errorlevel 1 goto failed
"%SystemRoot%\System32\findstr.exe" /l /c:"Success" "%probe%" >nul
if errorlevel 1 goto failed
echo SolveAloud installed. Opening it now...
"%adb%" -s "%serial%" shell am start -W -n study.solvealoud.quest/.MainActivity > "%probe%"
if errorlevel 1 goto manual
"%SystemRoot%\System32\findstr.exe" /l /c:"Status: ok" "%probe%" >nul
if errorlevel 1 goto manual
echo SolveAloud launched. Keep the USB cable connected for Qwen.
set "status=0"
goto finish
:manual
type "%probe%"
echo SolveAloud is installed. Open it from Unknown Sources if the window did not appear.
goto finish
:failed
type "%probe%"
echo Installation failed. Check space and the USB connection.
echo If signatures differ, export your reading data before changing builds.
goto finish
:wrong
echo The USB device was not identified as a Quest 3. Nothing installed.
goto finish
:usb
echo Connect just one Quest 3 with a USB data cable. Disconnect other Android USB devices.
echo In the Meta Horizon phone app, select your headset, then Headset Settings ^> Developer Mode.
echo Install Meta's Oculus ADB Drivers for Windows if needed.
echo In your headset, approve USB debugging for your own computer and try again.
echo https://developers.meta.com/vr/documentation/native/android/mobile-device-setup/
goto finish
:corrupt
echo The Quest package could not be verified. Get a fresh copy of the whole project.
goto finish
:missing
echo Extract the whole ZIP. Keep SolveAloud-Quest.apk and SHA256SUMS.txt next to this installer.
goto finish
:noadb
echo Could not find adb.exe. Place the extracted platform-tools folder here and run again.
goto finish
:tempError
echo Could not create a temporary folder. Check that you can write to TEMP.
:finish
if defined probe if exist "%probe%" del /q "%probe%"
if defined probe rd "%scratch%" 2>nul
if not defined SOLVEALOUD_FROM_PS pause
exit /b %status%
