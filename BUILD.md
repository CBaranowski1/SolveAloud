# SolveAloud 1.2

SolveAloud runs as a resizable Android panel on Quest 3. The PC runs llama.cpp and a Python reading service. Read START-HERE.txt for installation and STEM-TUNING.txt for the optional weight experiment.

## Components

- The headset source is in `app/src/main`. An Android activity hosts a local-only WebView, accepts file picker results, handles camera and audio, and sends authenticated JSON over the USB tunnel. The native app never loads remote pages. The reader runs PDF.js, Tesseract, KaTeX and a local extractive index. It saves documents in IndexedDB. The fallback speech adapter is in `speech-source`. Run `fetch_assets.py` to restore its upstream sources and the app assets.
- `start_tutor.py` validates the model digest, detects the headset, launches one inference process and connects the local ports with ADB reverse. `hardware.py` selects a device that the installed runtime actually advertises. With the 16-core Ryzen profile the target is 12 decode threads, 16 prompt threads, 16,384 tokens of context, a 2 GiB RAM prompt cache and 2 GiB GPU headroom. The backend can put layers on the CPU. These are starting values. Actual memory use and speed depend on drivers and the GPU.
- `harness.py` binds the authenticated USB-facing API to 127.0.0.1 port 18931. It stores accepted pages in SQLite, selects passages and streams answers from the private model server on 127.0.0.1 port 18932. It does not execute student or model code. The pairing code changes each session. The model gets a separate secret in its child process environment. A sufficiently privileged local process can still inspect it. See [security notes](SECURITY.md).
- The model URL is pinned to revision f0e908ccd78b6138c1282bf95c45c3750c72a148. The Q4_K_M file is 35,521,091,808 bytes. Its SHA-256 is e5af2a09952a692de0b534f4bbc9569f5a60efb4cf0928aa0d745f43c01081fa. To use an existing copy, set SOLVEALOUD_MODEL to the absolute filename or place it beside the launcher.
- For performance or testing, start the Windows launcher with `--backend cpu`, `--backend vulkan`, `--deep`, `--diagnose`, `--model PATH`, `--server PATH` or `--adb PATH`. Get-WindowsRuntime.ps1 prepares standalone Python and NumPy on Windows. Use a separate Python environment for optional development dependencies.

The [formula bank](math_reference.py), [answer planner](tutor_plan.py) and [context fitting](context_budget.py) work without an external API. The PC supplies the generation cap and sends a small metadata event before the text stream. The USB client removes reasoning fields and keeps any visible incomplete text when a length stop occurs.

The [answer review](answer_review.py) service buffers recognized math turns, sends SSE keepalives during generation and emits the result using the same signed client protocol. Install the optional Windows tools using [Get-MathRuntime.ps1](Get-MathRuntime.ps1) after restoring the runtime. Use the same script with `-CheckOnly` to check an installation without downloading. See [the checker guide](docs/VERIFICATION.md) for limits.

The bundled llama.cpp release loads [SolveAloud’s text chat template](model/solvealoud-chat.jinja) for both launchers and worked evaluations. It opens the reasoning block for a request with thinking enabled and closes it before generation for a direct answer. The [number-only diagnostic](stem/quick_compare.py) supplies that closed prefix explicitly to the native completion API. It never writes an approval.

## Android build

