"""CPU-only Qwen final-projection features for the bundled llama.cpp build b13171.

The eval callback copies result_norm before the graph can reuse its storage.
Qwen4's stream mixer reduces its 8192-channel pre-head state to 2048 here.
Do not obtain the final projection input from llama_get_embeddings on Qwen4.
Keep the pinned release binaries and headers in sync when upgrading this module.
"""
import ctypes as C
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import os
import sys

import numpy as np

# Exact release assets, not just llama_version(), which is the same for many builds.
_SHA = {
    "libllama.so": "060f96f1356ad8ac76da8772dce581a18ea74bb622d4b6561419de6dbc97012d",
    "libggml.so": "cfe565e41d23150d9ca766e40f915d1d6e0d8c45bce154ca53a2028dd39c8583",
    "libggml-base.so": "64d9c42e8fa017b300ac9477bbd53fbe67c41c636937b6db213080052e32a73d",
    "libggml-cpu-alderlake.so": "62d1a09859d16a9a59244e552ff676432768c027440410364bb2709e625d0a6f",
    "libggml-cpu-cannonlake.so": "59cfd0f39291da58268b3aaf435cacbf5c5c1bba4b656d2c29843c67811882de",
    "libggml-cpu-cascadelake.so": "60e44834bf7072935480502731b090bd332d0df3734edbee380d0e4e310e0aed",
    "libggml-cpu-cooperlake.so": "ce10d11839b417b78e94903bbb0737a599ab9bfd3191c266aede7393a30a786f",
    "libggml-cpu-haswell.so": "5c8feb7105c4296df4d367a71e61e41ec56cb2a6d73f51bf6501bdefb4968ee6",
    "libggml-cpu-icelake.so": "3116df8589e83d111b30e374608563b1379683724ae8c93da464a3f18b34fbe6",
    "libggml-cpu-ivybridge.so": "54a5f778790836b45243d3906befc5635d6f3c2c148ab6e8288398b123492596",
    "libggml-cpu-piledriver.so": "aa458729170d2c02c7c501a091dc9c2308baa4d4e2f0951751849443266bc270",
    "libggml-cpu-sandybridge.so": "db819bc16aa6bc9270f6837e4675b33461fb02500f6dd6db7b4c3297805f0313",
    "libggml-cpu-sapphirerapids.so": "48e6e1a4ffcdd801c4a0bca09e1b2ad289129564f5147644c009cab629284635",
    "libggml-cpu-skylakex.so": "78d93657664444bf949cf5f86c4accebe61614ffd9f0e71fe896e07b49d88499",
    "libggml-cpu-sse42.so": "c17999f928b9650dc5a915463489abeae2c4d041be620509b178a3e16582c785",
    "libggml-cpu-x64.so": "177a198f639eb6506705c645669e1c2ee6da937bc7ebc35216b559b1d502243c",
    "libggml-cpu-zen4.so": "c91d5a788759563f1e8cd25add88c9a16b86480d86d789edb68df8faf60df501",
    "llama.dll": "487bdf111f932819f892907f4b66c0dac21a4bb8380374ed1f42b931cecd10c2",
    "ggml.dll": "5287c4d70ff6b95af6fa4404657f4ecd703090b22d37edf84c3cb03860239a55",
    "ggml-base.dll": "98b61e5f1fa447c1805d7599ab1ddcccd70251c82079d5c3f27f7fbef0a7cac9",
    "libomp.dll": "1e4222f195d84e7355109d778e751dfe3c085e42c947f7fe3d7853181329dd40",
    "ggml-cpu-alderlake.dll": "a549250affa980778027b7111c26324e6e68e53caf3c57ca28e32f6b97c07686",
    "ggml-cpu-cannonlake.dll": "906ba35ce7df2ab5b47a387229c1ebc69caaf5d1d025ddcdf8f8abeac6dd5740",
    "ggml-cpu-cascadelake.dll": "b8d527157d9e842aba89430868cd6b6d27b24cc2a6d30fdf56cba7761ef214ba",
    "ggml-cpu-cooperlake.dll": "a1c0213789442dcf66f43755a73bcbc42354adef2a545de2b5fb38c2d9c0c508",
    "ggml-cpu-haswell.dll": "e1be941ade1082d8b04b3aedc382348d9be19ce0d21f505c12596bc9d200670d",
    "ggml-cpu-icelake.dll": "94ec674c20a8cae73b556791fdcf557a9d801de0c7575c51a1dc92c2e057050a",
    "ggml-cpu-ivybridge.dll": "0ad30830ba11692cbc985875037a1600b892aec90380782e71430f5c3157e17f",
    "ggml-cpu-piledriver.dll": "b6904559a6e1cd644557bd0e6047aa88f1fa3105c9de74c058461e6929f00aac",
    "ggml-cpu-sandybridge.dll": "6ca06a8b28d010af5880e3ee9f7214974281b79f94de7aaf562ac5ca3d602fd5",
    "ggml-cpu-sapphirerapids.dll": "8e24c7977d6252b2271c9f27c286817241546c9654d4d60020d470fd8fbedb5c",
    "ggml-cpu-skylakex.dll": "cae807d6d236aa286a7a4f1a6f8a411c4774561d2f3057308fd47d16d6d70acf",
    "ggml-cpu-sse42.dll": "20529e3d659ec44e8edb0f577788e6f264d04a35a17b7bbafd0ecf8f583079f1",
    "ggml-cpu-x64.dll": "fd4957f8306ae6fbf67282a1cad9ba0cd9a74630e7763f1296a85d8931e7bfa8",
    "ggml-cpu-zen4.dll": "b64fe9d85be2c679e486901a8149afee27fbbaa636b49f540908c91d5f3c30bc",
}
I, U, F, B, V, S, Z = C.c_int32, C.c_uint32, C.c_float, C.c_bool, C.c_void_p, C.c_char_p, C.c_size_t
PI, PF = C.POINTER(I), C.POINTER(F)
EVAL = C.CFUNCTYPE(B, V, B, V)
LIMIT, BATCH, K = 512, 64, 32


