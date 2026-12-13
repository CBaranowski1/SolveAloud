#Requires -Version 5.1
<#
.SYNOPSIS
Install optional checks for an existing SolveAloud Windows x64 runtime.
.DESCRIPTION
Close SolveAloud before installation. No admin rights, system Python or pip needed.
Run .\Get-MathRuntime.ps1 for all checks, or pass -SkipLean for SymPy only.
Pass -CheckOnly to check installed tools without changing files or downloading.
#>
[CmdletBinding()]
param(
    [switch]$SkipLean,
    [switch]$CheckOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.IO.Compression.FileSystem

$pythonDir = Join-Path $PSScriptRoot 'python-embed'
$python = Join-Path $pythonDir 'python.exe'
$leanDir = Join-Path $PSScriptRoot 'lean-runtime'
$stage = Join-Path $PSScriptRoot ('.solvealoud-runtime-' + [Guid]::NewGuid().ToString('N'))

function Expand-VerifiedArchive {
    param([string]$Uri, [string]$Sha256, [string]$Folder)
    $name = [IO.Path]::GetFileName($Uri)
    $archive = Join-Path $stage $name
    Write-Host "Downloading $name"
    Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $archive -TimeoutSec 1800
    # A nested Windows PowerShell process may inherit a different module path.
    $digest = [Security.Cryptography.SHA256]::Create()
    try {
        $stream = [IO.File]::OpenRead($archive)
        try { $hash = [BitConverter]::ToString($digest.ComputeHash($stream)).Replace('-', '') }
        finally { $stream.Dispose() }
    }
    finally { $digest.Dispose() }
    if ($hash -ne $Sha256) {
        throw "SHA-256 mismatch for $name. The archive was rejected."
    }
    Write-Host "Verified $name. Extracting files."
    [IO.Compression.ZipFile]::ExtractToDirectory($archive, $Folder)
    [IO.File]::Delete($archive)
}

function Confirm-Symbolic {
    # Verify imports with the same isolated interpreter the tutor uses.
    $probe = "import sympy as s, mpmath as m, sys; x = s.Symbol('x'); sys.exit(0 if s.__version__ == '1.14.0' and m.__version__ == '1.3.0' and s.diff(x**2,x) == 2*x else 1)"
    & $python -B -c $probe
    if ($LASTEXITCODE -ne 0) {
        throw 'The symbolic math check failed. Restore a clean embedded runtime and try again.'
    }
    Write-Host 'SymPy 1.14.0 and mpmath 1.3.0 are ready.'
}

function Install-Symbolic {
    # Pure Python wheels. Install only packages and metadata including licenses.
    # Leave python313._pth and all pre-existing runtime components intact.
    $names = @('mpmath', 'mpmath-1.3.0.dist-info', 'sympy', 'sympy-1.14.0.dist-info')
    $present = @($names | Where-Object { Test-Path -LiteralPath (Join-Path $pythonDir $_) })
    if ($present.Count -eq $names.Count) {
        Confirm-Symbolic
        return
    }
    if ($present.Count -gt 0) {
        throw 'Partial or conflicting math installation. Existing files were preserved. Use a clean SolveAloud runtime.'
    }
    if ($CheckOnly) { throw 'The symbolic math dependencies are missing.' }

    $wheels = Join-Path $stage 'wheels'
    Expand-VerifiedArchive 'https://files.pythonhosted.org/packages/43/e3/7d92a15f894aa0c9c4b49b8ee9ac9850d6e63b03c9c32c0367a13ae62209/mpmath-1.3.0-py3-none-any.whl' 'a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c' $wheels
    Expand-VerifiedArchive 'https://files.pythonhosted.org/packages/a2/09/77d55d46fd61b4a135c444fc97158ef34a095e5681d0a6c10b75bf356191/sympy-1.14.0-py3-none-any.whl' 'e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5' $wheels

    $installed = @()
    try {
        foreach ($name in $names) {
            $target = Join-Path $pythonDir $name
            [IO.Directory]::Move((Join-Path $wheels $name), $target)
            $installed += $target
        }
        Confirm-Symbolic
    }
    catch {
        # Only roll back the directories created by this invocation.
        foreach ($target in $installed) {
            [IO.Directory]::Move($target, (Join-Path $wheels ([IO.Path]::GetFileName($target))))
        }
        throw
    }
}

function Confirm-Lean {
    param([string]$Directory)
    $exe = Join-Path $Directory 'bin/lean.exe'
    if (-not [IO.File]::Exists($exe) -or -not [IO.File]::Exists((Join-Path $Directory 'lib/lean/Init.olean'))) {
        throw 'Incomplete Lean distribution. Use a clean lean-runtime folder.'
    }
    $version = & $exe --version
    if ($LASTEXITCODE -ne 0 -or "$version" -notmatch '^Lean \(version 4\.36\.0(?:,|\))') {
        throw 'The Lean version check failed. Expected Lean 4.36.0.'
    }
}

function Install-Lean {
    if (Test-Path -LiteralPath $leanDir) {
        Confirm-Lean $leanDir
    } else {
        if ($CheckOnly) { throw 'Lean is missing.' }
        $raw = Join-Path $stage 'lean'
        Expand-VerifiedArchive 'https://github.com/leanprover/lean4/releases/download/v4.36.0/lean-4.36.0-windows.zip' '5af5f955df6cfe37082d71c56c7d47fe620faa9f59e14b917b43976c08dc676b' $raw
        $folders = @(Get-ChildItem -LiteralPath $raw -Directory)
        if ($folders.Count -ne 1) { throw 'Unexpected Lean archive layout.' }
        Confirm-Lean $folders[0].FullName
        [IO.Directory]::Move($folders[0].FullName, $leanDir)
    }
    Write-Host 'Lean 4.36.0 is ready.'
}

if (-not [IO.File]::Exists($python) -or -not [IO.File]::Exists((Join-Path $pythonDir 'python313._pth'))) {
    throw 'Run Get-WindowsRuntime.ps1 or Setup-SolveAloud.cmd to prepare embedded Python first.'
}
$oldProtocol = [Net.ServicePointManager]::SecurityProtocol
if (-not $CheckOnly) { [void][IO.Directory]::CreateDirectory($stage) }
try {
    if ($PSVersionTable.PSEdition -eq 'Desktop') {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    }
    Install-Symbolic
    if (-not $SkipLean) { Install-Lean }
}
finally {
    [Net.ServicePointManager]::SecurityProtocol = $oldProtocol
    if (-not $CheckOnly -and [IO.Directory]::Exists($stage)) {
        [IO.Directory]::Delete($stage, $true)
    }
}
