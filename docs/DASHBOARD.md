# Study dashboard

[Setup on Windows, Mac or Linux](PLATFORMS.md) · [Capture](CAPTURE.md) · [Glasses](GLASSES-PORT.md) · [Benchmarks](BENCHMARKS.md)

![Study overview with example data from a temporary vault](dashboard.png)

This screenshot uses illustrative data. A new vault starts empty. The dashboard runs on your computer in a browser. Keep the launcher open and the local link private.

## Choose your session

| Launcher | What it opens |
| --- | --- |
| Start-Dashboard | A local vault with offline scanning, passage search, summaries made of quotations, practice questions and speech. No model required. |
| Start-Desktop | The same dashboard with the local Qwen tutor. Use it without a headset. |
| Start-Qwen-on-Windows, Start-Qwen-on-Mac or Start-Qwen-on-Linux with `--dashboard` | The dashboard and a connected Quest 3 sharing the same tutor and archive. Disconnecting the headset ends this session. |

Fresh installations store the archive at `~/SolveAloud/readings.sqlite3` under the account that starts SolveAloud. If you are [upgrading from Lumen](PLATFORMS.md#upgrading-from-lumen), back up your private data first. SolveAloud can open the existing `~/Lumen` archive in place. Set the same absolute `SOLVEALOUD_HOME` for each launcher if you use another private folder. Earlier activity appears only if it was recorded.

## A first study session

1. Choose **New capture**. Import a document or a photo, take a still or paste your notes. Correct the text, especially math notation, and give it a title. Choose whether to keep the photo. Qwen receives text, so transcribe any important information that appears only in a diagram.
2. Open **Knowledge vault**. Search titles, tags, subjects, source types and recent summary previews. Filter by subject or source, or sort by title, page count or last update. Use **Organize** to change the title, subject or tags. Leave the subject blank for automatic classification. A renamed Quest title is a local alias.
3. Choose **Summarize**. In a tutor session this requests a synthesis across the reading. Long texts are sampled to fit. **Extract** pulls out quoted passages. Without Qwen, **Summarize** makes the extract directly. Click a page citation to compare it with the source. The model can cite the wrong page, so verify important claims.
4. Use the version selector to revisit earlier summaries. Up to 50 recent versions are shown. A changed source disables links from an older version. Rate usefulness from one to five stars. Use the speaker buttons to hear a page or answer. Choose a local voice under **Devices & audio**. If the browser offers on-device speech recognition and has the local language pack, use the microphone for a question. Otherwise, type or use your operating system’s dictation.
5. Choose **Practice**, think of your answer, then reveal it. Select **Got it** or **Missed it**. **Log score** accepts a separate quiz result. Avoid counting the same questions twice. Check **Study progress** to find subjects that need review.
6. For a paired adapter, review the inbound still or text and choose whether to save it. After getting an answer, **Send this answer to glasses** shares that answer only. End pairing with **Revoke access**.

## How to read the charts

| Measure | Interpretation |
| --- | --- |
| Readings updated | Each current reading is counted once, at its latest save, edit or sync. This is a view of the current archive, not a historical count of every edit. |
| Tutor responses | Completed recorded tutor turns, including generated summaries. Offline extracts, exact shortcuts and self-scored responses are excluded. |
| Summaries | Saved full-reading syntheses plus local extracts. The feedback chart uses rated Qwen summaries only. Stars are your judgment of usefulness. |
| Quiz accuracy | Total correct divided by total attempted on recorded practice items. The daily graph leaves gaps for days without scores. |
| Active days | Local calendar days with at least one recorded study event. Reading time and passive viewing are not measured. |
| Response time and length | Median completed tutor time includes any review. The output/source ratio compares the words in generated summaries with the full source length, even when the prompt used excerpts. A short summary can still be wrong. |
| Answer checks | Exact computations, formal checks and review flags come from the local harness. Model agreement alone is not verification. |
| Benchmarks | Published evaluations and comparable local model tests. See [how scores and trends work](BENCHMARKS.md). Reading and ratings do not train the model. |

Choose 7, 14, 30 or 90 days. Percentage changes compare the selected range with the preceding equal range. Quiz changes use percentage points. The subject ring, recent readings and latest summary cover the whole vault. Hover, tap, or focus a chart and use the arrow keys to inspect a day.

The dashboard checks for local changes while open. It avoids replacing an active reading, menu or form. Use the refresh button for new headset activity or benchmark reports. Study graphs use the newest 10,000 events. Removing a reading also removes its study history and can change past totals. The Quest stores its own images, cards and ratings separately. Only synced text and recorded tutor activity reach the computer from the Quest.

## Verify the installation

From the project root, use the same Python environment as your launcher. The first command runs the dashboard service tests. For the browser tests install Playwright, Chromium and reportlab in a development environment. The last command requires an existing verified model and llama.cpp, and uses a temporary vault.

```sh
python3 -m unittest discover -s tests -p "test_dashboard*.py"
python3 tests/capture_test.py
python3 tests/dashboard_test.py
python3 tests/live_tutor.py --dashboard
```

Set `CHROMIUM_EXECUTABLE` to an existing Chromium browser if needed. Simulated image and microphone tests cannot establish camera focus, microphone quality, device routing or performance on your specific glasses.
