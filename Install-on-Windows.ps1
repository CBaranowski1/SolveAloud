# Optional alternative to double-clicking the .cmd file.
# Example: .\Install-on-Windows.ps1 -AdbPath 'C:\Android\platform-tools\adb.exe'
[CmdletBinding()]
param([string]$AdbPath, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$previousPath = $env:SOLVEALOUD_ADB
$previousMode = $env:SOLVEALOUD_FROM_PS
try {
    if ($AdbPath) {
        $item = Get-Item -LiteralPath $AdbPath
        if ($item.PSIsContainer -or $item.Name -ine 'adb.exe') {
            throw 'Select the adb.exe file from your Android SDK platform-tools directory.'
        }
        $env:SOLVEALOUD_ADB = $item.FullName
    }
    $env:SOLVEALOUD_FROM_PS = '1'
    $installer = Join-Path $PSScriptRoot 'Install-on-Windows.cmd'
    if ($CheckOnly) {
        & $installer --check
    } else {
        & $installer
    }
    $result = $LASTEXITCODE
} finally {
    $env:SOLVEALOUD_ADB = $previousPath
    $env:SOLVEALOUD_FROM_PS = $previousMode
}
exit $result
