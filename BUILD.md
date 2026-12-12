# Lumen 1.0

Lumen runs as a resizable Android panel on Quest 3. The PC runs llama.cpp and a Python reading service. Read START-HERE.txt for installation and STEM-TUNING.txt for the optional weight experiment.

## Components

- The headset source is in `app/src/main`. An Android activity hosts a local-only WebView, accepts file picker results, handles camera and audio, and sends authenticated JSON over the USB tunnel. The native app never loads remote pages. The reader runs PDF.js, Tesseract, KaTeX and a local extractive index. It saves documents in IndexedDB. The fallback speech adapter is in `speech-source`. Run `fetch_assets.py` to restore its upstream sources and the app assets.
- `start_tutor.py` validates the model digest, detects the headset, launches one inference process and connects the local ports with ADB reverse. `hardware.py` selects a device that the installed runtime actually advertises. With the 16-core Ryzen profile the target is 12 decode threads, 16 prompt threads, 16,384 tokens of context, a 2 GiB RAM prompt cache and 2 GiB GPU headroom. The backend can put layers on the CPU. These are starting values. Actual memory use and speed depend on drivers and the GPU.
- `harness.py` binds the authenticated USB-facing API to 127.0.0.1 port 18931. It stores accepted pages in SQLite, selects passages and streams answers from the private model server on 127.0.0.1 port 18932. It does not execute student or model code. The code is generated anew each session and is visible to the owner of the computer, including local process inspectors.
- The model URL is pinned to revision f0e908ccd78b6138c1282bf95c45c3750c72a148. The Q4_K_M file is 35,521,091,808 bytes. Its SHA-256 is e5af2a09952a692de0b534f4bbc9569f5a60efb4cf0928aa0d745f43c01081fa. To use an existing copy, set LUMEN_MODEL to the absolute filename or place it beside the launcher.
- For performance or testing, start the Windows launcher with `--backend cpu`, `--backend vulkan`, `--deep`, `--diagnose`, `--model PATH`, `--server PATH` or `--adb PATH`. Get-WindowsRuntime.ps1 prepares standalone Python and NumPy on Windows. Use a separate Python environment for optional development dependencies.

## Android build

Use Linux, Bash, JDK 17 or 21, zip, OpenSSL, Android SDK platform 35 and build-tools 35.0.0. Set ANDROID_HOME. Use Python 3.11 or newer to restore the pinned third-party assets. The build runs from the repository root.

```sh
python3 fetch_assets.py
bash build.sh
sha256sum build/Lumen-Quest.apk
```

To install your own build, save the bundled APK elsewhere and copy `build/Lumen-Quest.apk` into the project root beside the installer. The script uses aapt2, javac, D8, zipalign and apksigner. To use the Eclipse Java compiler instead of javac, set ECJ_JAR to the absolute path of ECJ 3.40.0. With no supplied keystore, the script generates a private local signing key and password under build. Keep these files private and back them up for future local builds. The original build key is excluded. A different signing key cannot update the same installed package in place. Export app data before changing signatures.

## Reproduce tests

Run `python3 fetch_assets.py` before testing the headset UI. Install Python Playwright, Pillow and ReportLab for the browser tests and use a current Node.js. A local Chromium binary can be specified using CHROMIUM_EXECUTABLE. The Android JSON test uses com.vaadin.external.google:android-json:0.0.20131108.vaadin1. The Android Java tests accept `--ecj` as an alternative to javac.

```sh
node --test tests/engine.test.js
python3 tests/scan_test.py
python3 tests/ingest_test.py
python3 tests/ui_test.py
python3 tests/camera_math.py
python3 tests/computer_smoke.py /path/to/android-json.jar
python3 -m unittest discover -s tests -p 'test*.py'
python3 speech-source/test_speech.py
```

Tests cover the desktop harness, launch logic, retrieval, transport, voice controls, reader state, OCR and image processing. Hardware-specific Android permissions, physical image quality, GPU speed and Windows execution require validation on the target PC and headset.