def fields(ctype, keys):
    return [(field, ctype) for field in keys.split()]


# b13171/include/llama.h. C enums have the same size/alignment as int32.
class ModelParams(C.Structure):
    _fields_ = (fields(V, "devices tensor_buft_overrides") +
                fields(I, "n_gpu_layers split_mode load_mode lazy_mode main_gpu") +
                fields(V, "tensor_split progress_callback progress_callback_user_data kv_overrides") +
                fields(B, "vocab_only check_tensors use_extra_bufts no_host no_alloc load_mtp"))


class ContextParams(C.Structure):
    _fields_ = (fields(U, "n_ctx n_batch n_ubatch n_seq_max n_rs_seq n_outputs_max n_outputs_max_per_seq") +
                fields(I, "n_threads n_threads_batch ctx_type rope_scaling_type pooling_type attention_type flash_attn_type") +
                fields(F, "rope_freq_base rope_freq_scale yarn_ext_factor yarn_attn_factor yarn_beta_fast yarn_beta_slow") +
                [("yarn_orig_ctx", U), ("cb_eval", EVAL), ("cb_eval_user_data", V)] +
                fields(I, "type_k type_v") + [("moe_cache_size", Z), ("moe_cache_cpu_share", F)] +
                fields(V, "abort_callback abort_callback_data") +
                fields(B, "embeddings offload_kqv no_perf op_offload swa_full kv_unified") +
                [("samplers", V), ("n_samplers", Z), ("ctx_other", V)])


class Batch(C.Structure):
    _fields_ = [("n_tokens", I), ("token", PI), ("embd", PF), ("pos", PI),
                ("n_seq_id", PI), ("seq_id", C.POINTER(PI)), ("logits", C.POINTER(C.c_int8))]


def _bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype = result
    fn.argtypes = args
    return fn


def _check(file):
    if not file.is_file() or sha256(file.read_bytes()).hexdigest() != _SHA.get(file.name):
        raise RuntimeError(f"Expected unmodified llama.cpp b13171 x64 runtime file {file.name}.")
    return str(file)


