#Requires -Version 5.1
<#
.SYNOPSIS
Restore the SolveAloud Windows x64 runtime beside this script.
.DESCRIPTION
From a fresh Git clone, review this file, then run from the repository root:
  powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\Get-WindowsRuntime.ps1
No administrator privileges or system Python are required. Allow 400 MB free.
This downloads Python, NumPy, the llama.cpp Vulkan server and license notices.
Run Get-MathRuntime.ps1 for optional local SymPy and Lean checks.
Keep the APK in the project root. Setup-SolveAloud.cmd handles the headset and model setup.
#>
[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Save-VerifiedDownload {
    param([string]$Uri, [string]$Destination, [string]$Sha256)
    $name = [IO.Path]::GetFileName($Uri)
    Write-Host "Downloading $name"
    Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $Destination -TimeoutSec 300
    # A nested Windows PowerShell process may inherit a different module path.
    $digest = [Security.Cryptography.SHA256]::Create()
    try {
        $stream = [IO.File]::OpenRead($Destination)
        try { $hash = [BitConverter]::ToString($digest.ComputeHash($stream)).Replace('-', '') }
        finally { $stream.Dispose() }
    }
    finally { $digest.Dispose() }
    if ($hash -ne $Sha256) {
        throw "Unexpected SHA-256 for $name. No new runtime will be installed."
    }
}

$pythonDir = Join-Path $PSScriptRoot 'python-embed'
$serverDir = Join-Path $PSScriptRoot 'llama.cpp'
foreach ($target in @($pythonDir, $serverDir)) {
    if (Test-Path -LiteralPath $target) {
        throw "Refusing to overwrite $target. Move existing runtime folders aside before retrying."
    }
}

$stage = Join-Path $PSScriptRoot ('.solvealoud-runtime-' + [Guid]::NewGuid().ToString('N'))
$oldProtocol = [Net.ServicePointManager]::SecurityProtocol
[void][IO.Directory]::CreateDirectory($stage)
try {
    # Restore the original TLS settings when this script returns to the caller.
    if ($PSVersionTable.PSEdition -eq 'Desktop') {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    }
    $python = Join-Path $stage 'python-embed'
    $server = Join-Path $stage 'llama.cpp'
    $raw = Join-Path $stage 'vulkan'
    $pyZip = Join-Path $stage 'python.zip'
    $npZip = Join-Path $stage 'numpy.zip'
    $llamaZip = Join-Path $stage 'llama.zip'
    $source = 'https://raw.githubusercontent.com/ggml-org/llama.cpp/88405c1afe4557e6e90e078650d94d61a3a568aa'
    [void][IO.Directory]::CreateDirectory($server)
    Save-VerifiedDownload 'https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip' $pyZip '76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0'
    Save-VerifiedDownload 'https://files.pythonhosted.org/packages/0c/88/e2eaa6cffb115b85ed7c7c87775cb8bcf0816816bc98ca8dbfa2ee33fe6e/numpy-2.3.5-cp313-cp313-win_amd64.whl' $npZip '00dc4e846108a382c5869e77c6ed514394bdeb3403461d25a829711041217d5b'
    Save-VerifiedDownload 'https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-vulkan-x64.zip' $llamaZip '71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd'
    Save-VerifiedDownload "$source/LICENSE" (Join-Path $server 'LICENSE') '94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d'
    Save-VerifiedDownload "$source/licenses/LICENSE-jsonhpp" (Join-Path $server 'LICENSE-jsonhpp') 'c0d068392ea65358b798b8c165103560f06e9e3b38c4ab4e2d8810a7b931af86'

    Write-Host 'All downloads verified. Extracting the runtime.'
    [IO.Compression.ZipFile]::ExtractToDirectory($pyZip, $python)
    [IO.Compression.ZipFile]::ExtractToDirectory($npZip, $python)
    # Add the project root to isolated Python's import path. Keep site disabled.
    $pth = Join-Path $python 'python313._pth'
    $text = [IO.File]::ReadAllText($pth).Replace("`r`n.`r`n", "`r`n.`r`n..`n")
    if (($text -split '\r?\n') -notcontains '..') { throw 'Unexpected Python path file.' }
    [IO.File]::WriteAllText($pth, $text, [Text.Encoding]::ASCII)

    [IO.Compression.ZipFile]::ExtractToDirectory($llamaZip, $raw)
    $files = @('ggml-base.dll', 'ggml-vulkan.dll', 'ggml.dll', 'libomp.dll',
               'llama-common.dll', 'llama-server-impl.dll', 'llama-server.exe',
               'llama.dll', 'mtmd.dll', 'LICENSE-LLVM-OpenMP')
    $files += @(Get-ChildItem -LiteralPath $raw -File -Filter 'ggml-cpu-*.dll' | Select-Object -ExpandProperty Name)
    if ($files -notcontains 'ggml-cpu-x64.dll') { throw 'Missing llama.cpp CPU backend.' }
    foreach ($file in $files) {
        [IO.File]::Move((Join-Path $raw $file), (Join-Path $server $file))
    }

    [IO.Directory]::Move($python, $pythonDir)
    try {
        [IO.Directory]::Move($server, $serverDir)
    }
    catch {
        # Keep the two installations together if publication of the server fails.
        [IO.Directory]::Move($pythonDir, $python)
        throw
    }
    Write-Host 'Windows x64 runtime ready. Run Start-Desktop.cmd, or use Setup-SolveAloud.cmd for Quest.'
}
finally {
    [Net.ServicePointManager]::SecurityProtocol = $oldProtocol
    [IO.Directory]::Delete($stage, $true)
}
