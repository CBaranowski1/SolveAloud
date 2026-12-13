"""Optional, reversible PEFT training for one pinned Qwen4 checkpoint. See TRAIN.md."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import solvealoud_paths as paths

REPO = "OBLITERATUS/Qwen4-35B-A3B-OBLITERATED"
REV = "f0e908ccd78b6138c1282bf95c45c3750c72a148"
INDEX = "model.safetensors.index.json"
VOCAB_FILE = "tokenizer-compat/tokenizer.json"
SMALL = {
    "config.json": "a90841e170467bb35177c7eff0c9221b1383bb514d40fccbcf38fcf10849ac6c",
    INDEX: "f7d6fce8d439bbb55a27945f527e941a44c546fbb5f6b6fef6dbd97ecd3da334",
    VOCAB_FILE: "acfb8b5f1aefe5b6705cb33f4bd82e0525efcd6c26658f26a15397696983262e",
}
WEIGHTS = {
    "model-00001-of-00003.safetensors": "31a18b17562e0f8d0ff0848565982cff246e7fa599ec42337a88d17856f169a2",
    "model-00002-of-00003.safetensors": "707000611f1502cd9ae15306bc1cdfeba84003d8ac986d29c91df961dbd1ab14",
    "model-00003-of-00003.safetensors": "45728fa3524d2878c6c67377551d88ba09f56ba6ca88664dd3f0933a7a708849",
}
RANK, ALPHA = 8, 16
PLE = "model.language_model.layers.1.ple.ple_embedding.ngram_embedding"
PROJECTIONS = {"v_proj": "attn_v", "o_proj": "attn_output"}
ADAPTER = HERE / "candidate-peft"
CANDIDATE = HERE / "candidate.gguf"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate(base, assets):
    for name, expected in assets.items():
        print("Checking", name, flush=True)
        check(sha(base / name) == expected, f"Wrong digest for {name}. Check the pinned revision.")


def fetch(base, weights):
    from huggingface_hub import snapshot_download

    names = SMALL | WEIGHTS if weights else SMALL
    base.mkdir(parents=True, exist_ok=True)
    missing = [name for name in names if not (base / name).exists()]
    # Only this explicit command uses the network. Exclude custom Python and GGUFs.
    if missing:
        snapshot_download(
            repo_id=REPO,
            revision=REV,
            local_dir=base,
            allow_patterns=missing,
            max_workers=1,
            token=False,
        )
    validate(base, names)


def examples(path, base, limit):
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(base / VOCAB_FILE))
    tokenizer.no_padding()
    tokenizer.no_truncation()

    def enc(s):
        return tokenizer.encode(s, add_special_tokens=False).ids

    check(enc("<|im_end|>") == [248046], "Unexpected tokenizer.")
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        item = json.loads(line)
        for key in ("question", "answer", "domain"):
            s = item[key]
            check(
                isinstance(s, str)
                and s.strip()
                and not any(mark in s for mark in ("<|", "<think>", "</think>")),
                f"Invalid {key}, line {n}.",
            )
        prefix = (
            "<|im_start|>system\nYou are a STEM tutor. Explain each step and check the result."
            "<|im_end|>\n<|im_start|>user\n"
            + item["question"].strip()
            + "<|im_end|>\n<|im_start|>assistant\n<think>\n</think>\n\n"
        )
        prompt = enc(prefix)
        answer = enc(item["answer"].strip() + "<|im_end|>")
        check(
            len(prompt) + len(answer) <= limit,
            f"Example {n} exceeds --tokens {limit}. No examples truncated.",
        )
        rows.append((prompt, answer))
    check(rows, "No training examples.")
    print(f"{len(rows)} examples. Longest sequence {max(len(p) + len(a) for p, a in rows)} tokens.")
    return rows


def targets(config):
    c = config.text_config
    layers = [i for i, t in enumerate(c.layer_types) if t == "indexed_attention"][-2:]
    check(len(layers) == 2, "Expected two late indexed-attention blocks.")
    expected = {}
    for i in layers:
        for short, gg in PROJECTIONS.items():
            name = f"model.language_model.layers.{i}.self_attn.{short}"
            shape = (
                (c.hidden_size, c.num_key_value_heads * c.head_dim)
                if short == "v_proj"
                else (c.num_attention_heads * c.head_dim, c.hidden_size)
            )
            expected[name] = (f"blk.{i}.{gg}.weight", shape)
    return expected


def config_for(base):
    from transformers import Qwen4MoeConfig

    validate(base, SMALL)
    cfg = Qwen4MoeConfig.from_dict(json.loads((base / "config.json").read_text()))
    check(cfg.model_type == "qwen4_moe", "Wrong model family.")
    cfg._name_or_path = REPO
    return cfg


def skeleton(cfg):
    import torch
    from transformers import Qwen4MoeForConditionalGeneration

    cfg._attn_implementation = "eager"
    cfg._experts_implementation = "eager"
    with torch.device("meta"):
        model = Qwen4MoeForConditionalGeneration(cfg)
    for name, (_, dims) in targets(cfg).items():
        layer = model.get_submodule(name)
        check((layer.in_features, layer.out_features) == dims, f"Unexpected dimensions for {name}")
    return model


def verify_index(model, index):
    count = model.config.text_config.split_ngram_parts
    expected = set(model.state_dict()) - {PLE + ".weight"}
    expected.update(f"{PLE}.shard_{i}.weight" for i in range(count))
    check(
        set(index) == expected, f"Unexpected checkpoint keys: {sorted(set(index) ^ expected)[:4]}"
    )
    print(f"Matched {len(expected)} checkpoint keys, including {count} n-gram shards.")


def mapped_model(model, base, index, device):
    """Load BF16 weights without concatenating the 41 GB frozen n-gram table."""
    import torch
    from safetensors import safe_open

    class PagedRows(torch.nn.Module):
        def __init__(self, shards, shape):
            super().__init__()
            self.shards = shards
            self.width = shape[1]
            check(
                all(s.shape[1] == self.width for s in shards)
                and sum(len(s) for s in shards) == shape[0],
                "Unexpected n-gram shape.",
            )
            self.ends = torch.tensor([len(s) for s in shards]).cumsum(0)

        @property
        def weight(self):
            # Qwen4MoeTextNGramEmbedding queries the device of this frozen lookup.
            return self.shards[0]

        def forward(self, ids):
            flat = ids.flatten()
            which = torch.bucketize(flat, self.ends, right=True)
            result = self.weight.new_empty((flat.numel(), self.width))
            for i in which.unique().tolist():
                mask = which == i
                result[mask] = self.shards[i][flat[mask] - (self.ends[i - 1] if i else 0)]
            return result.view(*ids.shape, self.width)

    tensors = {}
    for shard in sorted(set(index.values())):
        with safe_open(base / shard, framework="pt", device="cpu", backend="mmap") as src:
            check(
                set(src.keys()) == {k for k, v in index.items() if v == shard},
                "Inconsistent shard index.",
            )
            tensors.update({k: src.get_tensor(k) for k in src.keys()})
    cfg = model.config
    rows = [
        tensors.pop(f"{PLE}.shard_{i}.weight") for i in range(cfg.text_config.split_ngram_parts)
    ]
    shape = model.get_submodule(PLE).weight.shape
    model.set_submodule(PLE, PagedRows(rows, shape))
    # assign=True preserves the memory mappings. No copies or casting of the full model.
    model.load_state_dict(tensors, strict=True, assign=True)
    for stack in (model.model.visual, model.model.language_model):
        stack.rotary_emb = type(stack.rotary_emb)(stack.config)
    model.requires_grad_(False)
    check(
        not any(x.is_meta for x in (*model.parameters(), *model.buffers())),
        "Unloaded parameter or buffer.",
    )
    if device == "cuda":
        # The PLE rows and their offsets are ordinary CPU attributes, as intended.
        model.to(device)
    return model


def fit(model, rows, device, output, epochs=1, lr=0.0001, steps=None):
    import torch
    from peft import LoraConfig, get_peft_model

    config = LoraConfig(
        r=RANK,
        lora_alpha=ALPHA,
        target_modules=list(targets(model.config)),
        lora_dropout=0.0,
        bias="none",
        init_lora_weights=True,
        revision=REV,
    )
    trained = get_peft_model(model, config)
    trained.train()
    params = [p for p in trained.parameters() if p.requires_grad]
    check(
        len(params) == 2 * len(targets(model.config))
        and all(".lora_" in k for k, p in trained.named_parameters() if p.requires_grad),
        "Unexpected trainable keys.",
    )
    optimizer = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    print("Trainable parameters", sum(p.numel() for p in params), flush=True)
    rng = random.Random(471)
    count = 0
    for _ in range(epochs):
        rng.shuffle(rows)
        for prompt, answer in rows:
            optimizer.zero_grad(set_to_none=True)
            # Last prompt position predicts answer[0]. No prompt or padding labels enter CE.
            inputs = torch.tensor([prompt + answer[:-1]], device=device)
            labels = torch.tensor(answer, device=device)
            logits = trained(input_ids=inputs, use_cache=False, logits_to_keep=len(answer)).logits
            loss = torch.nn.functional.cross_entropy(logits[0].float(), labels)
            check(torch.isfinite(loss).item(), "Non-finite loss.")
            loss.backward()
            norm = torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
            check(norm.item() > 0, "Zero gradient.")
            optimizer.step()
            count += 1
            if count == 1 or count % 10 == 0:
                print(f"Update {count}, answer loss {loss.item():.4f}", flush=True)
            del logits, loss
            if steps and count >= steps:
                break
        if steps and count >= steps:
            break
    output.mkdir(exist_ok=False)
    trained.save_pretrained(output, safe_serialization=True, save_embedding_layers=False)
    return count


def export(src, dest, cfg):
    """Write vanilla llama.cpp LoRA pairs. Only untransformed dense V/O projections are permitted."""
    import gguf
    import numpy as np
    from safetensors.torch import load_file

    meta = json.loads((src / "adapter_config.json").read_text())
    if cfg.text_config.num_hidden_layers == 40:
        check(
            meta.get("base_model_name_or_path") == REPO and meta.get("revision") == REV,
            "This adapter was trained on another base or revision.",
        )
    check(
        meta["peft_type"] == "LORA"
        and meta["r"] == RANK
        and meta["lora_alpha"] == ALPHA
        and not meta.get("use_dora")
        and not meta.get("use_rslora")
        and not meta.get("alpha_pattern")
        and not meta.get("rank_pattern"),
        "Unsupported adapter config.",
    )
    weights = load_file(src / "adapter_model.safetensors")
    data = {}
    for name, (ggname, (n_in, n_out)) in targets(cfg).items():
        for letter, expected in [("A", (RANK, n_in)), ("B", (n_out, RANK))]:
            key = f"base_model.model.{name}.lora_{letter}.weight"
            array = weights.pop(key).float().numpy().astype(np.float16)
            check(
                array.shape == expected and np.isfinite(array).all() and np.any(array),
                f"Invalid or unchanged adapter matrix {key}.",
            )
            data[ggname + ".lora_" + letter.lower()] = np.ascontiguousarray(array)
    check(not weights, "Extra adapter tensors detected.")
    check(not dest.exists(), f"Archive {dest} before exporting another candidate.")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        path = Path(tmp) / "out.gguf"
        writer = gguf.GGUFWriter(path, "qwen4exp")
        writer.add_type(gguf.GGUFType.ADAPTER)
        writer.add_string(gguf.Keys.Adapter.TYPE, "lora")
        writer.add_float32(gguf.Keys.Adapter.LORA_ALPHA, float(ALPHA))
        for k, v in data.items():
            writer.add_tensor(k, v)
        writer.write_header_to_file()
        writer.write_kv_data_to_file()
        writer.write_tensors_to_file()
        writer.close()
        reader = gguf.GGUFReader(path)
        check(
            len(reader.tensors) == len(data)
            and all(np.array_equal(t.data, data[t.name]) for t in reader.tensors),
            "GGUF readback failed.",
        )
        del reader
        with path.open("rb") as incoming, dest.open("xb") as out:
            shutil.copyfileobj(incoming, out)
    print(f"Exported {dest.name}. SHA-256 {sha(dest)}")


def smoke():
    """Test real Qwen4Moe and PEFT code on small random data, never publish these weights."""
    import torch
    from safetensors.torch import save_file
    from transformers import Qwen4MoeConfig, Qwen4MoeForConditionalGeneration

    torch.set_num_threads(2)
    cfg = Qwen4MoeConfig(
        text_config=dict(
            vocab_size=256,
            hidden_size=64,
            head_dim=32,
            hc_count=2,
            hc_lowrank=8,
            num_attention_heads=2,
            num_key_value_heads=1,
            num_hidden_layers=8,
            linear_key_head_dim=16,
            linear_value_head_dim=16,
            linear_num_key_heads=2,
            linear_num_value_heads=2,
            moe_intermediate_size=32,
            shared_expert_intermediate_size=32,
            num_experts=2,
            num_experts_per_tok=1,
            eos_token_id=2,
            indexer_head_dim=16,
            indexer_budget=32,
            indexer_n_heads=2,
            ngram_vocab_size_base=256,
            split_ngram_parts=2,
            ple_layer_ids=[2],
            heads_per_ngram=2,
            rope_parameters=dict(
                rope_type="default",
                rope_theta=10000.0,
                partial_rotary_factor=0.25,
                mrope_section=[2, 1, 1],
                mrope_interleaved=True,
            ),
        ),
        vision_config=dict(
            depth=1, hidden_size=64, intermediate_size=64, num_heads=2, out_hidden_size=64
        ),
    )
    cfg._attn_implementation = cfg._experts_implementation = "eager"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ref = Qwen4MoeForConditionalGeneration(cfg).bfloat16().eval()
        state = ref.state_dict()
        for i, shard in enumerate(state.pop(PLE + ".weight").chunk(2)):
            state[f"{PLE}.shard_{i}.weight"] = shard.clone()
        save_file(state, tmp / "model.safetensors")
        index = dict.fromkeys(state, "model.safetensors")
        model = skeleton(cfg)
        verify_index(model, index)
        model = mapped_model(model, tmp, index, "cpu").eval()
        x = torch.tensor([[12, 52, 6, 5, 7]])
        with torch.no_grad():
            torch.testing.assert_close(
                model(x, use_cache=False).logits,
                ref(x, use_cache=False).logits,
                rtol=0.02,
                atol=0.005,
            )
        fit(model, [([12, 52, 6], [5, 7, 2])], "cpu", tmp / "adapter")
        export(tmp / "adapter", tmp / "toy.gguf", cfg)
    print("Synthetic smoke test passed. All test weights discarded.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["smoke", "metadata", "check", "download", "train", "export"])
    p.add_argument("--base", type=Path, default=paths.training_cache(REV))
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--data", type=Path, default=HERE / "train.jsonl")
    p.add_argument("--epochs", type=int, default=1)
    p.add_argument("--tokens", type=int, default=512)
    p.add_argument("--steps", type=int, help="Optional maximum number of optimizer updates")
    p.add_argument("--lr", type=float, default=1e-4)
    opt = p.parse_args()
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    if opt.action in ("download", "metadata"):
        return fetch(opt.base, opt.action == "download")
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch

    torch.manual_seed(471)
    if opt.action == "smoke":
        return smoke()
    cfg = config_for(opt.base)
    if opt.action == "export":
        return export(ADAPTER, CANDIDATE, cfg)
    check(
        opt.epochs > 0
        and opt.tokens > 0
        and (opt.steps is None or opt.steps > 0)
        and math.isfinite(opt.lr)
        and opt.lr > 0,
        "Invalid training settings.",
    )
    rows = examples(opt.data, opt.base, opt.tokens)
    model = skeleton(cfg)
    index = json.loads((opt.base / INDEX).read_text())["weight_map"]
    verify_index(model, index)
    if opt.action == "check":
        print("Metadata and input check passed. No model weights loaded.")
        return
    check(
        not CANDIDATE.exists() and not ADAPTER.exists(),
        "Archive the previous candidate and PEFT folder first.",
    )
    if opt.device == "cuda":
        check(
            torch.cuda.is_available() and torch.cuda.is_bf16_supported(),
            "A BF16 accelerator is required.",
        )
        check(
            torch.cuda.mem_get_info()[0] >= 75 * 1024**3,
            "Need substantial free device memory. Use CPU mode.",
        )
    validate(opt.base, WEIGHTS)
    model = mapped_model(model, opt.base, index, opt.device)
    n = fit(model, rows, opt.device, ADAPTER, opt.epochs, opt.lr, opt.steps)
    (ADAPTER / "run.json").write_text(
        json.dumps(
            dict(
                base=REPO,
                revision=REV,
                data_sha256=sha(opt.data),
                updates=n,
                seed=471,
                lr=opt.lr,
                rank=RANK,
                alpha=ALPHA,
            ),
            indent=2,
        )
    )
    export(ADAPTER, CANDIDATE, cfg)


if __name__ == "__main__":
    main()
