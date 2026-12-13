"""Exercise upgrade paths without using the user's actual home or running a model."""
from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import harness
import lean_check
import send_photo
import solvealoud_paths as paths
import start_tutor as tutor
from stem import evaluate


class UpgradePaths(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="private home ")))
        self.new = self.home / "SolveAloud"
        self.old = self.home / "Lumen"
        self.root = self.home / "project"
        stack.enter_context(patch.object(Path, "home", return_value=self.home))
        stack.enter_context(patch.dict(os.environ))
        for name in list(os.environ):
            if name.startswith(("LUMEN_", "SOLVEALOUD_")):
                del os.environ[name]

    @staticmethod
    def write(path, value=b"fixture"):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(value)
        if os.name != "nt":
            path.chmod(0o600)
        return path

    def test_fresh_install_and_unrelated_folder_create_nothing(self):
        self.write(self.old / "notes.txt")
        self.assertEqual(paths.data_home(), self.new)
        self.assertEqual(harness.db_path(), self.new / "readings.sqlite3")
        self.assertEqual(paths.model_path(self.root, tutor.FILE), self.new / "models" / tutor.FILE)
        self.assertEqual(paths.install_home("stem/reader-head.gguf"), self.new)
        self.assertFalse(self.new.exists())

    def test_vault_survives_empty_new_install_and_profiles_never_merge(self):
        with patch.dict(os.environ, LUMEN_HOME=str(self.old)):
            harness.sync({"id":"R1", "title":"Reading", "pages":["original"]})
        before = (self.old / "readings.sqlite3").read_bytes()
        self.write(self.new / "math-report.json")
        self.assertEqual(harness.db_path(), self.old / "readings.sqlite3")
        self.assertEqual(harness.load("R1"), ["original"])
        self.assertFalse((self.new / "readings.sqlite3").exists())
        with patch.dict(os.environ, SOLVEALOUD_HOME=str(self.new)):
            harness.sync({"id":"R1", "title":"Reading", "pages":["new"]})
        self.assertEqual(harness.load("R1"), ["new"])
        self.assertEqual((self.old / "readings.sqlite3").read_bytes(), before)

    def test_new_settings_override_or_explicitly_clear_old_settings(self):
        for name in ("HOME", "MODEL", "SERVER", "ADB", "LEAN"):
            with self.subTest(name=name):
                os.environ["LUMEN_" + name] = "old"
                self.assertEqual(paths.env(name), "old")
                os.environ["SOLVEALOUD_" + name] = "new"
                self.assertEqual(paths.env(name), "new")
                os.environ["SOLVEALOUD_" + name] = ""
                self.assertEqual(paths.env(name, "default"), "default")
        self.assertEqual(paths.data_home(), self.new)

    def test_trusted_legacy_executable_overrides_keep_existing_checks(self):
        lean = self.write(self.home / ("lean.exe" if os.name == "nt" else "lean"))
        os.environ.update(LUMEN_ADB="local adb", LUMEN_LEAN=str(lean))
        self.assertEqual(lean_check.executable(), lean)
        os.environ["SOLVEALOUD_LEAN"] = "relative/lean"
        self.assertIsNone(lean_check.executable())
        with patch.object(tutor, "executable") as executable:
            send_photo.find_adb()
            self.assertEqual(executable.call_args.args[1], "local adb")

    def test_model_scan_preserves_complete_downloads_and_resumable_partial(self):
        filename = tutor.FILE
        old = self.old / "models" / filename
        partial = self.write(old.with_name(filename + ".part"))
        self.new.mkdir()
        self.assertEqual(paths.model_path(self.root, filename), old)
        self.write(old)
        self.write(self.new / "models" / (filename + ".part"))
        self.assertEqual(paths.model_path(self.root, filename), old)
        with patch.object(evaluate, "ROOT", self.root):
            self.assertEqual(evaluate.model_path(None), old.resolve())
        fresh = self.write(self.new / "models" / filename)
        self.assertEqual(paths.model_path(self.root, filename), fresh)
        self.assertEqual(paths.model_path(self.root, filename, old.parent), old)
        self.assertEqual(partial.read_bytes(), b"fixture")
        self.assertEqual(old.read_bytes(), b"fixture")

    def test_legacy_override_reaches_verified_download_command(self):
        target = self.home / "custom" / tutor.FILE
        os.environ["LUMEN_MODEL"] = str(target)
        with patch.object(sys, "argv", ["start_tutor.py", "--download-only"]), \
                patch.object(tutor, "get_model") as verify, redirect_stdout(io.StringIO()):
            tutor.main()
            verify.assert_called_once_with(target)

    def test_adapter_and_reports_resolve_independently_in_real_entry_modules(self):
        self.write(self.old / "stem" / "reader-head.gguf")
        self.write(self.old / "stem" / "report.json")
        self.new.mkdir()
        script = ("import json, sys; from pathlib import Path; from unittest.mock import patch; "
                  "sys.path.insert(0,sys.argv[1]); patch.object(Path,'home',return_value=Path(sys.argv[2])).start(); "
                  "from stem import math_check as m, evaluate as e; "
                  "print(json.dumps(list(map(str,[m.REPORT,e.REPORT,e.APPROVAL,e.TRAINED]))))")
        for extra, selected in (({}, self.old), ({"LUMEN_HOME":str(self.home)}, self.home),
                                ({"SOLVEALOUD_HOME":str(self.new), "LUMEN_HOME":str(self.home)}, self.new)):
            out = subprocess.check_output([sys.executable, "-c", script, str(ROOT), str(self.home)],
                                          env=dict(os.environ, **extra))
            self.assertEqual(list(map(Path, json.loads(out))),
                             [selected / "math-report.json", selected / "stem/report.json",
                              selected / "stem/approval.json", self.old / "stem"])
        self.write(self.new / "stem" / "reader-head.gguf")
        self.assertEqual(paths.install_home("stem/reader-head.gguf"), self.new)

    def test_training_cache_requires_the_matching_revision(self):
        legacy = self.home / ".cache" / "lumen-stem" / "pinned"
        current = self.home / ".cache" / "solvealoud-stem"
        self.write(legacy / "config.json")
        self.assertEqual(paths.training_cache("pinned"), legacy)
        self.assertEqual(paths.training_cache("other"), current / "other")

    @unittest.skipIf(os.name == "nt", "POSIX ownership and link checks")
    def test_redirected_or_shared_legacy_paths_are_not_selected(self):
        target = self.write(self.home / "private" / "readings.sqlite3")
        self.old.symlink_to(target.parent, target_is_directory=True)
        self.assertEqual(paths.data_home(), self.new)
        self.old.unlink()
        self.old.mkdir(mode=0o700)
        link = self.old / "readings.sqlite3"
        link.symlink_to(target)
        self.write(self.old / "math-report.json")
        self.assertEqual(paths.data_home(), self.new)
        link.unlink()
        os.link(target, link)
        self.assertEqual(paths.data_home(), self.new)
        link.unlink()
        self.write(link)
        self.old.chmod(0o777)
        self.assertEqual(paths.data_home(), self.new)
        self.assertEqual(target.read_bytes(), b"fixture")


if __name__ == "__main__":
    unittest.main()
