# Advanced training with the original Qwen4 weights

This optional experiment trains a separate adapter for the computer tutor. The standard tutor can run without it. Keep the original Q4_K_M file unchanged so you can always switch back. Only use one training method per candidate.

## Check the hardware first

On a desktop with 64 GB RAM, start with the smaller GGUF training workflow in the main guide. The three BF16 training shards in this workflow total **111.93 GB**. Allow about 130 GB of free SSD space in addition to the 35.52 GB inference model and the Python environment.

The CPU path maps the checkpoint files into virtual memory and gathers rows from 128 frozen n-gram shards on demand. That avoids allocating a second contiguous 41 GB embedding table. A 64 GB system may repeatedly read the same pages from the SSD, run very slowly, or run out of memory. Close the tutor server before training. A high-memory workstation with 128 GiB or more system memory and a fast local SSD is preferable. The full run has no measured runtime or guaranteed memory fit.

Use CPU mode as the default. Vulkan inference support does not establish PyTorch training compatibility. An optional single-device BF16 path uses a separately installed, compatible PyTorch accelerator build and `--device cuda`. Its preflight requires at least 75 GiB of free accelerator memory, and actual requirements can be higher. The n-gram lookup remains on CPU. This path has not been tested on an accelerator.

## Prepare a separate Python environment

Run these commands in the extracted project root. Use 64-bit Python 3.12. On Windows, replace the first command with `py -3.12 -m venv .stem-env` and the second with `.stem-env\Scripts\activate.bat` in Command Prompt.

```sh
python3.12 -m venv .stem-env
source .stem-env/bin/activate
python -m pip install torch==2.10.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install transformers==5.27.1 peft==0.22.0 accelerate==1.16.0 safetensors==0.8.0 tokenizers==0.23.3 gguf==0.19.0 huggingface-hub==2.7.0
python stem/train.py smoke
```

The smoke test uses a tiny, randomly initialized Qwen4 mixture-of-experts model. It checks the mapped lookup against the original model, takes one optimizer step, rereads the GGUF matrices, then deletes the temporary files. PyTorch may report slower reference kernels on CPU.

## Validate before committing the disk space

```sh
python stem/train.py metadata
python stem/train.py check
```

The metadata command fetches about 13.5 MB of configuration, index and tokenizer data. The check matches the model layout to all 1,435 keys and tokenizes the training data without downloading model weights. Use `--base PATH` consistently on metadata, check, download, train and export to select another SSD. The default directory is `~/.cache/solvealoud-stem/<revision>`.

Review `stem/train.jsonl` first. Each UTF-8 line must contain a question, worked answer and domain. A custom input can be supplied with `--data PATH` to both check and train. Keep the evaluation questions out of training. The default ceiling is 512 tokens per example including the prompt. Longer examples raise an error. Correct the row or use a larger `--tokens` setting with adequate memory.

## Download and train

Only run the following commands if the full download and memory requirements are acceptable.

```sh
python stem/train.py download
python stem/train.py train --device cpu --epochs 1
```

Only metadata and download contact Hugging Face. They request six pinned data files at most. The trainer verifies SHA-256 hashes and uses the installed Transformers implementation and the compatibility tokenizer. It does not import any model repository Python code or send your training data to a service.

For a full-size, single-update feasibility trial, add `--steps 1` to the training command. This still needs all three weight shards. Archive both outputs before a new run. Each run starts from the frozen base. There is no automatic resume or deployment.

## Test a candidate

The trainer writes the PEFT folder `stem/candidate-peft`, including run metadata, and exports `stem/candidate.gguf`. To repeat conversion if the PEFT folder exists and the GGUF is absent, run `python stem/train.py export`. The script refuses to overwrite an existing candidate.

Run the same held-out questions first without and then with the adapter. Use the main guide's comparison workflow, or start the tutor separately for each pass.

```sh
python start_tutor.py
python start_tutor.py --adapter stem/candidate.gguf
```

Stop the first server before launching the second. For a standalone compatible llama.cpp server, append `--lora stem/candidate.gguf` to the command that loads the exact Q4_K_M base. Keep the prompt, decoding settings and question order fixed. Compare correctness, assumptions, units, explanations and time to first answer. Check some unrelated reading questions for regressions. To roll back, restart without the adapter. A lower training loss cannot establish an accuracy gain.

## Scope and evidence

The [exact checkpoint](https://huggingface.co/OBLITERATUS/Qwen4-35B-A3B-OBLITERATED/tree/f0e908ccd78b6138c1282bf95c45c3750c72a148) is a third-party model. Its publisher describes changes to refusal behavior. Treat answers as unverified, particularly for consequential calculations. Check mathematical work against independent solutions.

The script trains 139,264 parameters using [PEFT LoRA](https://huggingface.co/docs/peft/en/package_reference/lora) with rank 8 and alpha 16. It uses the value and output projections of indexed-attention blocks 35 and 39. The prompt contains an empty reasoning prefix. Cross-entropy applies only to the worked answer and its end token. The original weights, experts, router, vision tower and embedding tables stay frozen.

The exporter handles only these four dense projections. It writes eight FP16 tensors in the `qwen4exp` GGUF adapter format. A synthetic adapter of the exact dimensions loaded successfully against the published model header in llama.cpp. The full BF16 training job and an accuracy comparison require the real weights and have not been run here.
