#!/usr/bin/env python3
"""Copy one previously exported photo to a USB Quest 3. No account or camera access."""
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import start_tutor as tutor
import photo_clean
import solvealoud_paths as paths

MAX_BYTES = 25 * 1024 * 1024  # Same limit as capture.js.
PICKER = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$d = New-Object System.Windows.Forms.OpenFileDialog
try {
    $d.Title = 'Select one previously exported photo for SolveAloud'
    $d.Filter = 'Photos (*.jpg, *.jpeg, *.png, *.webp)|*.jpg;*.jpeg;*.png;*.webp'
    $d.Multiselect = $false
    $d.CheckFileExists = $true
    $d.RestoreDirectory = $true
    if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        [Console]::Write($d.FileName)
    }
} finally {
    $d.Dispose()
}
"""


def pick_photo():
    if sys.platform != "win32":
        raise tutor.Problem("Supply one file path after send_photo.py.")
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(shell), "-NoProfile", "-STA", "-NonInteractive", "-Command", PICKER],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False,
    )
    if result.returncode:
        raise tutor.Problem("Could not open the picker. Drag a photo onto the launcher.")
    return result.stdout.decode("utf-8-sig")


def photo_type(path):
    if not path.is_file() or path.is_symlink():
        raise tutor.Problem("Choose one regular image file.")
    size = path.stat().st_size
    if not 0 < size <= MAX_BYTES:
        raise tutor.Problem("Choose a nonempty image up to 25 MiB.")
    with path.open("rb") as stream:
        header = stream.read(16)
    suffix = path.suffix.lower()
    if suffix in (".jpg", ".jpeg") and header.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if suffix == ".png" and header.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if (suffix == ".webp" and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
            and header[12:16] in (b"VP8 ", b"VP8L", b"VP8X")):
        return ".webp"
    raise tutor.Problem("Select a JPG, PNG or WebP file with a matching image header.")


def find_adb():
    dirs = [ROOT / "platform-tools", Path.home() / "AppData/Local/Android/Sdk/platform-tools",
            Path.home() / "Android/Sdk/platform-tools", Path.home() / "Library/Android/sdk/platform-tools"]
    dirs.extend(Path(os.environ[key]) / "platform-tools" for key in
                ("ANDROID_HOME", "ANDROID_SDK_ROOT") if os.environ.get(key))
    return tutor.executable("adb.exe" if os.name == "nt" else "adb", paths.env("ADB"),
                            dirs, "Install Google Android SDK Platform-Tools.")


def main(args):
    if len(args) > 1:
        raise tutor.Problem("Select exactly one photo.")
    source = (args[0] if args else "") or pick_photo()
    if not source:
        print("Cancelled. No file sent.")
        return
    path = Path(source).absolute()
    suffix = photo_type(path)
    selected = path.stat()
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) != selected.st_size or len(raw) > MAX_BYTES:
        raise tutor.Problem("The photo changed while reading. Select it again.")
    try:
        cleaned = {".jpg": photo_clean.jpeg, ".png": photo_clean.png, ".webp": photo_clean.webp}[suffix](raw)
    except ValueError:
        raise tutor.Problem("Unsupported or damaged image. Export a standard JPG, non-interlaced PNG "
                            "or still WebP up to 32 megapixels.") from None
    del raw
    print("Selected", path.name)
    print("A new copy will go to shared Downloads on your Quest 3.")
    print("The copy excludes EXIF, GPS tags, profiles and comments. Use Rotate in SolveAloud if needed.")
    print("Visible details remain. Other apps with access to Downloads may read the image.")
    if input("Copy this photo with metadata removed by USB? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Cancelled. No file sent.")
        return
    adb = find_adb()
    target = tutor.quest(adb)
    name = "SolveAloud-" + secrets.token_hex(12) + suffix
    # Check the selection again in case the original changed while waiting for consent.
    if path.stat() != selected or photo_type(path) != suffix:
        raise tutor.Problem("The selected file changed. Select it again.")
    try:
        with tempfile.TemporaryDirectory(prefix="solvealoud-") as private:
            copy = Path(private) / name
            with copy.open("xb") as stream:
                stream.write(cleaned)
            tutor.command(target + ["push", str(copy), "/sdcard/Download/" + name])
    except (tutor.Problem, OSError, subprocess.TimeoutExpired):
        raise tutor.Problem("Transfer interrupted. Check USB and look for a partial copy named "
                            + name + " in Quest Downloads.") from None
    print("Copied", name)
    print("On Quest, open SolveAloud > Add reading > Open file > Downloads and select that name.")
    print("Review the OCR and save your reading. Delete the photo from Downloads when finished.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except tutor.Problem as error:
        sys.exit(str(error))
    except (EOFError, KeyboardInterrupt):
        sys.exit("Interrupted. Check Quest Downloads if the transfer had started.")
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        sys.exit("Could not complete the copy. Check the photo, Platform-Tools and USB connection.")
