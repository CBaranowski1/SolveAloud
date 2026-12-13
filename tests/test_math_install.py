"""Exercise the optional installer without downloading a compiler or touching the user's runtime."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = 'Get-MathRuntime.ps1'
SHELL = (str(Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe')
         if os.name == 'nt' else shutil.which('pwsh'))


class MathInstaller(unittest.TestCase):
    def test_pinned_downloads_and_optional_setup(self):
        source = (ROOT / SCRIPT).read_text(encoding='ascii')
        downloads = re.findall(r"Expand-VerifiedArchive '(https://[^']+)' '([a-f0-9]{64})'", source)
        self.assertCountEqual([uri.split('/')[-1] for uri, _ in downloads], [
            'sympy-1.14.0-py3-none-any.whl', 'mpmath-1.3.0-py3-none-any.whl',
            'lean-4.36.0-windows.zip'])
        self.assertEqual(len({digest for _, digest in downloads}), 3)
        setup = (ROOT / 'Setup-SolveAloud.cmd').read_text(encoding='ascii')
        self.assertLess(setup.index('if "%verifyOnly%"=="1" exit /b 0'),
                        setup.index('Install-Math-Checks.cmd'))
        self.assertLess(setup.index('Install-on-Windows.cmd" --check'), setup.index('Get-WindowsRuntime.ps1'))
        self.assertLess(setup.index('Install-Math-Checks.cmd'), setup.rindex('Install-on-Windows.cmd'))
        self.assertIn('/lean-runtime/', (ROOT / '.gitignore').read_text().splitlines())


@unittest.skipUnless(SHELL, 'Requires Windows PowerShell or pwsh')
class MathInstallerFailureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='SolveAloud math ')
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.runtime = self.folder / 'python-embed'
        self.runtime.mkdir()
        self.path_file = self.runtime / 'python313._pth'
        self.path_file.write_bytes(b'python313.zip\r\n.\r\n..\r\n')
        (self.runtime / 'python.exe').touch()
        shutil.copyfile(ROOT / SCRIPT, self.folder / SCRIPT)
        (self.folder / 'mock.ps1').write_text(
            """$ErrorActionPreference = 'Stop'
function global:Invoke-WebRequest {
    param([switch]$UseBasicParsing, [string]$Uri, [string]$OutFile, [int]$TimeoutSec)
    [IO.File]::WriteAllText((Join-Path $PWD 'requested.txt'), $Uri)
    [IO.File]::WriteAllText($OutFile, 'Corrupted download fixture')
}
& (Join-Path $PSScriptRoot 'Get-MathRuntime.ps1') @args
""", encoding='ascii')

    def run_failure(self, *args):
        result = subprocess.run([SHELL, '-NoProfile', '-NonInteractive', '-File', 'mock.ps1', *args],
                                capture_output=True, text=True, errors='replace', timeout=30,
                                cwd=self.folder)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.path_file.read_bytes(), b'python313.zip\r\n.\r\n..\r\n')
        self.assertFalse(list(self.folder.glob('.solvealoud-runtime-*')))
        self.assertFalse((self.folder / 'lean-runtime').exists())
        return result.stdout + result.stderr

    def test_bad_download_never_extracts(self):
        report = self.run_failure('-SkipLean')
        self.assertIn('SHA-256 mismatch', report)
        self.assertIn('mpmath-1.3.0', (self.folder / 'requested.txt').read_text())
        self.assertFalse((self.runtime / 'mpmath').exists())
        self.assertFalse((self.runtime / 'sympy').exists())

    def test_check_only_never_downloads(self):
        self.assertIn('dependencies are missing', self.run_failure('-CheckOnly'))
        self.assertFalse((self.folder / 'requested.txt').exists())

    def test_existing_installation_left_untouched(self):
        existing = self.runtime / 'sympy'
        existing.mkdir()
        local = existing / 'local.txt'
        local.write_text('local')
        report = self.run_failure()
        self.assertIn('Partial or conflicting', report)
        self.assertEqual(local.read_text(), 'local')
        self.assertFalse((self.folder / 'requested.txt').exists())


if __name__ == '__main__':
    unittest.main()