The Quest package is `study.solvealoud.quest`. The signed release installs alongside the original Lumen app. Keep Lumen installed to retain its data. See [Upgrading from Lumen](docs/PLATFORMS.md#upgrading-from-lumen) for transfer options.

Use Linux, Bash, JDK 17 or 21, zip, OpenSSL, Android SDK platform 35 and build-tools 35.0.0. Set ANDROID_HOME. Use Python 3.11 or newer to restore the pinned third-party assets. The build runs from the repository root.

```sh
python3 fetch_assets.py
bash build.sh
sha256sum build/SolveAloud-Quest.apk
```

The build script uses aapt2, javac, D8, zipalign and apksigner. To use the Eclipse Java compiler instead of javac, set ECJ_JAR to the absolute path of ECJ 3.40.0. With no supplied keystore, the script generates a private local signing key and password under build. Keep these files private and back them up for future local builds. The original build key is excluded. A different signing key cannot update the same installed package in place. Export app data before changing signatures.

### Install a build you signed

Keep the bundled release and its checksums together. `Setup-SolveAloud.cmd` verifies that specific APK and rejects a replacement. For a build you compiled yourself, verify its signature, check that the connected USB device is your authorized Quest, then install directly from the build folder. For example, on the build machine with Android Platform-Tools on your path, run the following from the repository root.

```sh
"$ANDROID_HOME/build-tools/35.0.0/apksigner" verify --print-certs build/SolveAloud-Quest.apk
adb devices
adb -d install -r build/SolveAloud-Quest.apk
```

If the signing certificate differs from the installed app, stop and check your signing key. Uninstalling an app can erase its local readings and cards. Once you have your build installed, connect the headset to the Windows PC, prepare the [runtime](Get-WindowsRuntime.ps1) and Platform-Tools as described in the [setup guide](README.md), and run `Start-Qwen-on-Windows.cmd` directly.

## Reproduce tests

Run `python3 fetch_assets.py` before testing the headset UI. Install Python Playwright, Pillow and ReportLab for the browser tests, SymPy 1.14.0 for symbolic tests and NumPy 2.3.5 for training tests and use a current Node.js. A local Chromium binary can be specified using CHROMIUM_EXECUTABLE. Set `SOLVEALOUD_LEAN` to an absolute path to the Lean 4.36.0 distribution binary on Linux for the live proof tests. The Android JSON test uses com.vaadin.external.google:android-json:0.0.20131108.vaadin1. The Android Java tests accept `--ecj` as an alternative to javac.

```sh
node --test tests/engine.test.js
python3 tests/scan_test.py
python3 tests/ingest_test.py
python3 tests/ui_test.py
python3 tests/cards_test.py
python3 tests/dataset_test.py
python3 tests/study_test.py
python3 tests/integration_test.py
python3 tests/capture_test.py
python3 tests/dashboard_test.py
python3 tests/check_math_key.py
python3 tests/check_stem_key.py
python3 tests/camera_math.py
python3 tests/computer_smoke.py /path/to/android-json.jar
python3 -m unittest discover -s tests -p 'test*.py'
python3 speech-source/test_speech.py
```

The [continuous checks](.github/workflows/checks.yml) restore pinned components, rebuild the Quest APK with a temporary key, compare every packaged reader asset, verify the supplied APK, run browser, Java and Python tests, and check the real Windows launcher runtime. The Windows installer tests substitute an inert ADB executable. The Windows vault tests use native DPAPI. [The separate companion workflow](.github/workflows/glasses.yml) builds a debug APK and runs its Android unit tests without publishing the SDK or the build.

### Windows launcher

On a Windows x64 machine with internet access run `python tests/windows_download.py`. It starts from the single batch file in a temporary folder, downloads the pinned release, opens an isolated demo, exercises the authenticated API, checks cached files and tries an altered menu. Only hosted Windows CI exercises the real Desktop copy.

A new BAT must refer to a previously published app commit, never to a moving branch. To refresh its pins, inspect that commit, verify its public ZIP against `git archive` and use its 40-character Git revision for `SA_REV`. For `SA_DIGEST`, sort all archive files by relative path in ordinal order. Remove the archive root directory from paths, keeping forward slashes. Each ASCII line contains the uppercase SHA-256 of the exact exported bytes, two spaces, the relative path and LF. Hash the concatenated lines with SHA-256. Verify the launcher on Windows before publishing.

### Integration tests

Run `python3 tests/live_tutor.py --http` with the pinned model and server to test a live dashboard question, second-pass review, record storage and deletion without a headset. The [live workflow](.github/workflows/tutor-live.yml) runs this test with a temporary model on a hosted CPU. A single response checks integration and cannot establish model accuracy.

`tests/integration_test.py` opens the actual reader in Chromium and talks to the PC bridge over HTTP. It checks SQLite sync, wrong credentials, tutor actions, formula notes, answer continuation, cards and deletion. It simulates the Android adapter and model output.

`python3 tests/live_tutor.py` uses the reader, temporary SQLite, PC service and a real local llama.cpp process, with a simulated Android adapter. Restore the assets first and install Playwright with Chromium in a development environment. Stop the regular tutor to free memory. The default requires the verified local Q4 file. Use `--server PATH` to select your local llama-server. An explicit `--test-model PATH` accepts a different trusted local GGUF for a development smoke test and prints a warning. It does not produce Qwen4 scores.

An independent Linux run with Qwen3-1.7B and llama.cpp b13171 imported two synthetic CSV rows, produced 4 m/s for 36 m in 9 s, cited page 1, streamed the response into the reader and removed the PC copy. See the [math report](docs/MATH-CHECK.md) for Qwen4. Hardware-specific permissions, physical image quality, device registration and real GPU performance remain open.
