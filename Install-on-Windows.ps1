# Optional alternative to double-clicking the .cmd file.
# Example: .\Install-on-Windows.ps1 -AdbPath 'C:\Android\platform-tools\adb.exe'
[CmdletBinding()]
param([string]$AdbPath)
$ErrorActionPreference = 'Stop'
$previousPath = $env:LUMEN_ADB
$previousMode = $env:LUMEN_FROM_PS
try {
    if ($AdbPath) {
        $item = Get-Item -LiteralPath $AdbPath
        if ($item.PSIsContainer -or $item.Name -ine 'adb.exe') {
            throw 'Select the adb.exe file from your Android SDK platform-tools directory.'
        }
        $env:LUMEN_ADB = $item.FullName
    }
    $env:LUMEN_FROM_PS = '1'
    & (Join-Path $PSScriptRoot 'Install-on-Windows.cmd')
    $result = $LASTEXITCODE
} finally {
    $env:LUMEN_ADB = $previousPath
    $env:LUMEN_FROM_PS = $previousMode
}
exit $result
