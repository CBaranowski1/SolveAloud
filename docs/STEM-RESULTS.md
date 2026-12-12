# STEM adapter evaluation

The Windows tutor defaults to the published Qwen4 Q4_K_M model. [Train-STEM.cmd](../Train-STEM.cmd) can train an optional rank-8 update to its output projection. The transformer and original GGUF remain unchanged. [Setup and comparison instructions](../STEM-TUNING.txt) explain how to test an adapter locally.

## Training data

The [worked examples](../stem/verified_examples.py) add 72 exercises across 12 families to the 385 original examples. They cover ties in softmax, stable quadratic roots, removable singularities, dual maps, subgroup orders, weighted projections, heat modes, residues, discrete Fourier spectra, covariance, uniform convergence and square-zero matrices. Each family has six variations. [Independent tests](../tests/test_verified_examples.py) check the reference calculations and separation from the scoring questions.

The verified track fits on 60 examples and reserves two complete families, heat modes and covariance, for development. The broader track fits on 397 cases and reserves 60. The 45 numerical questions in [heldout.jsonl](../stem/heldout.jsonl) and the [32-question math screen](../stem/math_levels.json) are separate from both training runs. These short exercises provide limited evidence about long proofs or code generation.

## Pilot on December 12, 2026

The [first integration run](https://github.com/CBaranowski1/Lumen-Technologies/actions/runs/49033942244) used the pinned model and llama.cpp b13171 on a Linux CPU. It fitted 10 examples, selected the fourth epoch with two development examples and reloaded the exported adapter. The maximum absolute difference between observed and predicted target-token logit changes was below 0.000001.

| Two additional worked solutions | Original | Pilot adapter |
| --- | ---: | ---: |
| Next tokens predicted correctly | 36/56 | 37/56 |
| Mean negative log likelihood | 1.5009 | 1.4889 |

At every position, the model saw the correct preceding text. A difference of one token cannot establish improved problem solving. This pilot did not activate an adapter.

## Full verified training track

The [full run](https://github.com/CBaranowski1/Lumen-Technologies/actions/runs/49034871263) fitted the adapter on 3,874 target tokens from 60 solutions and used 842 tokens from the other 12 to choose the epoch. Development loss started at 1.6759, reached 1.5836 after epoch two and rose to 1.7429 by epoch four. The trainer kept epoch two. It verified the native reload with a maximum projection error below 0.000001. The same two additional worked solutions gave 36/56 original and 37/56 adapted next tokens, with mean negative log likelihood changing from 1.5009 to 1.4524.

The subsequent chat-format diagnostic in that run failed. None of the first 45 requests returned a scorable number, so there was no valid comparison. The follow-up used the saved adapter with a SHA-256 check, omitted the chat wrapper and closed the reasoning block before numeric decoding. It did not repeat training.

| File | SHA-256 |
| --- | --- |
| Original Q4_K_M | `e5af2a09952a692de0b534f4bbc9569f5a60efb4cf0928aa0d745f43c01081fa` |
| Worked examples | `58ece49c607bdb10250f1fda94bacf8b36df36c07eb2db2f4836e048dfae78b7` |
| Verified split | `e97b80aeb498dae3028192ea4f489a72b38e1a581698f6eaba9b71dc704c5a20` |
| Experimental adapter | `ea6278ede9e24ecc261ba97e8d71fac91b11382d844a3dc9219c37478a28cec9` |

## Comparing generated answers

The [paired test](../stem/quick_compare.py) loads fresh servers, checks the active adapter and asks for one number per problem. It uses the same 45 questions, fixed seed, temperature zero, eight parallel slots, a decimal grammar and a 24-token output cap for each version. A missing or incomplete result counts as incorrect. The test has no access to a grader during generation. The [normal launch comparison](../stem/evaluate.py) uses a different prompt, allows short worked steps and requires at least two additional correct answers with no regressions. Only that comparison can issue a local launch approval.
