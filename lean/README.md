# Lean proof checks on the PC

When a question fits the grammar below, SolveAloud asks the tutor to finish its explanation with `FINAL: true` or `FINAL: false`. The [checker](../lean_check.py) independently formalizes the **question** and compares Lean’s result to that last verdict. An accepted proof covers the formalized claim. The tutor’s written reasoning and the accuracy of the camera transcription still need review.

## Try a proof

On Windows, run `Install-Math-Checks.cmd` after setup, choose **A** for all checks and restart the tutor. Ask one question at a time. Select just the claim when using a scanned page. Include the domain when it matters.

| Example question | Expected verdict |
| --- | --- |
| `Verify identity: (x+1)^2 = x^2 + 2*x + 1` | True over the integers |
| `For all integers x and y, (x+y)^2 ≤ 2*(x^2+y^2)` | True |
| `For all integers n, n^3-n is divisible by 6` | True |
| `Prove by induction that 1+2+...+n = n(n+1)/2` | True for every nonnegative integer |
| `Prove ∑_{k=1}^n k^2 = n(n+1)(2n+1)/6` | True for every nonnegative integer |
| `Prove (x+1)² = x² + 1` | False at x = 1, since 4 differs from 2 |

For example, Lean proves the sum of squares by induction. The checker defines the empty sum to be zero. It clears the denominator 6, checks the base case, and proves the step by adding the next square to the previous sum. For a false claim, SolveAloud tries small values and requires Lean to prove that a specific counterexample refutes the universal statement. Passing the sample never suffices for verification.

## Scope and limits

- Use a proof request such as `Prove`, `Show`, `Verify`, or an explicit quantifier such as `∀ n ∈ ℤ,` or `For every natural number n,`. A bare equation can be a request to solve for a variable, so this checker skips it.
- Use up to three distinct variables from `a b c i j k m n x y z`. Unqualified identities are checked over integers. Include the domain explicitly for inequalities, `i` and `j`. Natural numbers include zero. Subtraction always uses signed integers.
- Integer polynomials support parentheses, addition, subtraction, multiplication and literal exponents from 0 through 6. The zero power is 1 in Lean. Numbers have at most four digits. Each polynomial has at most 52 tokens and six powers. A degree budget of eight counts constants as one to bound nested powers.
- For one variable, use `is even`, `is odd`, `is divisible by 6` or `6 ∣` before the expression. Divisors range from 2 through 8.
- Use `∑_{k=1}^n` followed by a polynomial in k. Group sums inside the summand, as in `(2k-1)`. The right side may have one positive denominator of at most two digits. Group the numerator if it includes addition or subtraction. Ellipses are recognized for sums of the first n integers, their squares or cubes, and the first n odd numbers.
- A missing compiler, unsupported question, ambiguous verdict, timeout, or unsuccessful proof gives **unchecked**. General prose proofs, real analysis, complex arithmetic and arbitrary Lean source are outside this checker’s scope. Other review methods may still apply.

## Runtime and tests

The Windows installer downloads and checks the hash of Lean 4.36.0. The checker uses `lean-runtime/bin/lean.exe` on Windows or `lean-runtime/bin/lean` on Unix. Developers can set `SOLVEALOUD_LEAN` to the absolute path of a trusted Lean 4.36.0 executable. Use the distribution binary directly. The checker skips the system search path and requires no Mathlib installation or network connection.

The checker builds a theorem from bounded numeric data, generated variable names, fixed operators and local proof templates. It runs Lean in a fresh working directory through standard input, with a five-second timeout per process, one worker, and explicit memory and heartbeat limits. Compiler warnings are errors. It checks the reported dependencies of the theorem and permits only Lean’s standard foundations `propext`, `Classical.choice` and `Quot.sound`. Keep the local compiler and its libraries trusted.

Run from the project root with the runtime installed to include real proof tests.

```sh
python -m unittest discover -s tests -p test_lean_check.py -v
```

The parser and failure tests also run without the compiler. The tests marked `LeanProofs` skip if the executable is missing.
