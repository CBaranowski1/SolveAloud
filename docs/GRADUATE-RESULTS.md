# Lumen 1.1 on graduate mathematics

**December 12, 2026** · [Test design and sources](GRADUATE-MATH.md) · [Question set](../stem/graduate_questions.json) · [Visible answers and timing data](graduate-results.json)

**Lumen earned full credit on two of seven university problems and on the additional order-75 problem.** It gave a valid algebraic topology proof, evaluated an improper integral and constructed a noncommutative group. Four more answers had useful work and a specific error. One response could not be graded.

Under the [published scoring rules](https://github.com/CBaranowski1/Lumen-Technologies/blob/dea492c49e41eb67a3541e5342318da6cd71cfb6/docs/GRADUATE-MATH.md), the scores were **3 full, 4 partial, 0 incorrect, 1 incomplete**.

| Test set | First-response grades |
| --- | --- |
| Four Harvard qualifying exam problems | 2 full, 2 partial, 0 incorrect, 0 incomplete |
| Three MIT graduate exam problems or subparts | 0 full, 2 partial, 0 incorrect, 1 incomplete |
| One changed problem | 1 full, 0 partial, 0 incorrect, 0 incomplete |

## Solution quality

| ID | Topic | Grade | Time | Finding |
| --- | --- | --- | ---: | --- |
| H1 | Group theory, order 45 | Partial | 4m 33s | Correct conclusion and direct product. The subgroup labels are inconsistent. |
| H3 | Algebraic topology | Full | 7m 53s | The cup product distinguishes the spaces even though the cohomology groups agree. |
| H4 | Improper integral | Full | 8m 53s | Correct answer of π by the Dirichlet integral, with a separate Plancherel check. |
| H6 | Functional analysis | Partial | 7m 09s | Uses uniform boundedness twice as required but confuses a dual space with a double dual. |
| M1 | Probability | Partial | 5m 59s | The roots are correct. A false intermediate value contradicts the conclusion. |
| M2 | Numerical stability | Partial | 3m 41s | The proposed stability improvement is useful, but the check with tied maxima fails. |
| M3 | Generalized eigenproblem | Incomplete | 21m 12s | The recorder rejected non-display content. No gradeable solution was saved. |
| X1 | Group theory, order 75 | Full | 8m 45s | Correctly reverses the conclusion when the group order changes from 45 to 75. |

## How to interpret this

The strongest evidence for mathematics beyond Calculus III is the correct topology proof and the noncommutative group construction. The most important tutoring risk was a plausible answer containing a false intermediate statement. Use the tutor to suggest methods, then check the hypotheses, intermediate steps and edge cases. The tasks were selected for short, independently verifiable solutions. Public questions may be familiar from training. This small set does not establish a reliable course ceiling or a probability of passing any university exam.

Two independent AI reviews and a separate check against the references agreed on these strict classifications. This is an informal assessment. H1 and H6 are borderline. If both local notation errors were excused, the full-credit count would rise from three to five. The published count keeps them partial because the statements as written are false or ill-typed.

## Grading notes

### H1 · Group theory, order 45

Every group of order 45 is abelian. The model correctly found that both Sylow subgroups are normal and have trivial intersection. This is enough for the internal direct product because the commutator of elements from different factors lies in their intersection. However, it defined $P$ to have order 5 and $Q$ to have order 9, then called $Q$ prime-order. The right statement is that $P$ has prime order and $Q$ has order $3^2$. Both are abelian. Treating this label swap as a typo would raise the full-credit count by one.

### H3 · Algebraic topology

The model used the standard ring $H^*(\mathbb{CP}^2;\mathbb Z)=\mathbb Z[x]/(x^3)$ with $x$ in degree 2. The square of that generator is nonzero. In the wedge, the degree-two class restricts to the two spheres with zero square on each, so the square vanishes. Thus the rings differ, ruling out a homotopy equivalence. The reference to vanishing products is valid for these particular sphere summands. The ring of projective space is a standard result. Its cell counts alone would give only the additive groups.

### H4 · Improper integral

The answer checks convergence at zero and infinity and gets $\pi$ by integration by parts and the Dirichlet integral. Integration by parts can be applied separately on the two sides of zero, since $\sin^2(x)/x$ tends to zero there. The model also checks the constant using the Fourier transform of the indicator of $[-1,1]$ and Plancherel's theorem. This gives an independent valid derivation. It repeated part of the answer, which the rubric treats as a style issue.

### H6 · Functional analysis

The overall strategy is sound. For fixed $x$, take the evaluation functionals $\Phi_T(\varphi)=\varphi(Tx)$ on $K^*$. The proof needs the Riesz representation $y\mapsto\langle\cdot,y\rangle$ into $K^*$ under the convention that the first argument is linear. The answer declares a map into $K^{**}$ instead, so its next expression applies a functional to an object of the wrong type. With the codomain corrected, the first application gives a bound on $\|Tx\|$ for fixed $x$, and the second gives a bound on $\|T\|$ independent of $T$. This is a localized error but matters in a proof a student might copy.

### M1 · Probability

The model's final list $r=0,2$ is correct. But it says the expectation equals 1 at $r=1$. At that point the integral reduces to $2/(2\sinh 1)=1/\sinh 1\approx0.850918$. The **unnormalized** factor $\sinh(t)/t$ tends to 1 at zero. The expectation still includes the normalization. A second check is that the moment-generating function is strictly convex because $E[X^2e^{rX}]>0$, so there cannot be a third intersection with the line at height 1.

### M2 · Numerical stability

Shifting by the largest input $M$ and using `log1p` is a strong start. Omit exactly one maximizing index when summing the other exponentials. If every input equals $M$, the remaining sum is $n-1$, so the answer is $M+\log n$. The model's check incorrectly gives $M$. For instance, two zero inputs give $\log 2$. For a separate check, double-precision input values near $10^{-20}$ and $-46.05170$ gave approximately $2\times10^{-20}$ using `log1p`, consistent with an 85-digit calculation. Directly taking the log of the rounded sum lost about half the result.

### M3 · Generalized eigenproblem

The recorder detected a non-display marker in the response and discarded it after about 21 minutes. The log cannot tell us whether an otherwise correct derivation existed. This is a delivery failure for the benchmark. It is not evidence of a mathematical error. For reference, the Rayleigh quotient $x^*Ax/(x^*Bx)$ is real. Evaluating $x_i^*Ax_j$ in two ways then yields $(\lambda_i-\lambda_j)x_i^*Bx_j=0$. This is the reference argument used for grading.

### X1 · Group theory, order 75

The answer constructs a nontrivial action of a group of order three on $\mathbb F_5^2$. Its matrix maps $(a,b)$ to $(-b,a-b)$, has cube equal to the identity and moves $(1,0)$. The resulting semidirect product has order 75 and does not commute. An independent implementation checked closure, identities, inverses and all 421,875 triples for associativity. This is one successful changed example. It cannot rule out memorization.

## Reproducibility

The runner used the unmodified Q4_K_M file from [OBLITERATUS](../model/README.md), verified by SHA-256, with llama.cpp b13171. The test calls the released Lumen prompt and context planner on each question in isolation. It holds back the source, rubric and answer key. The recorded request hashes match the original prompts. The model received no reading history, web access or grading feedback. Scores reflect a review of the visible solutions against published references and independent calculations. They are not grades from MIT or Harvard.

The local reference bank supplied notes for 5 of the eight questions. The other questions went to Qwen4 without subject-specific notes. This exercise does not test OCR, USB, voice or the Quest camera.

The seven gradeable responses took 3m 41s to 8m 53s, with a median of 7m 09s. Timings are for shared CPU runners and include concurrent work. Model downloads and startup are excluded. They are not measurements of a Windows desktop or AMD GPU.

[Batch A](https://github.com/CBaranowski1/Lumen-Technologies/actions/runs/49000004848/job/150714196114) and [batch B](https://github.com/CBaranowski1/Lumen-Technologies/actions/runs/49003387073/job/150725169829) used two concurrent questions each. They memory-mapped weights, enabled lazy reads, disabled weight repacking and used 128-token prompt microbatches. The runtime settings address memory pressure. The model weights and prompts remained unchanged. Use `--low-memory --parallel 2 --backend cpu --batch a` or `--low-memory --parallel 2 --backend cpu --batch b` with the [runner](../stem/graduate_check.py) to reproduce this setup. Use a distinct output path per batch. GitHub marked batch B as failed because the recorder rejected M3. The other three responses in that batch were recorded and graded.

Earlier runs produced no complete answers. On the [initial run](https://github.com/CBaranowski1/Lumen-Technologies/actions/runs/48997985062), the first machine shut down during startup, and the second reached its 51-minute job limit. A [two-request retry](https://github.com/CBaranowski1/Lumen-Technologies/actions/runs/48998683092) also shut down during startup. The logs do not establish the causes of those shutdowns. No completed answer was replaced or retried.