@lru_cache(maxsize=1)
def _runtime(directory):
    windows = sys.platform == "win32"
    if not (windows or sys.platform == "linux") or C.sizeof(V) != 8:
        raise RuntimeError("Feature extraction requires 64-bit Windows or Linux x64.")
    # Layout cross-checked with sizeof/offsetof on the original C headers.
    layout = (C.sizeof(ModelParams), C.sizeof(ContextParams), C.sizeof(Batch),
              ModelParams.vocab_only.offset, ContextParams.cb_eval.offset,
              ContextParams.embeddings.offset, ContextParams.ctx_other.offset)
    if layout != (80, 176, 56, 72, 88, 144, 168):
        raise RuntimeError("Unsupported Python ctypes ABI.")
    path = Path(directory)
    names = ["ggml-base.dll", "ggml.dll", "llama.dll"] if windows else [
        "libggml-base.so", "libggml.so", "libllama.so"]
    paths = [_check(path / n) for n in names]
    if windows:
        _check(path / "libomp.dll")
    dll_dir = os.add_dll_directory(directory) if windows else None
    try:
        base, registry, lib = [C.CDLL(p) for p in paths]
        if _bind(lib, "llama_version", S)() != b"1.1.1-dev":
            raise RuntimeError("Incompatible llama.cpp version.")
        # Mirror the release backend selection, but never open GPU or RPC plugins.
        best = (0, "")
        pattern = "ggml-cpu-*.dll" if windows else "libggml-cpu-*.so"
        for file in sorted(path.glob(pattern)):
            if file.name not in _SHA:
                continue
            dll = C.CDLL(_check(file))
            score = _bind(dll, "ggml_backend_score", I)()
            if score > best[0]:
                best = (score, str(file))
        load = _bind(registry, "ggml_backend_load", V, S)
        if not best[0] or not load(best[1].encode("utf-8")):
            raise RuntimeError("No supported b13171 CPU backend in the runtime folder.")
        _bind(lib, "llama_backend_init", None)()
    finally:
        if dll_dir:
            dll_dir.close()
    for name, result, args in (
        ("llama_log_get", None, (C.POINTER(V), C.POINTER(V))),
        ("llama_log_set", None, (V, V)),
        ("llama_model_default_params", ModelParams, ()),
        ("llama_context_default_params", ContextParams, ()),
        ("llama_model_load_from_file", V, (S, ModelParams)),
        ("llama_model_free", None, (V,)), ("llama_free", None, (V,)),
        ("llama_model_get_vocab", V, (V,)), ("llama_vocab_n_tokens", I, (V,)),
        ("llama_model_n_embd", I, (V,)), ("llama_model_n_embd_out", I, (V,)),
        ("llama_model_meta_val_str", I, (V, S, V, Z)),
        ("llama_init_from_model", V, (V, ContextParams)),
        ("llama_adapter_lora_init", V, (V, S)),
        ("llama_set_adapters_lora", I, (V, C.POINTER(V), Z, PF)),
        ("llama_get_memory", V, (V,)), ("llama_memory_clear", None, (V, B)),
        ("llama_tokenize", I, (V, S, I, PI, I, B, B)),
        ("llama_decode", I, (V, Batch)), ("llama_get_logits", PF, (V,)),
        ("llama_get_embeddings", PF, (V,)),
    ):
        _bind(lib, name, result, *args)
    for name, result in [("ggml_get_name", S), ("ggml_nrows", C.c_int64),
                         ("ggml_nbytes", Z), ("ggml_is_contiguous", B), ("ggml_get_data", PF)]:
        _bind(base, name, result, V)
    return lib, base, registry


@C.CFUNCTYPE(None, I, S, V)
def _warnings(level, message, _):
    if level in (3, 4) and message:
        try:
            sys.stderr.write(message.decode("utf-8", errors="replace"))
        except (OSError, ValueError, AttributeError):
            pass


@contextmanager
def _quiet_init(lib):
    # The release build otherwise dumps metadata, tokenizer details and all
    # graph nodes during each load. Restore the original logger immediately.
    previous, data = V(), V()
    lib.llama_log_get(C.byref(previous), C.byref(data))
    lib.llama_log_set(_warnings, None)
    try:
        yield
    finally:
        lib.llama_log_set(previous, data)


