"""Offline portable installation, launch modes and failed-update recovery."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import desktop_setup as setup


def package(entries):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for name, contents, link in entries:
            info = tarfile.TarInfo(f"llama-{setup.BUILD}/{name}")
            if link:
                info.type, info.linkname = tarfile.SYMTYPE, link
            info.mode, info.size = 0o755, len(contents)
            tar.addfile(info, io.BytesIO(contents))
    return data.getvalue()


class Response(io.BytesIO):
    def geturl(self):
        return "https://example.invalid/verified"


class PlatformInstaller(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="SolveAloud desktop ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = self.root / "llama.cpp"
        self.data = package([("llama-server", b"test fixture", None)])
        url = patch("desktop_setup.urllib.request.urlopen", return_value=Response(self.data))
        self.download = url.start()
        self.addCleanup(url.stop)
        release = patch.dict(setup.RELEASES, {"test": (len(self.data), hashlib.sha256(self.data).hexdigest())})
        release.start()
        self.addCleanup(release.stop)
        log = contextlib.redirect_stdout(io.StringIO())
        log.__enter__()
        self.addCleanup(log.__exit__, None, None, None)

    def test_runtime_selection(self):
        variants = set()
        for system in ("Linux", "Darwin"):
            for machine in ("x86_64", "aarch64"):
                variants.add(setup.release_name(system, machine, False))
                if system == "Linux":
                    variants.add(setup.release_name(system, machine, True))
        self.assertEqual(variants, set(setup.RELEASES) - {"test"})
        for system, machine, vulkan in [("Linux", "i686", False), ("Darwin", "arm64", True)]:
            with self.assertRaises(ValueError):
                setup.release_name(system, machine, vulkan)

    def test_validated_install_and_refuse_overwrite(self):
        with patch.object(setup, "inspect_runtime") as inspect:
            setup.install("test", self.target)
            inspect.assert_called_once()
        self.assertEqual((self.target / "llama-server").read_bytes(), b"test fixture")
        with self.assertRaisesRegex(ValueError, "overwrite"):
            setup.install("test", self.target)
        self.download.assert_called_once()
        self.assertEqual(list(self.root.iterdir()), [self.target])

    def test_failed_validation_and_bad_digest_leave_nothing(self):
        with patch.object(setup, "inspect_runtime", side_effect=ValueError("unsupported")):
            with self.assertRaisesRegex(ValueError, "unsupported"):
                setup.install("test", self.target)
        self.assertEqual(list(self.root.iterdir()), [])
        self.download.return_value = Response(b"a" * len(self.data))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            setup.install("test", self.target)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_destination_appearing_during_download_is_preserved(self):
        def competing_install(*_):
            self.target.mkdir()
            (self.target / "existing.txt").write_text("keep")
        with patch.object(setup, "inspect_runtime", side_effect=competing_install):
            with self.assertRaisesRegex(ValueError, "Destination appeared"):
                setup.install("test", self.target)
        self.assertEqual((self.target / "existing.txt").read_text(), "keep")
        self.assertEqual(list(self.root.iterdir()), [self.target])

    def test_unsafe_archive_members_are_never_followed(self):
        archive = self.root / "unsafe.tar.gz"
        entries = [("../outside", b"bad", None), ("libunsafe", b"", "../outside"),
                   ("libabsolute", b"", "/outside")]
        for i, entry in enumerate(entries):
            archive.write_bytes(package([entry]))
            with self.assertRaises(ValueError):
                setup.unpack(archive, self.root / str(i))
            self.assertFalse((self.root / "outside").exists())

    def test_dashboard_only_and_check_do_not_download(self):
        with patch.object(setup, "ROOT", self.root), patch.object(setup, "check_dashboard"):
            for args in ([], ["--check"], ["--tutor", "--check"]):
                with patch.object(sys, "argv", ["desktop_setup.py", *args]):
                    if "--tutor" in args:
                        with self.assertRaisesRegex(ValueError, "llama-server"):
                            setup.main()
                    else:
                        setup.main()
        self.download.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_offline_setup_loads_the_release_assets(self):
        setup.check_dashboard()
        self.download.assert_not_called()

    def test_release_uses_separate_quest_package(self):
        apk = ROOT / "SolveAloud-Quest.apk"
        checksum = hashlib.sha256(apk.read_bytes()).hexdigest()
        line = (ROOT / "SHA256SUMS.txt").read_text("ascii").splitlines()[0]
        self.assertEqual(line, f"{checksum}  {apk.name}")
        with ZipFile(apk) as release:
            manifest = release.read("AndroidManifest.xml")
        # Compiled manifests can have a UTF-8 or UTF-16LE string pool. A renamed
        # legacy APK must not be shipped under the new filename and checksum.
        encodings = ("utf-8", "utf-16le")
        self.assertTrue(any("study.solvealoud.quest".encode(enc) in manifest for enc in encodings))
        self.assertFalse(any("study.lumen.quest".encode(enc) in manifest for enc in encodings))

    def test_bad_apk_blocks_offline_assets(self):
        shutil.copyfile(ROOT / "SHA256SUMS.txt", self.root / "SHA256SUMS.txt")
        (self.root / "SolveAloud-Quest.apk").write_bytes(b"corrupted")
        with patch("dashboard_server.ROOT", self.root), self.assertRaisesRegex(ValueError, "SolveAloud-Quest.apk"):
            setup.check_dashboard()
        self.download.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX launchers")
    def test_shell_launchers_forward_options_from_another_directory(self):
        shutil.copytree(ROOT / "scripts", self.root / "scripts")
        for script in ("desktop_setup", "dashboard_server", "start_tutor"):
            (self.root / (script + ".py")).write_text(
                "import json, sys\nprint(json.dumps(sys.argv))\nsys.exit(7)\n", encoding="ascii")
        cases = {"Setup-Linux.sh": "desktop_setup", "Setup-Mac.command": "desktop_setup",
                 "Start-Qwen-on-Linux.sh": "start_tutor",
                 "Start-Qwen-on-Mac.command": "start_tutor"}
        for suffix in (".sh", ".command"):
            cases["Start-Dashboard" + suffix] = "dashboard_server"
            cases["Start-Desktop" + suffix] = "start_tutor"
        for wrapper, script in cases.items():
            with self.subTest(wrapper=wrapper):
                shutil.copyfile(ROOT / wrapper, self.root / wrapper)
                result = subprocess.run(["bash", str(self.root / wrapper), "--option", "path with spaces"],
                                        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 7, result.stderr)
                flags = ["--desktop"] if wrapper.startswith("Start-Desktop") else []
                self.assertEqual(json.loads(result.stdout), [
                    str(self.root.resolve() / (script + ".py")), *flags, "--option", "path with spaces"])

    @unittest.skipIf(os.name == "nt", "POSIX USB installer")
    def test_usb_installers_check_the_package_and_target_before_install(self):
        for name in ("Install-on-Linux.sh", "Install-on-Mac.command"):
            shutil.copyfile(ROOT / name, self.root / name)
        apk = self.root / "SolveAloud-Quest.apk"
        apk.write_bytes(b"fixture")
        checksum = hashlib.sha256(apk.read_bytes()).hexdigest()
        sums = self.root / "SHA256SUMS.txt"
        adb = self.root / "test adb"
        adb.write_text("""#!/bin/bash
