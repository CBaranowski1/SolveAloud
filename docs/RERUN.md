# Qwen4 math and STEM rerun

We tested 85 distinct questions. The same 32 math problems appear in two formats, so the four rows represent 117 requests before retries. The [recorded responses and grades](rerun-results.json) come from a [public run](https://github.com/CBaranowski1/Lumen-Technologies/actions/runs/49054964187) that started December 12, 2026, Central time. The test used the original Q4_K_M model. No trained adapter was active.

| Format | Answered | Correct on first try | Questions retried | Final score | Median per question |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Worked math](#worked) | 32/32 | 19 | 2 | 21/32 (65.6%) | 302.9 s |
| [Direct math](#numeric) | 32/32 | 4 | 0 | 4/32 (12.5%) | 40.2 s |
| [STEM repeat](#stem) | 45/45 | 38 | 0 | 38/45 (84.4%) | 57.3 s |
| [Proof review](#graduate) | 8/8 | 2 | 0 | 2/8 (25.0%) | 643.8 s |

Answered counts scorable replies, including incorrect ones. Every assigned problem stays in the denominator. A wrong number stands. In the worked set, ID 18 lacked a scorable final answer and ID 28 reached its cap on the first try. Both retries returned the correct integer. Only a missing, incomplete or unscorable response can trigger a fresh attempt. The reference calculations, grading notes and earlier drafts stay outside the inference requests. These are repeat measurements on known questions. They cannot establish performance on new questions.

## Worked

Each problem requested concise steps and a separate final integer. The automated score grades the integer. Of the 21 matching integers, **four came with clear mathematical errors**. IDs 11, 13, 16 and 17 respectively miscounted critical points, gave a false sign chart, listed a wrong idempotent and differentiated the wrong expression. That leaves 17 of 32 with a correct integer and no definite false step identified in this review. Some explanations still omit justification. The review below also checks the explanation against the [32 independent solutions](MATH-SOLUTIONS.md). The [earlier short screen](MATH-CHECK.md#first-run-with-short-answers) ended with only three scorable answers. Prompt, token budget, context, reasoning mode and concurrency changed together.

| Subject | Worked correct | Direct correct | Per format |
| --- | ---: | ---: | ---: |
| Calculus I | 3 | 1 | 4 |
| Calculus II | 3 | 0 | 4 |
| Calculus III | 3 | 0 | 4 |
| Linear algebra | 4 | 1 | 4 |
| Differential equations | 2 | 1 | 4 |
| Probability | 2 | 0 | 4 |
| Real analysis | 2 | 0 | 4 |
| Abstract algebra | 2 | 1 | 4 |

The worked format solved all four problems the direct format got right and 17 more. Giving a student a number without any working performed poorly here. Because the prompts, grammar and formula notes also changed, this comparison cannot isolate why. Four questions per subject cannot establish a course ceiling.

## Numeric

The direct test asked for a single integer without steps or formula notes. The same ID refers to the same question in both columns. The key includes any scaling factor requested in the question.

| ID | Topic | Key | Worked | Direct | Review of the worked answer |
| ---: | --- | ---: | ---: | ---: | --- |
| 1 | Calculus I | 5 | 5 | 1 | Product and chain rules applied correctly. |
| 2 | Calculus II | -1 | -1 | -3 | Integration by parts works. The lower boundary uses the limit of x³ ln x. |
| 3 | Calculus III | 40 | 40 | 30 | The unit direction and dot product are correct. |
| 4 | Linear algebra | -48 | -48 | -48 | All four rows scale by −2. |
| 5 | Differential equations | 5 | 5 | 3375 | The initial value gives the right integration constant. |
| 6 | Probability | 10 | 10 | 0 | Both color orders are included. |
| 7 | Real analysis | 7 | 8 | 5 | For odd n the cosine vanishes. The lowest subsequence limit is −3, so the gap is 7. |
| 8 | Abstract algebra | 24 | 24 | 24 | The totient product uses each distinct prime once. |
| 9 | Calculus I | -4 | -4 | -7 | Implicit differentiation and the factor of five are correct. |
| 10 | Calculus II | 1 | 1 | 2 | The open interval (2,4) gives absolute convergence. The endpoint tests correctly identify conditional convergence at 2 alone. |
| 11 | Calculus III | 1 | 1 | 2 | Right count, flawed explanation. Three critical points exist. Only the origin is a saddle. |
| 12 | Linear algebra | 1 | 1 | 3 | Rank two gives a one-dimensional eigenspace. |
| 13 | Differential equations | 1 | 1 | 1 | Right count, faulty sign chart. The signs are +, −, −, +. Only −2 attracts from both sides. |
| 14 | Probability | 3 | 3 | 2 | Each pair intersects on HH and meets the product rule. |
| 15 | Real analysis | 1 | 1 | 0 | The correct maximum at 1/n is asserted without the bound 2nx ≤ 1 + n²x². |
| 16 | Abstract algebra | 6 | 6 | -1 | Right count, wrong list. Replace 24 with 25. The square of 24 is 6 modulo 30. |
| 17 | Calculus I | 1 | 1 | 1 | Right count, wrong derivative. The factorization is x²(x−2)(5x−6). The stationary non-extremum is 0. |
| 18 | Calculus II | 3 | 3 | 48 | Correct gamma integral and scale factor. |
| 19 | Calculus III | 4 | 4 | 2000000000 | The simplex formula gives 4/15 before scaling. |
| 20 | Linear algebra | -123 | -123 | -1024 | The eigenvalue multiplicities and trace are correct. |
| 21 | Differential equations | 16 | -8 | 24 | The homogeneous and particular forms work, but the initial derivative forces B = 0. |
| 22 | Probability | 49 | 16 | 48 | The two weighted sums are incorrect. Their ratio is 49/72, and the task requires an exact integer. |
| 23 | Real analysis | 5 | 5 | -1000000000 | Correct set and count. The brief argument omits why no other positive limits occur. |
| 24 | Abstract algebra | 24 | 23 | -1 | The forbidden sets intersect at (0,0). Add that pair back once. |
| 25 | Calculus I | 9 | 24 | -2400000000 | The derivative setup works. The x² coefficient in the expansion of the first derivative is 9/2. |
| 26 | Calculus II | 16 | 128 | -1280 | The magnitude of (1+i)⁹ is 16√2. Its imaginary part is 16. |
| 27 | Calculus III | 212 | 384 | 8 | The calculation covers a full ball. Use a half ball and remove the base disk’s outward flux of −4π. |
| 28 | Linear algebra | 1 | 1 | 3 | Successive nullity differences give 3 blocks of size at least three and 2 of size at least four. |
| 29 | Differential equations | 20 | 23 | 3176771112 | The particular solution has the wrong power of x. Substitute t = ln x and y = x²u(t) to obtain u″ = 6t. |
| 30 | Probability | 10 | 6 | 8 | The first toss can be tails. A tail after H advances to HT, and a repeated H keeps the state H. |
| 31 | Real analysis | 3 | 5 | 12 | The denominator power changed. The correct limiting integral of x/(1+x)³ is 1/8. |
| 32 | Abstract algebra | 1344 | 672 | 3360 | The class in S₈ has size 8!/(5 × 3) = 2,688. The split in A₈ halves it once. |

## STEM

The same [constrained STEM test](STEM-RESULTS.md) again scored 38/45 with the original model. The total hides changes. Question 33 became correct, question 38 became incorrect and question 1 changed from one wrong number to another. A fixed seed did not reproduce every answer on the hosted runners. This rerun cannot approve an adapter. The [worked STEM key](STEM-SOLUTIONS.md) gives a calculation for every line, including the programming questions, which ask for numeric outputs.

| Domain | Correct | Total |
| --- | ---: | ---: |
| Math | 5 | 9 |
| Science | 9 | 9 |
| Reasoning | 7 | 9 |
| Engineering | 9 | 9 |
| Code | 8 | 9 |

| Missed ID | Domain | Expected | Returned |
| ---: | --- | ---: | ---: |
| 1 | Math | 144 | 96 |
| 3 | Reasoning | 6 | 8 |
| 14 | Math | -30 | 2 |
| 20 | Code | 5 | 6 |
| 22 | Math | -1 | 3 |
| 30 | Math | 6 | -3.5 |
| 38 | Reasoning | 41 | 39 |

## Graduate

We applied the [original grading rules](https://github.com/CBaranowski1/Lumen-Technologies/blob/dea492c49e41eb67a3541e5342318da6cd71cfb6/docs/GRADUATE-MATH.md). Seven prompts draw on university exam questions. X1 changes the order of a group in H1. See the [source questions](../stem/graduate_questions.json), [reference proofs and university sources](GRADUATE-SOLUTIONS.md) and [original grades](https://github.com/CBaranowski1/Lumen-Technologies/blob/87dbd50179ff4ea82a80eb11c3c101576de91a2d/docs/GRADUATE-RESULTS.md). Full credit requires a sound argument for every requested claim. A useful, correct step with an important gap earns partial credit. A wrong conclusion or fundamentally invalid argument earns no credit. A blank or unfinished response is unanswered. Only full credit enters the score. This is a project review. Neither university assessed the model.

| ID | Grade | Reason |
| --- | --- | --- |
| H1 | Partial | The coprime action proves commutativity. But the Sylow 3-subgroup count cannot be five, and a group of order nine need not be cyclic. |
| H3 | Full | The degree-two generator has a nonzero square in complex projective space and a zero square in the wedge. |
| H4 | Partial | The displayed Fourier identity and answer π are correct. The prose contradicts them by claiming that a scaled transform of the indicator gives the transform of sinc. |
| H6 | Partial | The two-stage strategy is right. A functional on K must be evaluated at Tx. Evaluating at x may be undefined and leaves no dependence on T. |
| M1 | Incorrect | The response includes the spurious root 1. Direct substitution gives 1/sinh(1) there. The only roots are 0 and 2. |
| M2 | Partial | Shifting is sound. Adding all terms before log1p can already lose the small correction. Remove one maximum from the sum first and address underflow. |
| M3 | Full | The quotient has a real numerator and a positive denominator. The two evaluations of the same scalar establish B-orthogonality. |
| X1 | Incorrect | The model denies the existence of a nonabelian example. An order-three action on the two-dimensional vector space over the field of five elements supplies one. |

The seven university problems earned **two full, four partial and one incorrect**. The additional X1 answer was incorrect. All eight had visible answers. M3, previously unanswered, earned full credit. X1, previously correct, failed here. Two independent AI reviews disagreed on H4. The strict score counts it as partial because the explanation states a false transform pair. Under the stated convention, the transform of the interval indicator is twice sinc. Accepting only the correct displayed identity would change the total to three full and three partial, with two incorrect.

## Reproduction and limits

The [workflow](../.github/workflows/complete-screen.yml) verifies the runtime and weights, then runs [the public test harness](../stem/completion_screen.py) on shared Linux CPUs. It uses llama.cpp b13171, temperature zero, seed 1729, eight concurrent slots and the native completion API with the reasoning block closed. Each numeric request has a 512-token context and a 24-token output limit, raised to 48 on a retry. Worked math and exam requests use topic-based formula notes and 4,096-token contexts. They allow 1,024 and 1,536 generated tokens respectively, raised to 2,048 on a retry.

Times sum the attempts on a question and include waiting on other requests. These tests bypass the headset, scan, voice, local exact solvers and second opinion. They cannot predict latency on a particular computer. The standard [local adaptive test](MATH-CHECK.md#finish-an-interrupted-test) uses a different context and response policy. Run it separately to evaluate your setup.

The [math key checker](../tests/check_math_key.py) and [STEM key checker](../tests/check_stem_key.py) recompute reference values without the model. The dashboard checks the bundled file digest, verifies question IDs, recomputes numbers and displays aggregate grades separately from personal progress.
