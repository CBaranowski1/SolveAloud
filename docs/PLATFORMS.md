# SolveAloud on your computer

Extract the whole project into a writable folder, or clone it with Git. Keep `SolveAloud-Quest.apk` and `SHA256SUMS.txt` in place. The desktop dashboard reads the offline English OCR and PDF tools packaged in the signed APK. You can use these tools without installing the headset app.

## Upgrading from Lumen

**Keep Lumen installed on Quest.** SolveAloud 1.2 is signed separately and installs alongside it as `study.solvealoud.quest`. Your existing library, discussions, cards and review schedules stay in Lumen. Uninstalling Lumen can erase them.

1. Stop the PC tutor and dashboard. Back up your private data folder, usually `~/Lumen` (`%USERPROFILE%\Lumen` on Windows). Use the same Windows account to open the protected vault.
2. Extract the [SolveAloud project](https://github.com/CBaranowski1/SolveAloud/archive/refs/heads/main.zip) and follow the desktop setup below. A new installation defaults to `~/SolveAloud`. SolveAloud detects a private local vault in `~/Lumen` and uses it in place. If both folders contain vaults, it prefers `~/SolveAloud` and leaves the other vault separate. Open the dashboard to check your readings before adding new ones.
3. To keep using Lumen on Quest, prepare the [tutor runtime](#add-qwen-for-local-tutoring), skip the Quest installer and run the [USB tutor](#connect-a-camera-or-headset). Pair Lumen using the new session code. Add `--dashboard` and open a reading to see its text on the computer.
4. To try SolveAloud on Quest, install the new app. To copy a reading, open **Library → Export text** in Lumen and save the file privately. The plain text includes the pages, saved discussion and flashcard questions and answers. In SolveAloud, choose **Add reading → Open file** and select the TXT file. This creates a new reading. Interactive cards, chat threads and progress stay in Lumen.

To select a vault explicitly, set `SOLVEALOUD_HOME` to the absolute folder containing `readings.sqlite3` for every launcher. To reuse a [model](../model/README.md) in a custom location, set `SOLVEALOUD_MODEL` to its full path. The old `LUMEN_*` settings still work. The new names take precedence over `LUMEN_HOME` and `LUMEN_MODEL` when both are set.

## Windows desktop launcher

Use [SolveAloud.bat](../SolveAloud.bat) on Windows x64. The file is an unsigned batch script. Inspect it before running. Leave Windows security protections enabled. It sets no startup task or permanent system policy. The initial app is fetched from an exact GitHub commit, checked against a SHA-256 manifest and stored in a versioned folder under `%LOCALAPPDATA%\SolveAloud`. The menu installs a private Python, NumPy and llama.cpp runtime on demand. The download scripts check each runtime archive before extraction. The launcher verifies the pinned project files whenever it opens. Later runtime files have separate checks.

Opening the launcher normally places a copy next to your Desktop files. If a copy already exists, the launcher leaves it alone. For an update, verify the new file first, then replace the old desktop launcher yourself. The BAT stays on its pinned version until you replace it. Keep using the same Windows account for your personal vault.

- Run `SolveAloud.bat --demo` to go straight to the temporary study session. Use only sample data there. For permanent notes choose **2** from the normal menu.
- After installing, run `SolveAloud.bat --check` from Command Prompt to verify the installed files, dashboard assets, model server executable and headset package without downloading anything or connecting to USB. This does not load the model.
- If verification fails, close the program and move the indicated app folder aside before retrying. To uninstall, remove the launcher and its versioned app folder. Keep your personal data, normally in `%USERPROFILE%\SolveAloud`, separate. Check any custom data or model location before removing files.

On other systems, run `python3 demo.py` from an extracted project for the same temporary dashboard. Stop it with Enter in the terminal.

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
- To verify a local runtime offline, append `--tutor --check` to the setup command in the first table. Setup leaves existing runtime folders in place. To change the runtime, stop SolveAloud and move `llama.cpp` aside first. On Windows also move `python-embed` aside. Restore the old folders if the new installation fails.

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

Activate the environment again in new terminals. If you already have Lean 4.36.0, set `SOLVEALOUD_LEAN` to its executable path for the [supported proof checks](../lean/README.md).

## Data and removal

On a fresh installation the vault is `~/SolveAloud/readings.sqlite3`. Windows protects reading contents using your account. On macOS and Linux the local SQLite file is plaintext with restricted file permissions. Use disk encryption on shared devices and keep the vault outside public or synced folders. Stop SolveAloud before backing it up. To remove the portable installation, remove the application folder after saving any custom files. The default vault and model in your home folder remain in place.
