# Qwen4 model for SolveAloud

SolveAloud uses the Q4_K_M GGUF from [OBLITERATUS/Qwen4-35B-A3B-OBLITERATED](https://huggingface.co/OBLITERATUS/Qwen4-35B-A3B-OBLITERATED). The model publisher lists Apache 2.0 terms. Review the [model card](https://huggingface.co/OBLITERATUS/Qwen4-35B-A3B-OBLITERATED) before use. The publisher modified refusal behavior. Treat responses as unverified, particularly for technical advice.

The complete inference weights are hosted on Hugging Face. [Download the exact 35.52 GB model](https://huggingface.co/OBLITERATUS/Qwen4-35B-A3B-OBLITERATED/resolve/f0e908ccd78b6138c1282bf95c45c3750c72a148/gguf/Qwen4-35B-A3B-OBLITERATED-Q4_K_M.gguf) or run the downloader below. The small [manifest](manifest.json) records the immutable revision, byte length and SHA-256. GitHub does not contain a second copy of these weights.

## Download before connecting the headset

The standard setup already offers the download. To prepare it separately, run `Download-Model.cmd` on Windows after preparing the runtime. With Python 3.11+ installed, run this in the project root on any platform.

```sh
python3 start_tutor.py --download-only
```

Allow at least 40 GB of free space in your home directory. Confirm the download at the prompt. To resume a partial transfer or verify an existing copy, run the command again. SolveAloud checks the entire file before using it. If a checksum fails, move the bad file aside before restarting.

New downloads default to `~/SolveAloud/models`. The launcher also checks `~/Lumen/models` for a private local copy or a partial download. For a different disk, supply `--model` with an existing folder or the full destination file path. Use that path again when starting the tutor, or set `SOLVEALOUD_MODEL` in your local environment. The older `LUMEN_MODEL` setting still works when `SOLVEALOUD_MODEL` is unset.

## Training

The [Windows training experiment](../STEM-TUNING.txt) uses this GGUF to fit a separate adapter on the supplied examples. The [tested adapter](../docs/STEM-RESULTS.md) missed a question the original model answered correctly, so the standard launcher keeps the original weights. [Advanced training](../stem/TRAIN.md) optionally retrieves the three BF16 shards listed in the manifest. Those additional files total about 112 GB. The standard installation does not request them.
