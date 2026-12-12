# Lumen on your computer

Extract the whole project into a writable folder, or clone it with Git. Keep `Lumen-Quest.apk` and `SHA256SUMS.txt` in place. The desktop dashboard reads the offline English OCR and PDF tools packaged in the signed APK. You can use these tools without installing the headset app.

## Open your vault

Use Python 3.9 or newer with SQLite and a current browser. No pip packages, model or USB tools are required. Open a terminal in the project folder. On Windows use Command Prompt.

| Computer | Prepare and check the files | Start the offline dashboard |
| --- | --- | --- |
| Windows | `Setup-Desktop.cmd` | `Start-Dashboard.cmd` |
| macOS | `bash Setup-Mac.command` | `bash Start-Dashboard.command` |
| Linux | `bash Setup-Linux.sh` | `bash Start-Dashboard.sh` |

Setup checks the package checksum and restores desktop launcher permissions on Mac and Linux. Append `--check` for validation only. If Python is missing, install it from [python.org](https://www.python.org/downloads/) or your system package manager. Windows x64 setup can also restore its private runtime after you confirm. Mac users can open the `.command` files from Finder after setup. If your OS blocks an untrusted download, verify the source and use a trusted checkout.

Keep the terminal open while using the browser dashboard. To print a private URL instead of opening your browser, append `--no-open` to the launcher. Stop the server with Ctrl+C. Keep session links private. You can also run `python3 dashboard_server.py` directly.

## Add Qwen for local tutoring

Stop the offline dashboard before starting the tutor. These separate commands prepare the inference runtime and start desktop study with Qwen. They do not use Android Debug Bridge (ADB).

| Computer | Install the runtime once | Start the tutor |
| --- | --- | --- |
| Windows x64, Vulkan and CPU | `Setup-Desktop.cmd --tutor` | `Start-Desktop.cmd` |
| macOS, Apple Silicon or Intel | `bash Setup-Mac.command --tutor` | `bash Start-Desktop.command` |
| Linux x64 or ARM64, CPU | `bash Setup-Linux.sh --tutor` | `bash Start-Desktop.sh` |
| Linux x64 or ARM64, Vulkan with compatible drivers | `bash Setup-Linux.sh --vulkan` | `bash Start-Desktop.sh` |

- Setup verifies [llama.cpp build b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) downloads by SHA-256. Windows uses [Get-WindowsRuntime.ps1](../Get-WindowsRuntime.ps1) for embedded Python, NumPy and llama.cpp. It also needs the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). The Apple Silicon build includes Metal. Linux uses Ubuntu binaries. A distribution with a different C library or older system libraries may need a locally built server.
- Launching the tutor asks before downloading the [pinned Q4_K_M model](../model/README.md) from Hugging Face. Allow 40 GB of free disk space and extra memory beyond the 33.08 GiB weights. A machine with 64 GB of memory is a practical starting point. Speed depends on the hardware and drivers. Rerun to resume an interrupted transfer.
- To reuse a compatible installation, skip runtime setup and pass `--server "/path/to/llama-server"` or `--model "/path/to/model.gguf"` to the tutor launcher. The model checksum must match. Use `--backend cpu` to force CPU inference. The direct command is `python3 start_tutor.py --desktop`.
- To verify a local runtime offline, append `--tutor --check` to the setup command in the first table. Setup leaves existing runtime folders in place. To change the runtime, stop Lumen and move `llama.cpp` aside first. On Windows also move `python-embed` aside. Restore the old folders if the new installation fails.

## Connect a camera or headset

Use the dashboard capture controls for a camera exposed to your browser. The [glasses port](GLASSES-PORT.md) supports adapters that provide a still or transcript and receive a reply. Device access depends on the manufacturer's camera interface. For spoken replies from the sample adapter use a Windows system voice, macOS `say` or Linux `espeak-ng`.

For Quest 3 over USB, follow the [Developer Mode and authorization steps](../START-HERE.txt). Extract [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) beside the launcher or put `adb` on PATH. Connect one headset and approve debugging on your own computer. Install the runtime above first. Append `--dashboard` to the USB tutor command to use the dashboard alongside the headset.

| Platform | Install Quest app | Start USB tutor |
| --- | --- | --- |
| Windows | `Install-on-Windows.cmd` | `Start-Qwen-on-Windows.cmd` |
| macOS | `bash Install-on-Mac.command` | `bash Start-Qwen-on-Mac.command` |
| Linux | `bash Install-on-Linux.sh` | `bash Start-Qwen-on-Linux.sh` |

## Optional math checks

Windows users with embedded Python can run `Install-Math-Checks.cmd`. On macOS and Linux, set up [symbolic checks](VERIFICATION.md) in an isolated environment and run the launcher from that same terminal.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --only-binary=:all: --require-hashes -r scripts/math-requirements.txt
```

Activate the environment again in new terminals. If you already have Lean 4.36.0, set `LUMEN_LEAN` to its executable path for the [supported proof checks](../lean/README.md).

## Data and removal

The default vault is `Lumen/readings.sqlite3` under your home folder. Windows protects reading contents using your account. On macOS and Linux the local SQLite file is plaintext with restricted file permissions. Use disk encryption on shared devices and keep the vault outside public or synced folders. Stop Lumen before backing it up. To remove the portable installation, remove the application folder after saving any custom files. The default vault and model in your home folder remain in place.
