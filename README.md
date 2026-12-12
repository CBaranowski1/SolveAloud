# Lumen Technologies

A reading companion for Meta Quest 3. Scan a textbook page, correct the transcription and ask a question about a specific line. The headset handles the camera, reading interface and speech. A Windows PC runs Qwen4 locally and streams answers back over USB.

![Lumen showing an interactive Bayes’ theorem lesson with a worked example and reading controls](docs/reader.png)

## What you can do

- **Read and listen.** Open a PDF, image, Markdown file or pasted text. Use English OCR on a printed page, adjust its corners and contrast, then append it to a reading.
- **Study a whole reading.** Summarize across pages, request an explanation of a passage, translate it or turn it into a quiz. Longer readings use sampled excerpts. Check cited pages against the original.
- **Ask follow-up questions.** Type or tap the microphone. Try “Why is the answer 15.4% when the scanner catches 90% of defects?” in the included Bayes’ theorem lesson.
- **Work through STEM problems.** Ask for assumptions, a derivation, a counterexample or a code review. Check the results independently. OCR may drop exponents and minus signs.

## Get started on Windows x64

Use a Quest 3, a USB data cable, a 64-bit Windows computer and at least 40 GB free for the model. A 64 GB RAM desktop is a reasonable starting point. The launcher selects a supported GPU through Vulkan or falls back to the CPU. Actual speed depends on the graphics card, memory and drivers.

1. Clone or extract the whole project. Keep the included [signed APK](Lumen-Quest.apk) beside `Setup-Lumen.cmd`. You can also [build from source](BUILD.md) with your own signing key.
2. Review [Get-WindowsRuntime.ps1](Get-WindowsRuntime.ps1) and run the following in PowerShell from the project folder. It checks each download before unpacking Python, NumPy and llama.cpp.

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\Get-WindowsRuntime.ps1
   ```

3. Enable [Quest Developer Mode](https://developers.meta.com/vr/documentation/android-apps/enable-developer-mode/), connect the headset, and approve USB debugging on your own computer. Get [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) and extract the `platform-tools` folder into this directory.
4. Run `Setup-Lumen.cmd` and accept the model download when ready. To download ahead of time, use `Download-Model.cmd`. The pinned [Qwen4 Q4_K_M weights](model/README.md) are 35.52 GB and come directly from Hugging Face. The launcher verifies their SHA-256.
5. In Lumen, choose **Connect PC → Computer via USB**, enter the temporary 12-digit code and tap **Apply**. Keep the PC awake and connected. Press Enter in the server window to stop. Use `Start-Qwen-on-Windows.cmd` to reconnect later.

See [first launch and troubleshooting](START-HERE.txt) for permissions, voice packs, alternative launchers and recovery.

## How the pieces fit

| Component | Responsibility |
| --- | --- |
| [Quest app](app/src/main) | Camera2 page capture, sharp-frame selection, cropping, local OCR, reading library, speech and USB client |
| [PC launcher](start_tutor.py) and [hardware detection](hardware.py) | Verify weights, select compute resources, start llama.cpp and set up the ADB USB tunnel |
| [Study service](harness.py) | Store reading text in SQLite, select source passages, guide the tutor and stream responses |
| [Model manifest](model/manifest.json) | Exact model revision, file size, checksums and download location |
| [STEM training](STEM-TUNING.txt) | Optional adapter training with 385 worked examples and evaluation on 45 separate questions |
| [Build and tests](BUILD.md) | Restore pinned dependencies, build the Android app and run the test suite |

## Privacy and limitations

The camera is active during scanning. The microphone is used one question at a time. The app runs in its own panel and cannot read other apps. It sends the recognized text and recent conversation to the paired PC. Windows saves book titles and page text in an unencrypted `%USERPROFILE%\Lumen\readings.sqlite3` file. Deleting a book while disconnected leaves its PC copy in place.

Both PC services listen on loopback. Pair only on trusted hardware. A user with access to local processes can see the session key. Downloads require internet access. Reading and inference run locally once the dependencies are installed. Keep signing keys, session codes, books, training outputs and diagnostics private.

This is an experimental build. Tests cover software behavior and simulated headset communication. Physical Quest camera quality, Windows driver compatibility, full-model throughput and any accuracy gain from training still need hardware validation.

## License

Lumen is distributed under [GPL version 3](LICENSE). Third-party dependencies and the separately downloaded model retain their own terms. See [notices](NOTICES.txt) and [speech sources](speech-source/README.md).
