# SolveAloud

A free study companion for Windows, macOS, Linux and Meta Quest 3. Scan a page, check the transcription, listen to the text and practice what you read. Add a local Qwen4 tutor for explanations, translation and summaries across a reading. Use the desktop on its own, with a Quest over USB, or with a compatible camera and audio glasses.

[Desktop guide](docs/DASHBOARD.md) · [Setup options](docs/PLATFORMS.md) · [Camera and imports](docs/CAPTURE.md) · [Glasses adapter](docs/GLASSES-PORT.md) · [Benchmark dashboard](docs/BENCHMARKS.md)

![SolveAloud study overview showing illustrative activity and example readings](docs/dashboard.png)

*Example vault for the screenshot. Your own dashboard starts with your saved material.*

## Try it on Windows

[Download SolveAloud.bat](https://github.com/CBaranowski1/SolveAloud/raw/refs/heads/main/SolveAloud.bat) · [Review the launcher](SolveAloud.bat)

Open the BAT on a Windows x64 PC. It verifies the app, copies itself to your Desktop if the name is free, and opens a menu. Allow 400 MB for the app and private runtime. First use needs internet. Keep the console open.

- **1** opens a temporary demo with five sample lessons and practice charts. Open **Work along a curved path**, follow a citation and try **Practice**. Press Enter in the console to discard demo changes.
- **2** opens your personal vault. Use **New capture** to import your own material.
- **3** starts the local Qwen tutor. You’ll be asked before the separate 35.52 GB download. Allow 40 GB free.
- **4** installs the Quest app after confirmation. **5** checks this PC. **6** installs optional math tools. **7** reconnects a paired Quest and opens the dashboard.

The [Windows guide](docs/PLATFORMS.md#windows-desktop-launcher) covers updates, checks and removal. The source setup below also works without the BAT.

## Start on your computer

Download and extract the [entire project](https://github.com/CBaranowski1/SolveAloud/archive/refs/heads/main.zip). Keep the signed APK in the folder. The desktop uses its verified OCR, PDF and speech assets even without a headset. Run the commands in the project folder with Python 3.9 or later.

| System | Prepare the offline dashboard | Launch |
| --- | --- | --- |
| Windows | `Setup-Desktop.cmd` | `Start-Dashboard.cmd` |
| macOS | `bash Setup-Mac.command` | `bash Start-Dashboard.command` |
| Linux | `bash Setup-Linux.sh` | `bash Start-Dashboard.sh` |

**For local Qwen tutoring**, add `--tutor` to the setup command and launch `Start-Desktop` with the same extension. On Linux use `--vulkan` for compatible AMD GPUs. The first launch asks before fetching the separate 35.52 GB model. Follow the [platform guide](docs/PLATFORMS.md) for installation, existing models and the optional math tools.

**Upgrading from Lumen?** Keep Lumen installed on Quest. SolveAloud 1.2 installs alongside it with a separate library. You can keep using Lumen with the new PC tutor. The [upgrade guide](docs/PLATFORMS.md#upgrading-from-lumen) covers backups and how to copy a reading.

**Already using Quest over USB?** Add `--dashboard` to the USB launcher, for example `Start-Qwen-on-Windows.cmd --dashboard`. Open a reading on Quest to sync it. Keep the launcher open and the session link private.

**Other glasses** can use an exposed webcam, image export or an approved vendor SDK connected to the [reference adapter](examples/glasses_client.py). Select the glasses in system sound settings. Bluetooth audio alone does not provide camera access.

## Quest 3 reader

[Study tools](docs/STUDY.md) · [Answer checks](docs/VERIFICATION.md) · [Math test results](docs/MATH-CHECK.md) · [Adapter comparison](docs/STEM-RESULTS.md) · [Project announcement](docs/POST.md) · [Security](SECURITY.md)

![SolveAloud showing an interactive Bayes’ theorem lesson with a worked example and reading controls](docs/reader.png)

## What you can do

- **Read and listen.** Open PDFs, images, TXT, Markdown, CSV or TSV files, or paste text. Use English OCR on a printed page, adjust its corners and contrast, then append it to a reading.
- **Study a whole reading.** Summarize across pages, request an explanation of a passage, translate it or turn it into a quiz. Longer readings use sampled excerpts. Check cited pages against the original.
- **Ask follow-up questions.** Type or tap the microphone. Try “Why is the answer 15.4% when the scanner catches 90% of defects?” in the included Bayes’ theorem lesson.
- **Work through STEM problems.** Ask for assumptions, a derivation, a counterexample or a code review. Check the results independently. OCR may drop exponents and minus signs.
- **Check a math result.** With the optional tools installed, SymPy checks supported calculations and Lean 4 checks certain statements about integers and finite sums. Try “Answer only: Solve x^2-5*x+6=0” to get a local result without a model call. See [which checks apply](docs/VERIFICATION.md).
- **Get a quick calculation.** Ask “What is 18 divided by 24?” The reader reduces it to 3/4 and shows how to check it without waiting for the PC. Ask a follow-up for a fuller explanation.
- **Personalize a lesson.** Choose a 10-, 20- or 30-minute study plan. Set a level and style or have the tutor adapt to your ratings. Generate, edit and listen to flashcards with spaced review.
- **Inspect the formulas.** For a math question, the PC can add relevant formulas, assumptions and definitions from 85 local reference entries. Expand the topic above the reply to see what was selected. Answer budgets range from 768 to 8,192 tokens inside a 16,384-token context window. Choose **Continue answer** to resume a cut-off solution.
- **Try compatible Meta smart glasses.** The optional [Android phone companion](glasses/README.md) can request one still image for review and export. Transfer the selected file to Windows and use `Send-Photo-to-Quest.cmd`. This developer workflow requires manual transfer and still needs a physical-device test.

## Set up Quest USB on Windows x64

Use a Quest 3, a USB data cable, a 64-bit Windows computer and 40 GB free for the model and runtime, plus 6 GB for the optional math tools. A 64 GB RAM desktop is a reasonable starting point. The launcher selects a supported GPU through Vulkan or falls back to the CPU. Actual speed depends on the graphics card, memory and drivers.

1. Clone or extract the whole project. Keep the included [signed APK](SolveAloud-Quest.apk) beside `Setup-SolveAloud.cmd`. You can also [build from source](BUILD.md) with your own signing key.
2. Review [Get-WindowsRuntime.ps1](Get-WindowsRuntime.ps1). First setup offers to restore Python, NumPy and llama.cpp in the project folder and checks each download. If Windows blocks a downloaded script, inspect the files and use a trusted Git clone. Keep your system execution policy in place.
3. Enable [Quest Developer Mode](https://developers.meta.com/vr/documentation/android-apps/enable-developer-mode/), connect the headset, and approve USB debugging on your own computer. Get [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) and extract the `platform-tools` folder into this directory.
4. Run `Setup-SolveAloud.cmd` and approve the runtime and model downloads when ready. At the math prompt choose **A** for SymPy and Lean, **S** for SymPy alone, or **N** to skip. To download ahead of time, use `Download-Model.cmd`. The pinned [Qwen4 Q4_K_M weights](model/README.md) are 35.52 GB and come directly from Hugging Face. The launcher verifies their SHA-256.
5. In SolveAloud, choose **Connect PC → Computer via USB**, enter the temporary 12-digit code and tap **Apply**. Keep the PC awake and connected. Press Enter in the server window to stop. Use `Start-Qwen-on-Windows.cmd` to reconnect later.

For a quick test, open the sample Bayes lesson, choose **More → My study plan** and select **Adapt to ratings**. Then ask “Why does a positive test still mean only a 15.4% chance of a defect?” Mark the reply **Still stuck** and ask for another example. Choose **More → Flashcards** to practice offline.

To test math on your PC, stop the tutor, then run [Test-Math.cmd](Test-Math.cmd). It works without a headset. If interrupted, run `Test-Math.cmd --resume` with the same settings. The [math guide](docs/MATH-CHECK.md) explains the score and how to run a shorter check.

See [first launch and troubleshooting](START-HERE.txt) for permissions, voice packs, alternative launchers and recovery.

## Check a solution

[Latest model results and reviewed answers](docs/RERUN.md) · [Recorded model responses](docs/rerun-results.json)

Qwen returned answers to all 85 distinct problems in the rerun. It got 21 of 32 worked math results and 38 of 45 shorter STEM questions right. Four correct math results came with errors in the steps. Of eight graduate responses, two earned full credit, four partial credit and two were incorrect. The [tests](docs/BENCHMARKS.md) used shared CPU runners. They measure the model separately from the tutor’s local verification tools.

The tutor retries an unfinished STEM answer once when needed. The dashboard separates how many questions received answers from how many were correct. A wrong number stays on the record. Look up a problem by ID in the [32 math solutions](docs/MATH-SOLUTIONS.md), [45 STEM solutions](docs/STEM-SOLUTIONS.md) or [eight graduate proofs](docs/GRADUATE-SOLUTIONS.md). These references are independent of the model’s scores.

## How the pieces fit

| Component | Responsibility |
| --- | --- |
| [Quest app](app/src/main) | Camera2 page capture, sharp-frame selection, cropping, local OCR, reading library, speech and USB client |
| [PC launcher](start_tutor.py) and [hardware detection](hardware.py) | Verify weights, select compute resources, start llama.cpp and set up the ADB USB tunnel |
| [Study service](harness.py) | Store reading text in SQLite, select source passages, guide the tutor and stream responses |
| [Answer review](answer_review.py) | Check the final result before display or request a clearly labeled second opinion from the same local model |
| [Math planning](tutor_plan.py) and [reference bank](math_reference.py) | Estimate problem difficulty, supply applicable formulas and [fit the prompt](context_budget.py) to the available context |
| [Glasses companion](glasses/) | Optional single-photo capture and export through a paired Android phone |
| [Model manifest](model/manifest.json) | Exact model revision, file size, checksums and download location |
| [STEM training](STEM-TUNING.txt) | Optional training from 457 examples, including a verified math track of 72, with 45 separate evaluation questions |
| [Build and tests](BUILD.md) | Restore pinned dependencies, build the Android app and run the test suite |

## Privacy and limitations

The Quest camera operates during scans. Voice questions use one microphone turn at a time. SolveAloud cannot read other apps. When paired, the headset sends recognized text, the reading title, recent discussion and questions to the PC. The PC retrieves passages by page and keyword. It does not need a separate vector database.

On Windows, fresh installations store the vault at `%USERPROFILE%\SolveAloud\readings.sqlite3`. The launcher protects titles and text with Windows user-scoped DPAPI and migrates older plaintext fields on first use. IDs, timestamps, handset and headset copies, exports and older backups have separate privacy considerations. Stay connected when deleting a reading and look for the PC receipt. Read the [security notes](SECURITY.md) before using personal material.

The signed Quest build and Android companion have software tests. Real camera quality, Meta registration, USB behavior, speech support and speed on your GPU need hardware testing. [The math report](docs/MATH-CHECK.md) separates topic recognition, numerical answers and incomplete responses. Training is optional. The default model uses the original publisher weights.

## License

SolveAloud is distributed under [GPL version 3](LICENSE). Third-party dependencies and the separately downloaded model retain their own terms. See [notices](NOTICES.txt) and [speech sources](speech-source/README.md).
