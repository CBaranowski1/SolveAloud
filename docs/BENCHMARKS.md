# Reading SolveAloud’s benchmark dashboard

These scores measure the tutor on fixed questions. Your reading, practice and recall history are separate. A higher benchmark score alone cannot tell you whether you learned more, whether the model was retrained or whether a proof is valid.

Training diagnostics in `stem/fit-report.json` measure how well the model predicts the next token when given the preceding correct text. They stay out of question scores and trends. See the [training study](STEM-RESULTS.md#full-verified-training-track) for those results.

## Published results

| Test | Result | What was measured |
| --- | --- | --- |
| [Worked math](RERUN.md#worked) | 21/32 | All 32 answered, including two recoveries. Four correct numbers came with clear errors in the steps. |
| [Direct math](RERUN.md#numeric) | 4/32 | The same problems, restricted to a single integer without formula notes. |
| [STEM repeat](RERUN.md#stem) | 38/45 | All 45 answered. The baseline score repeated, but some individual answers changed. |
| [Proof review](RERUN.md#graduate) | 2 full, 4 partial, 2 incorrect | The previously missing generalized eigenvector proof earned full credit. All eight answers were readable. |
| [Paired STEM](STEM-RESULTS.md) | Original 38/45, adapter 39/45 | Two gains and one regression with constrained numeric output. The original remains the default. |
| [Graduate mathematics](https://github.com/CBaranowski1/SolveAloud/blob/87dbd50179ff4ea82a80eb11c3c101576de91a2d/docs/GRADUATE-RESULTS.md) | 3 full, 4 partial, 1 ungradeable | Two full-credit university solutions and one modified problem. This small rubric review cannot establish a course ceiling. |
| [Adaptive retry](MATH-CHECK.md#retry-with-adaptive-budgets) | 2/2 | Two selected questions. Budget, prompting and parallelism changed together. |
| [Short math screen](MATH-CHECK.md#first-run-with-short-answers) | 3 matches, 21 cut off, 8 unfinished | Only 24 of 32 requests returned a result. Treat this as an interrupted run. |

The dashboard checks the bundled [rerun](rerun-results.json), [math](math-results.json) and [STEM](paired-numeric.json) records against pinned file digests. The earlier eight graduate grades and elapsed times come from the pinned [validation report](https://github.com/CBaranowski1/SolveAloud/blob/87dbd50179ff4ea82a80eb11c3c101576de91a2d/docs/graduate-results.json). Opening the dashboard needs no network connection. Published measurements used hosted CPU runners. The median is per request, including waits and any recorded failures. Paired elapsed time covers both passes and startup. Neither figure measures time to first spoken audio on your device.

## Run a local check

[Prepare the model and runtime](PLATFORMS.md) first. Stop the tutor so the test can use its inference port. Run the following from the project folder. A full evaluation can take hours. No headset is required.

| Check | Windows with embedded Python | Linux or macOS |
| --- | --- | --- |
| Retry two adaptive questions | `Test-Math.cmd --items 3 7` | `python3 stem/math_check.py --items 3 7` |
| All 32 adaptive questions | `Test-Math.cmd` | `python3 stem/math_check.py` |
| Resume the default 32-question check | `Test-Math.cmd --resume` | `python3 stem/math_check.py --resume` |
| Compare a [trained adapter](../STEM-TUNING.txt) with the original | `Compare-STEM.cmd` | `python3 stem/evaluate.py --adapter /path/to/reader-head.gguf` |

**Answered** counts scorable submissions, including incorrect ones. **First try correct** counts correct submissions before recovery. **Retried** counts distinct questions with a second or later attempt. Missing IDs remain visible and incomplete runs stay out of trend lines. The [resume instructions](MATH-CHECK.md#finish-an-interrupted-test) cover custom options and older reports.

For the math screen you can select `--direct` for integer-only JSON or `--tokens 192` for short explanations. Only the final number earns credit. The local paired comparison permits brief calculations and checks a final numeric line. Its prompt differs from the published constrained test. Only the comparison program can issue an adapter approval.

## Local history and privacy

The dashboard reads `math-report.json` and `stem/report.json` in the [vault folder](PLATFORMS.md#upgrading-from-lumen), usually `~/SolveAloud` or `~/Lumen`. Set `SOLVEALOUD_HOME` to the same absolute folder for both commands and the dashboard to choose where they read and write reports, history and the comparison approval. Model and trained-adapter lookup paths stay unchanged. Custom math output paths are excluded. Raw reports may include complete replies. Keep the whole data folder private.

On completion, each default-output check records a compact score even with the dashboard closed. Opening the benchmarks also imports current reports from older runs. Scores are recomputed from the saved answers and the local question keys. Missing files are normal. Invalid, oversized or inconsistent reports are skipped with a warning. These consistency checks cannot authenticate user-edited files or prove which hardware ran a test.

- A trend requires at least two distinct completed reports. Reopening or copying the same result adds no point. Interrupted tests show their coverage separately.
- Comparisons use the recorded model, questions, format, backend and settings. Math runs must also match the selected items, parallelism, token limits and recorded topic routing. Paired runs must use the same adapter, prompt and template digests. The original and candidate have separate series. A short code distinguishes otherwise similar settings.
- The change in percentage points compares the first and latest retained scores. File modification times supply the dates. Runner versions, drivers and some prompt changes may be absent from older reports. Repeated tests on familiar questions are weak evidence of improvement on new work.

The local file `benchmark-history-v1.json` holds up to 96 observations, including score counts, times, setting labels and hashes. It contains no questions, model replies or study material. A paired run uses two observations. To reset history, close SolveAloud and move that file and the two reports to a private backup. Leaving the current reports in place imports them again. Moving the paired report also invalidates its launch approval until a successful new comparison.
