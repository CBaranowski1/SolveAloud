# How SolveAloud checks math

The checks run on the computer. If you are [upgrading from Lumen](PLATFORMS.md#upgrading-from-lumen), you can keep the signed Lumen 1.1 app and the existing model. On Windows, stop the tutor, run [Install-Math-Checks.cmd](../Install-Math-Checks.cmd) in the prepared SolveAloud folder and choose **A**. Restart [Start-Qwen-on-Windows.cmd](../Start-Qwen-on-Windows.cmd). For a new Quest installation, [Setup-SolveAloud.cmd](../Setup-SolveAloud.cmd) offers the same choices.

| Choice | Downloads | What it adds |
| --- | --- | --- |
| A | About 900 MB, allow 6 GB of space | SymPy 1.14.0, mpmath 1.3.0 and Lean 4.36.0 |
| S | About 7 MB | SymPy and mpmath |
| N | None | Keep the existing tools. The local model can still review an answer. |

## Try these questions

Correct the scan first. Select one complete problem or type it directly. For a supported question, **Answer only:** at the start or **Just the answer.** after the question lets the PC try an exact calculation or proof without generating any model text. Leave off the shortcut to request an explanation.

| Request | What to look for |
| --- | --- |
| `Answer only: Solve x^2-5*x+6=0` | Roots 2 and 3 |
| `Differentiate sin(2x) at 0` | The derivative is 2 at zero |
| `Integrate x^2 from 0 to 1` | Exactly 1/3 |
| `Verify identity: (x+1)^2=x^2+2*x+1` | True. Both tools can check this one. |
| `For all integers n, n^3-n is divisible by 6` | True. Lean can check this statement. |
| `Prove (x+1)^2=x^2+1` | False. At x = 1 the two sides are 4 and 2. |
| `Prove by induction that 1+2+...+n = n(n+1)/2` | True for nonnegative integers |
| `Can the dominated convergence theorem justify exchanging this limit and integral?` | Inspect the hypotheses in the formula notes. This proof needs human review. |

## Read the label before relying on the answer

SolveAloud sends the topic estimate first. It holds recognized math drafts and **Check my work** replies on the PC before sending text to the reader and voice system. General reading, summaries, translation and quizzes keep their normal streaming behavior. Checking a detailed explanation can increase the time to first text.

- **SymPy confirmed** means a separate symbolic calculation agreed with the stated result. Supported cases include exact rational arithmetic, expression equivalence, real linear and quadratic solution sets, selected first and second derivatives, polynomial integrals and simple antiderivatives. A simplification check compares values. It cannot guarantee the most useful form.
- **Lean 4 proved** or **refuted** applies to a [restricted mathematical statement](../lean/README.md) built from the question. Lean checks its own proof or counterexample. It does not check every sentence of the tutor's explanation.
- **Caught an error** means SolveAloud withheld the original draft and returned a result from the checker. If a supported draft has no usable final line, SolveAloud may display only the independently computed result. Conflicting formal verdicts cause SolveAloud to ask for clarification.
- **Qwen’s second pass** means the same local model reviewed the problem and draft in a new request. This is a second opinion. It can miss errors. If it identifies a specific mistake, the reader gets the concern and the draft stays on the PC. If the review is inconclusive, fails or exceeds the context budget, the reply is marked unverified.
- **Incomplete** means the tutor could not finish. For a recognized STEM problem, a cut-off, empty or interrupted draft first triggers an independent calculation when supported. Otherwise the tutor tries once more from the original problem, keeping its conditions intact. The second request uses a larger allowance when it fits and asks for a concise answer. If neither attempt finishes, the reader offers **Continue answer**. Treat any fragment as unverified. A disconnected model or an unreadable scan may still require reconnecting or correcting the page.

The topic matcher can miss questions. If the answer has no check label, treat it as unverified. Separate the problem from your proposed solution and give the domain explicitly. Fix exponents, negative signs and integral limits before asking for a check. A correct final line cannot certify OCR, prior steps or safe use of an answer.

## A check for imported tables

For an imported CSV or TSV, try “Using the cart row, calculate its average speed in m/s.” Use exactly three columns with one name column and two columns such as **Distance (meters)** and **Time (seconds)**. Column order can vary. The [table checker](../table_rate.py) looks for a unique row, converts units with exact fractions and divides distance by positive elapsed time. It returns the calculation and a page citation. Missing units, duplicate names, ambiguous conditions and extra columns disable this check.

An end-to-end development run on Linux with Qwen3-0.6B reported 36 m/s for a 36 m trip lasting 9 s. The same model agreed on a second pass. After adding the independent table calculation, the [reader test](../tests/live_tutor.py) displayed 4 m/s and the correct source page. That small test model is separate from the Qwen4 training experiment.

## Scope of testing

The [reader integration test](../tests/integration_test.py) exercises the real bridge with a simulated Quest transport and model. The [review tests](../tests/test_answer_review.py) feed deliberately wrong, incomplete and malformed responses through that bridge. Installed checkers run against real SymPy and Lean. The [original numerical screen](MATH-CHECK.md) bypasses the display checks. The [training comparison](STEM-RESULTS.md) isolates the optional adapter.
