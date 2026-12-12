"""The published model reference must describe what the launcher actually downloads."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import json
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import start_tutor as tutor
from stem import train


class ModelManifest(TestCase):
    def test_manifest_matches_launcher_and_trainer(self):
        info = json.loads((ROOT / "model/manifest.json").read_text())
        expected = dict(repository=tutor.MODEL, revision=tutor.COMMIT, filename=tutor.FILE,
                        bytes=tutor.SIZE, url=tutor.URL, sha256=tutor.DIGEST,
                        optional_bf16_sha256=train.WEIGHTS)
        for key, value in expected.items():
            self.assertEqual(info[key], value)
        self.assertEqual(train.REPO, tutor.MODEL)
        self.assertEqual(train.REV, tutor.COMMIT)

    def test_download_only_does_not_touch_devices(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, "argv",
                ["launcher", "--download-only", "--model", tmp]), patch.object(
                tutor, "get_model") as get, patch.object(tutor.hardware, "detect") as hw, patch.object(
                tutor, "executable") as exe, patch("builtins.print"):
            tutor.main()
            get.assert_called_once_with(Path(tmp) / tutor.FILE)
            hw.assert_not_called()
            exe.assert_not_called()
