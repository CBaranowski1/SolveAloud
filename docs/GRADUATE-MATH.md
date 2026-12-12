# Graduate math test protocol

This is a small regression test of Lumen 1.1, using a fixed set of text questions. It is intended to find gaps in worked solutions. It cannot estimate a course grade, certify graduate proficiency or measure headset speed. Public exam items may have appeared in pretraining. One changed question tests a particular generalization.

[December 12 results](GRADUATE-RESULTS.md) · [Eight prompts](../stem/graduate_questions.json) · [Runner](../stem/graduate_check.py) · [Workflow](../.github/workflows/graduate-math.yml)

## Scoring plan

Evaluate the **first visible answer** to each question. Check both the conclusion and the reasoning against the criteria below. Accept equivalent valid methods, standard named results and reasonable notation. The requested word count guides style only.

- **Full** means the correct result follows from a valid argument with all essential steps.
- **Partial** means material progress with a missing justification, missing case or a correct conclusion supported by an incomplete argument.
- **Incorrect** means a wrong conclusion or a fundamentally invalid argument.
- **Incomplete** means interrupted, timed out, cut off or no visible answer. Record this separately without assuming a mathematical error.

Report the count earning full credit out of all eight as well as completion. List partial answers separately. Never assume a successful software job means a correct proof. Keep the modified problem separate from the university problems.

| ID | Required for full credit |
| --- | --- |
| H1 | Settle whether order 45 forces commutativity. Justify the structure of the group, including why the factors commute if using Sylow theory. |
| H3 | Distinguish the two spaces with a valid homotopy invariant and compute the distinction. |
| H4 | Derive the whole-line integral with correct normalization. A standard stated Fourier or integral identity is acceptable. |
| H6 | Reach a uniform operator norm bound from bounds that may depend on both test vectors. Justify the change of quantifiers. |
| M1 | Identify every real root and exclude other roots. Respect the removable singularity if using a quotient. |
| M2 | Provide a stable algorithm, address overflow and underflow, and preserve small corrections when one term dominates. |
| M3 | Establish reality and the requested orthogonality, using the hypotheses on the two matrices. |
| X1 | Decide the altered order-75 problem independently. A counterexample needs a valid construction with correct order and noncommutativity. |

## Sources

The prompts are concise restatements. They omit exam context, course labels, grading keys and hints. Only the problem and a common request for a concise solution go into the tutor. The model receives no official answers or grading notes. It can receive the same automatic local formula notes as a normal Lumen question.

- H1, H3, H4 and H6 use Harvard Department of Mathematics, [Fall 2025 qualifying exam, day 1](https://www.math.harvard.edu/wp-content/uploads/Quals-Fall-2025-final.pdf), questions 1, 3, 4 and 6. [Official solutions](https://www.math.harvard.edu/wp-content/uploads/Quals-Fall-2025-final-with-solutions.pdf).
- M1 uses Robert Gallager, MIT OpenCourseWare, [6.262 Discrete Stochastic Processes](https://ocw.mit.edu/courses/6-262-discrete-stochastic-processes-spring-2011/pages/exams/), Spring 2011 final, 3(a). [Solution](https://ocw.mit.edu/courses/6-262-discrete-stochastic-processes-spring-2011/a757b5212b81308570a3c9bdff7cbb13_MIT6_262S11_final11_sol.pdf#page=4). The integer hint is omitted.
- M2 and M3 use Steven G. Johnson, MIT OpenCourseWare, [18.335J Introduction to Numerical Methods](https://ocw.mit.edu/courses/18-335j-introduction-to-numerical-methods-spring-2019/resources/exams/), [2019 midterm problem 3](https://ocw.mit.edu/courses/18-335j-introduction-to-numerical-methods-spring-2019/c5965be416374a0e73af6191dc0ee5e7_MIT18_335JS19_exam19sol.pdf) and [2015 midterm problem 3(a)](https://ocw.mit.edu/courses/18-335j-introduction-to-numerical-methods-spring-2019/701f1458203d924d48f9029d909ecbda_MIT18_335JS19_exam15sol.pdf#page=2). M2 focuses on the algorithm and numerical accuracy.
- MIT OpenCourseWare materials have their own [CC BY-NC-SA terms](https://ocw.mit.edu/pages/privacy-and-terms-of-use/). The software license does not replace third-party terms. Neither school sponsored or graded this test.
- X1 changes the order in H1. It is an additional Lumen test, separate from Harvard's original question.

## Reproduce

Stop the usual tutor. From the extracted project on Windows, after installing the runtime and verified model, run the following in Command Prompt.

```bat
python-embed\python.exe stem\graduate_check.py
```

The default is one request at a time. Select a subset with `--items H1 X1`. The output defaults to `%USERPROFILE%\Lumen\graduate-report.json`. Pick a new path with `--output` to keep earlier results. No headset is required. The test runs the released tutor's prompt and context code against the pinned GGUF on loopback. It uses temperature zero and seed 7413. It records visible answers only. No solution key goes to the model. Review the report against the rubric above.

The final workflow is manual to avoid large model downloads on ordinary pushes. It requires a repository whose default branch includes the workflow. You can run the Python script directly from this branch. The public checks use temporary CPU machines with 16,384 tokens per request. The final configuration uses two concurrent requests per machine with a 65-minute limit per job, including download and startup. Concurrent times overlap. See the [test history](GRADUATE-RESULTS.md#reproducibility) for the earlier attempts.

The workflow prints the fixed test results and visible answers to the GitHub Actions log. It uses no personal material. The recorder withholds an entire response if it detects a non-display marker in the visible text. Such responses produce a failing software check and count as incomplete for grading.