class Features:
    """Open one trusted local GGUF, then call sample sequentially inside a with block."""

    def __init__(self, model_path, runtime_dir, threads=12):
        self.path = Path(model_path).resolve()
        self.directory = str(Path(runtime_dir).resolve())
        self.threads = max(1, min(128, int(threads)))
        self.model = self.ctx = None

    def __enter__(self):
        if self.model:
            raise RuntimeError("The model is already open.")
        if not self.path.is_file():
            raise FileNotFoundError(self.path)
        lib, self.base, self.registry = _runtime(self.directory)
        self.lib = lib
        params = lib.llama_model_default_params()
        params.n_gpu_layers = 0
        params.load_mode = 1  # LLAMA_LOAD_MODE_MMAP
        params.lazy_mode = 2  # read marked embedding tables on demand
        params.use_extra_bufts = False
        params.load_mtp = False
        with _quiet_init(lib):
            self.model = lib.llama_model_load_from_file(str(self.path).encode("utf-8"), params)
            if not self.model:
                raise RuntimeError("The CPU runtime could not load the GGUF.")
            try:
                return self._open_context(lib)
            except BaseException:
                self.close()
                raise

    def _open_context(self, lib):
        arch = C.create_string_buffer(128)
        lib.llama_model_meta_val_str(self.model, b"general.architecture", arch, C.sizeof(arch))
        self.arch = arch.value.decode("utf-8")
        if self.arch not in ("qwen3", "qwen4exp"):
            raise ValueError(f"Expected qwen4exp or qwen3, got {self.arch}.")
        self.vocab = lib.llama_model_get_vocab(self.model)
        self.vocab_size = lib.llama_vocab_n_tokens(self.vocab)
        self.width = lib.llama_model_n_embd(self.model)
        if self.vocab_size < K or not self.width:
            raise ValueError("Missing vocabulary or output dimensions.")
        self._compare = (self.arch == "qwen3" and self.width == lib.llama_model_n_embd_out(self.model))
        self._captured = []
        self._callback_error = None
        self._callback = EVAL(self._eval)
        cp = lib.llama_context_default_params()
        cp.n_ctx, cp.n_batch, cp.n_ubatch, cp.n_seq_max = LIMIT, BATCH, BATCH, 1
        cp.n_threads = cp.n_threads_batch = self.threads
        cp.embeddings = self._compare
        cp.pooling_type = cp.attention_type = 0  # no pooling, causal attention
        cp.offload_kqv = cp.op_offload = False
        cp.cb_eval = self._callback
        self.ctx = lib.llama_init_from_model(self.model, cp)
        if not self.ctx:
            raise RuntimeError("Could not initialize the CPU inference context.")
        self.memory = lib.llama_get_memory(self.ctx)
        if not self.memory:
            raise RuntimeError("No causal memory available.")
        return self

    def close(self):
        if self.ctx:
            with _quiet_init(self.lib):
                self.lib.llama_free(self.ctx)
            self.ctx = None
        if self.model:
            self.lib.llama_model_free(self.model)
            self.model = None
        self._callback = None
        self._captured = []

    def __exit__(self, *_):
        self.close()

    def activate(self, path):
        """Apply one local adapter at unit scale. The model owns its lifetime."""
        if not self.ctx:
            raise RuntimeError("Open Features in a with statement first.")
        adapter = self.lib.llama_adapter_lora_init(self.model, str(Path(path).resolve()).encode("utf-8"))
        if not adapter:
            raise RuntimeError("llama.cpp rejected the exported LoRA.")
        if self.lib.llama_set_adapters_lora(self.ctx, (V * 1)(adapter), 1, (F * 1)(1.0)):
            raise RuntimeError("llama.cpp failed to activate the exported LoRA.")

    def _eval(self, tensor, ask, user_data):
        # Never let Python exceptions cross a C callback boundary.
        try:
            if ask:
                name = self.base.ggml_get_name(tensor)
                # In the smoke model, LLAMA_POOLING_TYPE_NONE aliases t_embd
                # and renames it when extraction of embeddings is also enabled.
                return name == b"result_norm" or (self._compare and name == b"result_embd_pooled")
            rows = self.base.ggml_nrows(tensor)
            if (not 0 < rows <= BATCH or C.c_int32.from_address(tensor).value != 0 or
                    not self.base.ggml_is_contiguous(tensor) or
                    self.base.ggml_nbytes(tensor) != rows * self.width * 4):
                raise RuntimeError("Unexpected result_norm shape, type or layout.")
            data = self.base.ggml_get_data(tensor)
            if not data:
                raise RuntimeError("No host-accessible result_norm data.")
            self._captured.append(np.ctypeslib.as_array(data, (rows, self.width)).copy())
            return True
        except BaseException as exc:
            self._callback_error = exc
            return False

    def _tokens(self, text, special=False):
        data = text.encode("utf-8")
        if len(data) > 65536:
            raise ValueError("Text is too long for a training example.")
        buf = (I * max(1, len(data) + 4))()
        n = self.lib.llama_tokenize(self.vocab, data, len(data), buf, len(buf), False, special)
        if n < 0:
            raise ValueError("Tokenization failed.")
        return list(buf[:n])

    def sample(self, question, answer, *, audit=False):
        """Return [answer tokens, width], [answer tokens, 32] IDs and matching raw logits.

        Each feature is computed *before* its target token. Column 0 is the target
        and the next 31 columns are its highest-logit distinct alternatives.
        Long examples are rejected to avoid silently clipping solutions.
        With audit=True also return per-token negative log likelihood over the
        entire vocabulary, so different top-31 sets can be compared fairly.
        """
        if not self.ctx:
            raise RuntimeError("Open Features in a with statement first.")
        if not question.strip() or not answer.strip():
            raise ValueError("Provide both a question and a worked answer.")
        prefix = self._tokens("<|im_start|>user\n", True) + self._tokens(question.strip())
        prefix += self._tokens("<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", True)
        if len(prefix) >= LIMIT:
            raise ValueError("Question exceeds the 512-token feature context.")
        targets = self._tokens(answer.strip())
        if len(prefix) + len(targets) > LIMIT:
            raise ValueError("Worked solution exceeds the 512-token feature context.")
        if not targets:
            raise ValueError("No answer tokens.")
        inputs = prefix + targets[:-1]
        offset = len(prefix) - 1
        X = np.empty((len(targets), self.width), dtype=np.float32)
        candidates = np.empty((len(targets), K), dtype=np.int32)
        scores = np.empty((len(targets), K), dtype=np.float32)
        if audit:
            nll = np.empty(len(targets), dtype=np.float64)
        self.lib.llama_memory_clear(self.memory, True)
        for start in range(0, len(inputs), BATCH):
            part = inputs[start:start + BATCH]
            count = len(part)
            # On Qwen3, obtain all rows to cross-check against llama's embedding API.
            first = min(count, max(0, offset - start))
            emit = 0 if self._compare else min(first, count - 1)
            flags = (C.c_int8 * count)(*([0] * emit + [1] * (count - emit)))
            batch = Batch(count, (I * count)(*part), None, None, None, None, flags)
            self._captured = []
            self._callback_error = None
            rc = self.lib.llama_decode(self.ctx, batch)
            if self._callback_error:
                raise self._callback_error
            if rc:
                raise RuntimeError(f"llama_decode failed ({rc}).")
            pointer = self.lib.llama_get_logits(self.ctx)
            rows = count - emit
            if not pointer or not self._captured:
                raise RuntimeError("No result_norm or logits returned from the graph.")
            norm = np.concatenate(self._captured, axis=0)
            if norm.shape != (rows, self.width) or not np.isfinite(norm).all():
                raise RuntimeError(f"Invalid result_norm activations {norm.shape}, expected {(rows, self.width)}.")
            if self._compare:
                ptr = self.lib.llama_get_embeddings(self.ctx)
                if not ptr or not np.array_equal(norm, np.ctypeslib.as_array(ptr, norm.shape)):
                    raise RuntimeError("Qwen3 result_norm did not match graph embeddings.")
            if first == count:
                continue
            logits = np.ctypeslib.as_array(pointer, (rows, self.vocab_size))
            dest = start + first - offset
            X[dest:dest + count - first] = norm[first - emit:]
            for j, row in enumerate(logits[first - emit:], dest):
                if not np.isfinite(row).all():
                    raise RuntimeError("Non-finite logits. Check the local base model.")
                top = np.argpartition(row, self.vocab_size - K)[-K:]
                top = top[np.argsort(row[top])[::-1]]
                candidates[j, 0] = targets[j]
                candidates[j, 1:] = top[top != targets[j]][:K - 1]
                scores[j] = row[candidates[j]]
                if audit:
                    peak = row[top[0]]
                    nll[j] = float(peak - scores[j, 0]) + np.log(np.exp(row - peak).sum(dtype=np.float64))
        if not np.any(X) or not np.any(scores):
            raise RuntimeError("Empty output. A complete model with real weights is required.")
        return (X, candidates, scores, nll) if audit else (X, candidates, scores)
