# Qwen4 math checks

**[Full rerun and problem-by-problem review](RERUN.md)**. The model finished all 32 worked questions and got 21 final numbers right. Four of those explanations contained clear errors. The same questions with integer-only output scored 4/32. The separate STEM test scored 38/45, and all eight graduate answers received a review. Use the earlier runs below to understand why the test changed.

SolveAloud uses the [Q4_K_M model](../model/README.md). The tests below used the unmodified, SHA-256 verified weights with llama.cpp b13171 on temporary Ubuntu CPU runners on December 12, 2026. They used synthetic questions and no personal readings.

**These tests do not establish a highest reliable course or a half-second response time.** The [32 original questions](../stem/math_levels.json) have exact integer answers, four per subject. [An independent calculation](../tests/check_math_key.py) checked the key. The scorer requires a completed response with a final line in the requested format. It grades the final integer only. It does not assess explanations, teaching quality or proof validity.

These historical results predate the new [answer checks](VERIFICATION.md) and graduate formula entries. The [eight graduate responses](https://github.com/CBaranowski1/SolveAloud/blob/87dbd50179ff4ea82a80eb11c3c101576de91a2d/docs/GRADUATE-RESULTS.md) are a separate benchmark. The numerical screen in Test-Math.cmd tests the model and its prompt directly. It bypasses the PC display checks so that a local solver cannot silently improve the model's score.

## Finish an interrupted test

From the project folder, repeat the original command with `--resume`. If you tested all 32 questions with defaults, use `Test-Math.cmd --resume` on Windows or `python3 stem/math_check.py --resume` on Linux and macOS. Repeat any original options, such as `--items 3 7`, `--parallel 2` or `--output`. Starting without `--resume` replaces the selected report after the new server is ready.

The current runner saves a checkpoint after each attempt. It prioritizes untouched problems, then gives each unanswered question one fresh attempt. It never retries a submitted integer based on its score. A response that stops midstream, reaches its cap or lacks a usable final answer stays unresolved. The report records first-attempt accuracy, final accuracy, attempt history and remaining IDs. Exit status 2 means unresolved items remain. An explicit resume gives those items another chance.

The model, question order, settings, backend, runtime and runner must match the saved version. If the checkpoint is old, damaged or incompatible, keep it and start a new run with a different output file. Use the [worked solutions](MATH-SOLUTIONS.md) to check any ID, even without the model. The [STEM](STEM-SOLUTIONS.md) and [graduate](GRADUATE-SOLUTIONS.md) sets have their own guides.

## Retry with adaptive budgets

**Both previously incomplete problems finished with the correct integer.** The requests took 10 minutes 15 seconds and 15 minutes 34 seconds on a shared CPU. They ran concurrently. The two results show that the model can solve these particular problems. Testing a wider range of unseen questions and grading the steps would be necessary to assess overall proficiency.

The first test cut off both questions below. We selected these two problems for the [adaptive pilot](https://github.com/CBaranowski1/SolveAloud/actions/runs/48994290346) to check two different topics. The pilot used two concurrent requests with separate 16,384-token contexts. SolveAloud supplied the relevant formulas and assumptions, used its difficulty rules and requested a final integer for grading. The model could finish early. The real analysis request also enabled reasoning mode. Other changes included the system prompt and parallelism, so the retry cannot isolate the effect of any single change.

| Question | Reference | Limit | Expected | Returned | Result | Wall time |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| 3 | Calculus III / gradient | 4,096 | 40 | 40 | Correct | 614.9 s |
| 7 | Real analysis / convergence | 6,144 | 7 | 7 | Correct | 933.7 s |

### Check the answers independently

**Calculus III.** For $f(x,y)=x^2 y+y^3$, find five times the directional derivative at $(2,1)$ toward $(5,5)$. The gradient at the starting point is $(4,7)$ and the unit direction is $(3/5,4/5)$. The dot product is 8. Five times that value gives **40**.

**Real analysis.** For $a_n=(-1)^n(3+1/n)+\cos(n\pi/2)$, find $\limsup a_n-\liminf a_n$. Splitting the sequence into the four residue classes modulo 4 gives subsequence limits 4, −3, 2 and −3. The difference between the largest and smallest is **7**.

## First run with short answers

The [first run](https://github.com/CBaranowski1/SolveAloud/actions/runs/48992128328) allowed 192 generated tokens per question in a 1,536-token window, with four concurrent requests and a 32-minute job limit including model download and loading. The job was canceled at its time limit after returning 24 results. Of these, 3 matched the key, 0 finished with a wrong integer, 21 hit the token cap and 0 could not be scored. The remaining 8 questions had no result when the job ended. The sample is too incomplete to rank these courses.

| Subject | Correct | Incorrect | Cut off | Unscored | Unfinished |
| --- | ---: | ---: | ---: | ---: | ---: |
| Calculus I | 1 | 0 | 2 | 0 | 1 |
| Calculus II | 0 | 0 | 3 | 0 | 1 |
| Calculus III | 0 | 0 | 3 | 0 | 1 |
| Linear algebra | 1 | 0 | 2 | 0 | 1 |
| Differential equations | 0 | 0 | 3 | 0 | 1 |
| Probability | 1 | 0 | 2 | 0 | 1 |
| Real analysis | 0 | 0 | 3 | 0 | 1 |
| Abstract algebra | 0 | 0 | 3 | 0 | 1 |

The [integer-only attempt](https://github.com/CBaranowski1/SolveAloud/actions/runs/48993349684) ended when the hosted runner received a shutdown signal before any score was recorded. It contributes no scores. The [numeric run records](math-results.json) exclude free-form responses. Request times include waiting for other requests on the shared CPU. They do not measure Quest or Windows performance.

## Test your own PC

Stop the usual tutor and open [Test-Math.cmd](../Test-Math.cmd) after setting up the runtime and model. No headset is needed. It runs the 32 adaptive questions one at a time by default. Individual times, full visible replies and results stay in `math-report.json` in the [vault folder](PLATFORMS.md#upgrading-from-lumen), which defaults to `%USERPROFILE%\SolveAloud` on a new installation. Save a copy before repeating a test. The adaptive test uses the tutor’s topic matcher and context planner, with temperature zero and a fixed seed for grading.

To retry only the two questions above in Command Prompt, use the following from the project folder.

```bat
Test-Math.cmd --items 3 7
```

For the initial short-answer format use `Test-Math.cmd --tokens 192 --parallel 4`. The [scoring code](../stem/math_check.py) interleaves the eight subjects in the table. For example, IDs 3, 11, 19 and 27 cover Calculus III. Difficulty and formula routing were checked on this same bank during development. Topic labels matching all 32 do not establish performance on new questions.

For an unfamiliar proof or a high-stakes assignment, check the assumptions, each implication and the final result independently.