echo "$*" >> calls
case "$*" in
    "-d get-serialno") echo QUEST42 ;;
    "-s QUEST42 get-state") echo device ;;
    "-s QUEST42 shell getprop ro.product.model") echo "$SIM_MODEL" ;;
    "-s QUEST42 shell getprop ro.product.device") echo other ;;
    "-s QUEST42 install -r $(pwd -P)/SolveAloud-Quest.apk") echo Success ;;
    "-s QUEST42 shell am start -W -n study.solvealoud.quest/.MainActivity") echo "Status: ok" ;;
    *) exit 1 ;;
esac
""", encoding="ascii")
        adb.chmod(0o700)
        calls = self.root / "calls"
        env = dict(os.environ, SIM_MODEL="Quest 3", LUMEN_ADB=str(adb))
        env.pop("SOLVEALOUD_ADB", None)
        for wrapper in ("Install-on-Mac.command", "Install-on-Linux.sh"):
            def invoke(*args):
                calls.unlink(missing_ok=True)
                return subprocess.run(["bash", wrapper, *args], cwd=self.root, env=env,
                                      stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=15)

            with self.subTest(wrapper=wrapper):
                for invalid in [f"{checksum}  Lumen-Quest.apk", "0" * 64 + "  SolveAloud-Quest.apk"]:
                    sums.write_text(invalid + "\n", encoding="ascii")
                    self.assertNotEqual(invoke().returncode, 0)
                    self.assertFalse(calls.exists())
                sums.write_bytes(f"{checksum}  {apk.name}\r\n".encode("ascii"))
                self.assertEqual(invoke("--check").returncode, 0)
                self.assertFalse(calls.exists())
                env["SIM_MODEL"] = "Phone"
                self.assertNotEqual(invoke().returncode, 0)
                self.assertNotIn("install", calls.read_text())
                env["SIM_MODEL"] = "Quest 3"
                run = invoke()
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                commands = calls.read_text().splitlines()
                self.assertEqual(commands[-2:], [
                    f"-s QUEST42 install -r {apk.resolve()}",
                    "-s QUEST42 shell am start -W -n study.solvealoud.quest/.MainActivity"])
                self.assertFalse(any("uninstall" in cmd or "study.lumen." in cmd for cmd in commands))
                # The second wrapper must prefer the current override over a stale legacy one.
                env.update(SOLVEALOUD_ADB=str(adb), LUMEN_ADB=str(self.root / "missing"))

    @unittest.skipUnless(os.name == "nt", "Requires cmd.exe")
    def test_windows_launchers_without_model_or_adb(self):
        cmd = str(Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe")
        for wrapper, flag in (("Setup-Desktop.cmd", "--check"), ("Start-Dashboard.cmd", "--help"),
                              ("Start-Qwen-on-Windows.cmd", "--help"), ("Install-on-Windows.cmd", "--check"),
                              ("Start-Desktop.cmd", "--help")):
            with self.subTest(wrapper=wrapper):
                result = subprocess.run([cmd, "/d", "/c", wrapper, flag], cwd=ROOT, text=True,
                                        stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
