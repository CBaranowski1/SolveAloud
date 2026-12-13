#!/usr/bin/env python3
"""Prepare SolveAloud's portable desktop tools. No model download or USB connection."""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
BUILD = "b13171"
BASE = f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}"
# Release sizes and SHA-256 digests. Verify the entire archive before opening it.
RELEASES = {
    "macos-arm64": (17281988, "2aabc6be47f7287c30c734c6af2118a765b8e1db17bde84af3a34c134561d84b"),
    "macos-x64": (12864698, "bae9cd399cb4d676a85c736edbc7c0ef4e186a5be615efd0b8d17bdaaff04b86"),
    "ubuntu-arm64": (19460825, "3e4742f96a224d3e28f5eddb9e35dbe69927e63f9abde50fd42231038c4e237d"),
    "ubuntu-x64": (23947989, "9dfd06783e12d2d03db426fa77497f380acea847b8b3ce1c24b9d6b11b401e9b"),
    "ubuntu-vulkan-arm64": (29674076, "ca976ee4314b0555021d4592864b46f0529731bb13defbcd88d3b035d03c139f"),
    "ubuntu-vulkan-x64": (36947787, "40233e459624654c2d05cc4e43df51c3072be4ac255e3d83e69380fe1a2708b0"),
}


def release_name(system, machine, vulkan):
    os_name = {"Linux": "ubuntu", "Darwin": "macos"}.get(system)
    arch = {"aarch64": "arm64", "x86_64": "x64", "amd64": "x64"}.get(machine.lower(), machine.lower())
    if vulkan and system != "Linux":
        raise ValueError("--vulkan is a Linux download option. Use --tutor on macOS or Windows.")
    name = "-".join(filter(None, [os_name, "vulkan" if vulkan else "", arch]))
    if name not in RELEASES:
        raise ValueError("No pinned server for this platform. Use a compatible local --server path.")
    return name


def download(name, path):
    size, expected = RELEASES[name]
    url = f"{BASE}/llama-{BUILD}-bin-{name}.tar.gz"
    print(f"Downloading {url} ({size / 1e6:.1f} MB)", flush=True)
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=90) as source, path.open("xb") as dest:
        if not source.geturl().startswith("https://"):
            raise ValueError("Insecure download redirect.")
        for block in iter(lambda: source.read(1024 * 1024), b""):
            if dest.tell() + len(block) > size:
                raise ValueError("Runtime exceeds expected size.")
            digest.update(block)
            dest.write(block)
    if path.stat().st_size != size or digest.hexdigest() != expected:
        raise ValueError("Unexpected size or SHA-256 for the runtime. No files installed.")


def unpack(path, folder):
    """Only allow flat files and links to another library in the same directory."""
    folder.mkdir()
    prefix = f"llama-{BUILD}"
    links = {}
    with tarfile.open(path, "r:gz") as archive:
        for entry in archive:
            if entry.isdir() and entry.name == prefix:
                continue
            match = re.fullmatch(re.escape(prefix) + r"/([a-zA-Z0-9][a-zA-Z0-9_.+-]*)", entry.name)
            if not match:
                raise ValueError("Unsafe path in runtime archive.")
            target = folder / match[1]
            if entry.issym() and re.fullmatch(r"lib[a-zA-Z0-9_.+-]+", entry.linkname):
                links[target] = entry.linkname
            elif entry.isfile():
                with archive.extractfile(entry) as source, target.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
                if entry.mode & 0o111:
                    target.chmod(0o755)
            else:
                raise ValueError("Unexpected runtime archive member.")
    for target, name in links.items():
        target.symlink_to(name)
    if any(not target.is_file() for target in links):
        raise ValueError("Broken library link in runtime archive.")


def inspect_runtime(folder, vulkan=False):
    import start_tutor
    server = folder / ("llama-server.exe" if os.name == "nt" else "llama-server")
    if folder.is_symlink() or server.is_symlink() or not server.is_file():
        raise ValueError(f"Missing or invalid {server}. See docs/PLATFORMS.md.")
    if vulkan and not (folder / "libggml-vulkan.so").is_file():
        raise ValueError("This runtime has no Vulkan backend. Move llama.cpp aside before reinstalling.")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("LLAMA_", "HF_TOKEN"))}
    try:
        start_tutor.inspect_server(str(server), env)
    except start_tutor.Problem as error:
        raise ValueError(f"Server compatibility check failed. {error}") from error


def install(name, target):
    if target.exists() or target.is_symlink():
        raise ValueError(f"Refusing to overwrite {target}.")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".solvealoud-runtime-") as stage:
        archive, folder = Path(stage) / "runtime.tar.gz", Path(stage) / "llama.cpp"
        download(name, archive)
        unpack(archive, folder)
        inspect_runtime(folder, "-vulkan-" in name)
        if target.exists() or target.is_symlink():
            raise ValueError(f"Destination appeared during installation. Keeping {target}.")
        folder.rename(target)


def check_dashboard():
    if sys.version_info < (3, 9):
        raise ValueError("Install Python 3.9 or newer.")
    import dashboard_server
    files = dashboard_server.assets()  # Same digest, allowlist and files as the real launch.
    for item in ("ocr/tesseract.min.js", "ocr/worker.min.js", "ocr/eng.traineddata.gz",
                 "ocr/tesseract-core-lstm.wasm.js", "pdf.min.mjs", "pdf.worker.min.mjs"):
        if not files.get("/vendor/" + item):
            raise ValueError(f"Missing {item} in the release package.")
    print(f"Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}, OCR and PDF assets ready.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify only, without downloads or changes")
    parser.add_argument("--tutor", action="store_true", help="Also install or verify the local inference runtime")
    parser.add_argument("--vulkan", action="store_true", help="Use the Linux Vulkan runtime (implies --tutor)")
    args = parser.parse_args()
    check_dashboard()
    system = platform.system()
    suffix = {"Darwin": ".command", "Windows": ".cmd"}.get(system, ".sh")
    server = ROOT / "llama.cpp"
    if args.vulkan and system != "Linux":
        parser.error("--vulkan is only for Linux")
    if args.tutor or args.vulkan:
        if args.check or server.exists() or server.is_symlink() or system == "Windows":
            inspect_runtime(server, args.vulkan)
        else:
            import hardware
            install(release_name(system, hardware.detect()["arch"], args.vulkan), server)
        print(f"Run Start-Desktop{suffix} for local tutoring. It will ask before downloading the 35.52 GB model.")
    if not args.check and system in ("Darwin", "Linux"):
        # Release ZIPs and copied folders can lose executable bits.
        for stem in ("Start-Dashboard", "Start-Desktop",
                     "Setup-Mac" if system == "Darwin" else "Setup-Linux"):
            script = ROOT / (stem + suffix)
            if script.is_file() and not script.is_symlink():
                script.chmod(script.stat().st_mode | 0o100)
    print(f"Run Start-Dashboard{suffix} for the offline vault. No headset required.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ImportError, subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile) as error:
        sys.exit(f"Setup failed. {error}")
