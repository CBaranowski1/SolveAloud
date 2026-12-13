#!/usr/bin/env python3
"""From the repository root, run python3 fetch_assets.py before bash build.sh.

Fetch pinned, hash-checked dependencies. No npm install hooks run. The speech
build executes the verified esbuild 0.28.2 binary on Linux x64 or arm64.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tarfile
import tempfile
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
ASSETS = Path("app/src/main/assets")
VENDOR = ASSETS / "vendor"
SPEECH = Path("speech-source")
# Source tarball SHA-256 values cross-checked with npm's SHA-512 integrity values.
PACKAGES = {
    "@fontsource-variable/manrope": ("5.3.2", "ac5d3ea9c8582675d8602ff259dc367e8845b1ff5a6b9126bde764b78e9c3780"),
    "@fontsource/source-serif-4": ("5.3.2", "78a93c15ee0ba92457f5364e04cc5caa2428d258268337135af0b1f6116c7e39"),
    "@tesseract.js-data/eng": ("1.0.0", "c9bddf2e2f0a214ac7918f3f4a3caf45e09ce8674fe26662ae7787ac8927f7bb"),
    "katex": ("0.16.22", "e9e0d167db3175481cbadaff38e8d90b130f6a3ddb451a47e43c577fd511f365"),
    "lucide-static": ("1.91.0", "98e0b4bf2995f4fcf356442c6dc6e66980c4d5d45f71a2635d01be1a0b327b5d"),
    "mespeak": ("2.0.2", "e7bf9285dd555ba921e975e944f451a0c2cde82f6f8b6072d5a162b0daa93a53"),
    "pdfjs-dist": ("4.10.38", "1011b38553532d7078c59f26b15a471f8dae00f101b60e2add9b8511737a1ce0"),
    "tesseract.js": ("6.0.1", "4a208f2560a527ea9fc339ba2fdf125c13bca6638c194a149379601a1418d0ed"),
    "tesseract.js-core": ("6.1.2", "1b5863e7d912de9fc639222a38ede7876b2344565f8ad8d9527b242b0d793e24"),
    "@esbuild/linux-x64": ("0.28.2", "9573bb2233aab0f9ea7647d5cca9726113cc1768de61d66b17267f4db84488f6"),
    "@esbuild/linux-arm64": ("0.28.2", "a96dbfa41d3ef5dbd1ef22b1c10d5187be9267e86093a870f06402a7ec931596"),
}
EXTRAS = {
    "apache": ("https://www.apache.org/licenses/LICENSE-2.0.txt",
               "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "llama": ("https://raw.githubusercontent.com/ggml-org/llama.cpp/b13171/LICENSE",
              "94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d"),
    # The original archive has directory prefix speak.js-master. The fallback
    # has an identical source tree with the commit ID in its directory prefix.
    "speak": ("https://codeload.github.com/kripken/speak.js/tar.gz/refs/heads/master",
              "1b63b6ad84dec8bfed55bdd44f1f5b8652d8a2ce80a9f4cdba710773390bc358"),
    "speak-pin": ("https://codeload.github.com/kripken/speak.js/tar.gz/9c6f642f7d78bab51d16b2e8b79cdf205643ec35",
                  "af30b74e164bdcaef792185ae1bfbe533c9c7a5226643cda5ed37cee7bd0eed5"),
}
ICONS = """arrow-up send-horizontal chevron-left chevron-right book-open book-open-text
settings-2 sliders-horizontal mic mic-off plus camera scan-line library-big file-text images
audio-lines book-marked circle-help volume-2 volume-x square x trash-2 check menu text-select
search message-circle pen-line type refresh-cw download file-up clipboard-paste rotate-cw expand
shrink folder-open arrow-down paperclip rotate-ccw circle-stop notebook-text highlighter
list-collapse sparkles brain-circuit copy""".split()


def fetch(name):
    if name in EXTRAS:
        url, digest = EXTRAS[name]
    else:
        version, digest = PACKAGES[name]
        filename = name.split("/")[-1] + "-" + version + ".tgz"
        url = f"https://registry.npmjs.org/{name}/-/{filename}"
    print("Fetching", name, flush=True)
    for attempt in range(3):
        try:
            with urlopen(url, timeout=90) as response:
                data = response.read(32 * 1024 * 1024)
            break
        except OSError:
            if attempt == 2:
                if name == "speak":
                    return fetch("speak-pin")
                raise
            time.sleep(2 ** attempt)
    if hashlib.sha256(data).hexdigest() != digest:
        if name == "speak":
            return fetch("speak-pin")
        raise ValueError(f"SHA-256 mismatch for {url}")
    return data


def npm_files(archive):
    # Only copy regular file contents. Never extract arbitrary tar paths.
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        return {m.name[8:]: tar.extractfile(m).read() for m in tar
                if m.isfile() and m.name.startswith("package/")}


def build(stage, downloads, binary):
    files = {}

    def copy(package, patterns, target):
        for pattern in patterns.split():
            for src, data in package.items():
                if Path(src).match(pattern):
                    files[target / Path(src).name] = data

    for name in PACKAGES:
        if name.startswith("@esbuild/"):
            continue
        package = npm_files(downloads[name])
        short = name.split("/")[-1]
        if name == "mespeak":
            for path in ("README.md", "package.json", "src/ESpeak.js", "src/index.js",
                         "src/mespeak_config.json", "voices/en/en-us.json"):
                files[SPEECH / "mespeak" / path] = package[path]
            continue
        if short == "eng":
            files[VENDOR / "ocr/eng.traineddata.gz"] = package["4.0.0_best_int/eng.traineddata.gz"]
            continue
        license_file = "LICENSE.md" if name == "tesseract.js" else "LICENSE"
        files[VENDOR / "notices" / (short + ".txt")] = package[license_file]
        if short == "manrope":
            copy(package, "files/manrope-latin-wght-normal.woff2", VENDOR / "fonts")
        elif short == "source-serif-4":
            copy(package, "files/source-serif-4-latin-[46]00-normal.woff2", VENDOR / "fonts")
        elif name == "pdfjs-dist":
            copy(package, "legacy/build/pdf.min.mjs legacy/build/pdf.worker.min.mjs", VENDOR)
            copy(package, "standard_fonts/*", VENDOR / "standard_fonts")
        elif name == "katex":
            copy(package, "dist/katex.min.js dist/katex.min.css", VENDOR)
            copy(package, "dist/fonts/*.woff2", VENDOR / "fonts")
        elif name == "tesseract.js":
            copy(package, "dist/tesseract.min.js* dist/worker.min.js*", VENDOR / "ocr")
            for key in list(files):
                if key.suffix == ".map":
                    del files[key]
        elif name == "tesseract.js-core":
            copy(package, "tesseract-core-lstm.wasm.js tesseract-core-simd-lstm.wasm.js", VENDOR / "ocr")
        elif name == "lucide-static":
            icons = {}
            for icon in ICONS:
                svg = package[f"icons/{icon}.svg"].decode()
                icons[icon] = re.search(r"<svg[^>]*>(.*?)</svg>", svg, re.S)[1].strip()
            files[VENDOR / "icons.js"] = ("const icons=" + json.dumps(icons) + ";").encode()
    for name in ("apache", "llama"):
        files[VENDOR / "notices" / (name + ".txt")] = downloads[name]
    # Check names and content against the original 66 bundled inputs.
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda p: p.as_posix()):
        digest.update(path.as_posix().encode() + b"\0" + hashlib.sha256(files[path]).digest())
    if digest.hexdigest() != "05794957f18946ee49eecca7e5c4755109b657631b0a467e7423afbe5023f002":
        raise ValueError("The vendored files differ from the release")

    files[SPEECH / "speak-js-1.45.04-source.tar.gz"] = downloads["speak"]
    for path, contents in files.items():
        (stage / path).parent.mkdir(exist_ok=True, parents=True)
        (stage / path).write_bytes(contents)
    builder = stage / "esbuild"
    builder.write_bytes(npm_files(downloads[binary])["bin/esbuild"])
    builder.chmod(0o700)
    for name in ("build.sh", "fallback-entry.js"):
        (stage / SPEECH / name).write_bytes((ROOT / SPEECH / name).read_bytes())
    subprocess.run(["sh", "build.sh"], cwd=stage / SPEECH, check=True,
                   env=dict(os.environ, ESBUILD=str(builder)))
    for path in [*files, ASSETS / "fallback.js"]:
        (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
        (stage / path).replace(ROOT / path)


def main():
    arch = {"x86_64": "x64", "aarch64": "arm64"}.get(platform.machine())
    if platform.system() != "Linux" or not arch:
        raise SystemExit("Run in Linux or WSL, x64 or arm64.")
    binary = "@esbuild/linux-" + arch
    packages = [name for name in PACKAGES if not name.startswith("@esbuild/")]
    names = packages + [binary, "apache", "llama", "speak"]
    with ThreadPoolExecutor(5) as pool:
        downloads = dict(zip(names, pool.map(fetch, names)))
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".solvealoud-assets-") as temp:
        build(Path(temp), downloads, binary)
    print("App dependencies verified and speech bundle built.")


if __name__ == "__main__":
    main()
