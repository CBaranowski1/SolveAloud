@echo off
setlocal EnableExtensions DisableDelayedExpansion
title SolveAloud - Windows x64
rem Use Windows PowerShell system modules only for this launcher process.
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
rem A standalone, per-user launcher. No administrator access or system changes.
rem The first release contains 207 files. Verify the sorted list of SHA-256
rem digests and names, independent of ZIP compression and timestamps.
set "SA_REV=8b4ffede22b3f2c813122009ebf69d781068ef31"
set "SA_DIGEST=46a053fc44c711f4b911c15dede0c7ce5732eb6f1035965cb7f00520390a07f2"
set "SA_SELF=%~f0"
set "SA_MODE="
if /i "%~1"=="--check" set "SA_MODE=--check"
if /i "%~1"=="--demo" set "SA_MODE=--demo"
if /i "%~1"=="--demo-test" set "SA_MODE=--demo-test"
if not defined LOCALAPPDATA goto fail
set "SA_BASE=%LOCALAPPDATA%\SolveAloud"
set "SA_APP=%SA_BASE%\app-%SA_REV:~0,12%"
pushd "%SystemRoot%\System32" || goto fail
echo SolveAloud   /   Verifying the desktop package...
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command ^
 "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue';" ^
 "if(-not [Environment]::Is64BitOperatingSystem){throw 'Windows x64 is required.'};" ^
 "$sha=[Security.Cryptography.SHA256]::Create(); $app=$env:SA_APP; $base=$env:SA_BASE;" ^
 "function Read-Digest($stream){try{return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','')}finally{$stream.Dispose()}};" ^
 "function Assert-Manifest($bytes){if([BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','') -ne $env:SA_DIGEST){throw 'SolveAloud integrity check failed. The file list changed.'}};" ^
 "if(-not [IO.Directory]::Exists($app)){" ^
 " if($env:SA_MODE -eq '--check'){throw 'Install the app first by opening SolveAloud.bat.'};" ^
 " $stage=Join-Path $base ([Guid]::NewGuid().ToString('N')); $src=Join-Path $stage 'package.zip'; $out=Join-Path $stage 'app';" ^
 " [void][IO.Directory]::CreateDirectory($out);" ^
 " try{" ^
 "  Add-Type -AssemblyName System.IO.Compression.FileSystem; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;" ^
 "  Write-Host 'Downloading the pinned app from github.com/CBaranowski1/SolveAloud. No model download.';" ^
 "  Invoke-WebRequest -UseBasicParsing -TimeoutSec 180 -Uri ('https://codeload.github.com/CBaranowski1/SolveAloud/zip/'+$env:SA_REV) -OutFile $src;" ^
 "  $zip=[IO.Compression.ZipFile]::OpenRead($src); try{" ^
 "   $list=[Collections.Generic.SortedDictionary[string,string]]::new([StringComparer]::Ordinal); $size=0; $prefix='SolveAloud-'+$env:SA_REV+'/';" ^
 "   foreach($e in $zip.Entries){" ^
 "    if(!$e.Name){continue}; if(!$e.FullName.StartsWith($prefix)){throw 'Unexpected package root.'};" ^
 "    $name=$e.FullName.Substring($prefix.Length); $size+=$e.Length;" ^
 "    if($name -cnotmatch '^[a-zA-Z0-9_./-]+$' -or $name.Contains('..') -or $name.StartsWith('/') -or $size -gt 33554432){throw 'Unexpected package contents.'};" ^
 "    $list.Add($name,(Read-Digest ($e.Open())));" ^
 "   };" ^
 "   $buf=[Text.StringBuilder]::new(); foreach($n in $list.Keys){[void]$buf.Append($list[$n]+'  '+$n+[char]10)};" ^
 "   $bytes=[Text.Encoding]::ASCII.GetBytes($buf.ToString()); Assert-Manifest $bytes;" ^
 "   foreach($n in $list.Keys){$dest=Join-Path $out $n; [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest)); [IO.Compression.ZipFileExtensions]::ExtractToFile($zip.GetEntry($prefix+$n),$dest)};" ^
 "   [IO.File]::WriteAllBytes((Join-Path $out 'release.sha256'),$bytes);" ^
 "  }finally{$zip.Dispose()}; [IO.Directory]::Move($out,$app)" ^
 " }finally{[IO.Directory]::Delete($stage,$true)}" ^
 "};" ^
 "$bytes=[IO.File]::ReadAllBytes((Join-Path $app 'release.sha256')); Assert-Manifest $bytes;" ^
 "foreach($line in [Text.Encoding]::ASCII.GetString($bytes).TrimEnd().Split([char]10)){" ^
 " $name=$line.Substring(66); $path=Join-Path $app $name;" ^
 " if(![IO.File]::Exists($path) -or (Read-Digest ([IO.File]::OpenRead($path))) -ne $line.Substring(0,64)){throw ('SolveAloud integrity check failed for '+$name)}" ^
 "}; $sha.Dispose();" ^
 "if(!$env:SA_MODE){try{" ^
 " $desk=[Environment]::GetFolderPath('DesktopDirectory'); if($desk){" ^
 "  $target=Join-Path $desk 'SolveAloud.bat';" ^
 "  if(![IO.File]::Exists($target)){[IO.File]::Copy($env:SA_SELF,$target,$false); Write-Host 'Saved SolveAloud.bat on your Desktop.'}" ^
 "  elseif($env:SA_SELF -ne $target){Write-Host 'Kept your existing Desktop file. Use the downloaded launcher for this release.'}" ^
 " }}catch{Write-Warning 'Could not save a Desktop copy. Keep the downloaded launcher.'}}"
if errorlevel 1 goto prepareFailed
popd
pushd "%SA_APP%" || goto fail
call scripts\desktop-menu.cmd %SA_MODE%
set "SA_RESULT=%errorlevel%"
popd
if not "%SA_RESULT%"=="0" goto fail
exit /b 0
:prepareFailed
popd
:fail
echo.
echo Unable to start SolveAloud. Check the message above.
echo To restore a damaged installation, close the app and move this folder aside:
echo "%SA_APP%"
echo Keep your personal readings and models. Run this launcher again to retry.
echo https://github.com/CBaranowski1/SolveAloud
if not defined SA_MODE pause
exit /b 1
