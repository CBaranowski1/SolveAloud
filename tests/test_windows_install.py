"""Run the actual Windows batch installer against a harmless local stand-in.

cmd.exe chains into another batch file instead of returning from it, so the
fixture must be a real executable. Windows' included .NET Framework compiler
builds it in a temporary folder. No Android tools, USB access or APK are used.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = 'Install-on-Windows.cmd'
SERIAL = 'SOLVEALOUD123'
FAKE = r"""
using System;
using System.IO;

class TestDevice {
    static int Main(string[] args) {
        File.AppendAllText("commands.txt", String.Join("\t", args) + Environment.NewLine);
        string command = String.Join(" ", args);
        string mode = Environment.GetEnvironmentVariable("SOLVEALOUD_TEST_DEVICE");
        if (command.StartsWith("/c VAN ") || command.StartsWith("/c ASN ")) {
            return 1 + args[1].IndexOf(mode);
        }
        if (command.EndsWith("fit_head.py --focus verified --test-reload") ||
            command.EndsWith("fit_head.py --focus all --test-reload")) return 0;
        if (command == "-d get-serialno") {
            Console.WriteLine("SOLVEALOUD123");
        } else if (command == "-s SOLVEALOUD123 get-state") {
            Console.WriteLine(mode == "denied" ? "unauthorized" : "device");
        } else if (command == "-s SOLVEALOUD123 shell getprop ro.product.model") {
            Console.WriteLine(mode == "quest" ? "Quest 3" : "Other device");
        } else if (command == "-s SOLVEALOUD123 shell getprop ro.product.device") {
            Console.WriteLine(mode == "wrong" ? "other" : "eureka");
        } else if (args.Length == 5 && args[2] == "install" && args[3] == "-r") {
            Console.WriteLine(mode == "failed" ? "Failure [TEST]" : "Success");
        } else if (command == "-s SOLVEALOUD123 shell am start -W -n study.solvealoud.quest/.MainActivity") {
            Console.WriteLine("Status: ok");
        } else {
            return 2;
        }
        return 0;
    }
}
"""


@unittest.skipUnless(os.name == 'nt', 'Requires Windows cmd.exe and .NET Framework')
class WindowsInstaller(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.system = Path(os.environ['SystemRoot'])
        paths = [cls.system / 'Microsoft.NET' / arch / 'v4.0.30319' / 'csc.exe'
                 for arch in ('Framework64', 'Framework')]
        compiler = next((p for p in paths if p.is_file()), None)
        if compiler is None:
            raise RuntimeError('Windows .NET Framework compiler missing from test runner.')
        (cls.root / 'fixture.cs').write_text(FAKE, encoding='ascii')
        subprocess.run([str(compiler), '/nologo', '/target:exe', '/out:fixture.exe', 'fixture.cs'],
                       cwd=cls.root, check=True, timeout=45)

    def run_installer(self, mode, *, legacy=False, powershell=False):
        with tempfile.TemporaryDirectory(prefix='Quest setup ', dir=self.root) as tmp:
            folder = Path(tmp)
            shutil.copyfile(ROOT / INSTALLER, folder / INSTALLER)
            apk = folder / 'SolveAloud-Quest.apk'
            apk.write_bytes(b'Empty test fixture')
            checksum = hashlib.sha256(apk.read_bytes()).hexdigest()
            (folder / 'SHA256SUMS.txt').write_text(f'{checksum}  {apk.name}\n', encoding='ascii')
            fake = folder / 'adb.exe'
            shutil.copyfile(self.root / 'fixture.exe', fake)
            # Restrict discovery to this fixture even if the runner has an Android SDK.
            system32 = self.system / 'System32'
            env = dict(os.environ)
            env.update(PATH=str(system32), ANDROID_HOME=tmp, ANDROID_SDK_ROOT=tmp,
                       LOCALAPPDATA=tmp, TEMP=tmp, TMP=tmp,
                       LUMEN_ADB=str(fake) if legacy else str(folder/'missing.exe'),
                       SOLVEALOUD_FROM_PS='1', SOLVEALOUD_TEST_DEVICE=mode)
            if legacy:
                env.pop('SOLVEALOUD_ADB', None)
            else:
                env['SOLVEALOUD_ADB'] = str(fake)
            if powershell:
                wrapper = 'Install-on-Windows.ps1'
                shutil.copyfile(ROOT / wrapper, folder / wrapper)
                env['SOLVEALOUD_ADB'] = str(folder / 'missing.exe')
                shell = system32 / 'WindowsPowerShell/v1.0/powershell.exe'
                command = [str(shell), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
                           '-File', wrapper, '-AdbPath', str(fake)]
                check = subprocess.run([*command, '-CheckOnly'], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                       capture_output=True, text=True, errors='replace', timeout=30)
                self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
                self.assertFalse((folder / 'commands.txt').exists())
            else:
                command = [str(system32 / 'cmd.exe'), '/d', '/v:off', '/c', INSTALLER]
            run = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                 capture_output=True, text=True, errors='replace', timeout=30)
            log = folder / 'commands.txt'
            self.assertTrue(log.exists(), run.stdout + run.stderr)
            calls = [line.split('\t') for line in log.read_text(encoding='utf-8-sig').splitlines()]
            self.assertEqual(calls[0], ['-d', 'get-serialno'])
            for call in calls[1:]:
                self.assertEqual(call[:2], ['-s', SERIAL])
                if call[2:4] == ['install', '-r']:
                    # PowerShell can expand an 8.3 temporary path. Check file
                    # identity while the fixture still exists, then compare commands.
                    self.assertEqual(len(call), 5)
                    target = Path(call[4])
                    self.assertTrue(target.is_absolute())
                    self.assertTrue(target.samefile(apk), (target, apk))
                    call[4] = str(apk)
            self.assertFalse([x for x in folder.glob('SolveAloud-*') if x.is_dir()])
            return run, [args[2:] for args in calls[1:]], str(apk)

    def test_math_menus_run_only_the_chosen_commands(self):
        # Replace choice.exe, training and the download script with harmless
        # fixtures. Exercise the actual batch logic, including paths with spaces.
        for menu, keys in [('Train-STEM.cmd','VAN'), ('Install-Math-Checks.cmd','ASN')]:
            for key in keys:
                with self.subTest(menu=menu, key=key), tempfile.TemporaryDirectory(prefix='Math menu ') as tmp:
                    dest = Path(tmp)
                    (dest/'python-embed').mkdir()
                    shutil.copyfile(ROOT/menu, dest/menu)
                    for name in ('choice.exe','python-embed/python.exe'):
                        shutil.copyfile(self.root/'fixture.exe',dest/name)
                    (dest/'Get-MathRuntime.ps1').write_text(
                        "param([switch]$SkipLean)\n[IO.File]::WriteAllText((Join-Path $PWD 'mode.txt'),$SkipLean.ToString())\n",
                        encoding='ascii')
                    system = self.system/'System32'
                    env = dict(os.environ, PATH=tmp+';'+str(system),SOLVEALOUD_TEST_DEVICE=key)
                    run = subprocess.run([str(system/'cmd.exe'),'/d','/v:off','/c',menu],
                        cwd=dest,env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=30)
                    self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                    commands = (dest/'commands.txt').read_text(encoding='utf-8-sig').splitlines()
                    self.assertEqual(len(commands), 2 if key!='N' and menu.startswith('Train') else 1)
                    if len(commands)>1:
                        focus = 'verified' if key=='V' else 'all'
                        self.assertEqual(commands[-1].split('\t')[1:],['--focus',focus,'--test-reload'])
                    if key!='N' and menu.startswith('Install'):
                        self.assertEqual((dest/'mode.txt').read_text(),str(key=='S'))
                    else:
                        self.assertFalse((dest/'mode.txt').exists())

    def test_setup_refuses_corrupt_package_before_install(self):
        with tempfile.TemporaryDirectory(prefix="setup check ",dir=self.root) as tmp:
            dest = Path(tmp)
            for name in ("Setup-SolveAloud.cmd", INSTALLER, "SHA256SUMS.txt"):
                shutil.copyfile(ROOT/name,dest/name)
            (dest/"SolveAloud-Quest.apk").write_bytes(b"changed")
            for wrapper in ('Setup-SolveAloud.cmd', INSTALLER):
                with self.subTest(wrapper=wrapper):
                    run = subprocess.run([str(self.system/'System32'/'cmd.exe'),'/d','/c',wrapper,'--check'],
                                         cwd=dest,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=30)
                    self.assertEqual(run.returncode,1)
                    self.assertIn("could not be verified",run.stdout)
                    self.assertFalse((dest/"python-embed").exists())

    def test_install_and_launch_by_model_or_product(self):
        for mode, powershell in [('quest', False), ('eureka', False), ('quest', True)]:
            with self.subTest(mode=mode, powershell=powershell):
                result, commands, apk = self.run_installer(mode, legacy=mode == 'eureka', powershell=powershell)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                expected = [['get-state'], ['shell', 'getprop', 'ro.product.model']]
                if mode == 'eureka':
                    expected.append(['shell', 'getprop', 'ro.product.device'])
                self.assertEqual(commands, expected + [
                    ['install', '-r', apk],
                    ['shell', 'am', 'start', '-W', '-n', 'study.solvealoud.quest/.MainActivity']])

    def test_wrong_or_unauthorized_device_never_installs(self):
        for mode in ('wrong', 'denied'):
            with self.subTest(mode=mode):
                result, commands, _ = self.run_installer(mode)
                self.assertNotEqual(result.returncode, 0)
                expected = [['get-state']]
                if mode == 'wrong':
                    expected.extend([['shell', 'getprop', 'ro.product.model'],
                                     ['shell', 'getprop', 'ro.product.device']])
                    self.assertIn('Nothing installed', result.stdout)
                self.assertEqual(commands, expected)

    def test_install_failure_never_launches(self):
        result, commands, apk = self.run_installer('failed')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(commands[-1], ['install', '-r', apk])
        self.assertIn('Installation failed', result.stdout)


if __name__ == '__main__':
    unittest.main()
