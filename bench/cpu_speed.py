"""CPU speed of candidate encoder backbones, measured with ONNX Runtime.

Speed depends on the architecture, not on what the weights learned, so public ONNX
exports of each backbone stand in for our future fine-tuned model.

Usage (from the repo root, after `uv sync --frozen --group bench`):
    .venv/bin/python -I bench/cpu_speed.py strip-heads --models-dir .cache/bench-models
    .venv/bin/python -I bench/cpu_speed.py run --models-dir .cache/bench-models \
        --out results/cpu_speed/<machine>.json

`strip-heads` removes the masked-language-model output layer (hidden size x 256,000
vocabulary per token) from the two mmBERT exports. A token classifier does not have
that layer, and it would dominate the timing.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort

# Output of the ModernBERT prediction head (dense + activation + norm), just before
# the vocabulary projection. A token-classification model ends at the same point.
MMBERT_ENCODER_OUTPUT = "/head/norm/Mul_output_0"


@dataclass(frozen=True)
class Model:
    name: str
    shape: str  # layers x hidden size
    precision: str
    path: str  # relative to --models-dir
    max_len: int
    strip_from: str | None = None  # source file whose MLM head is removed to make `path`


MODELS = [
    Model("newmean pii-large", "6 x 384", "4-bit", "newmean-ai__pii-large/onnx/model_q4.onnx", 512),
    Model("multilingual MiniLM-L12 (e5-small)", "12 x 384", "fp32", "Xenova__multilingual-e5-small/onnx/model.onnx", 512),
    Model("multilingual MiniLM-L12 (e5-small)", "12 x 384", "int8", "Xenova__multilingual-e5-small/onnx/model_int8.onnx", 512),
    Model("nym PII (mmBERT-small, 16 layers)", "16 x 384", "fp32", "Wismut__nym-pii-multilingual-small/model.onnx", 8192),
    Model("nym PII (mmBERT-small, 16 layers)", "16 x 384", "int8 emb + fp16 body", "Wismut__nym-pii-multilingual-small/int8/model_int8.onnx", 8192),
    Model("mmBERT-small", "22 x 384", "fp32", "_stripped/mmBERT-small.fp32.onnx", 8192,
          strip_from="onnx-community__mmBERT-small-ONNX/onnx/model.onnx"),
    Model("mmBERT-small", "22 x 384", "int8", "_stripped/mmBERT-small.int8.onnx", 8192,
          strip_from="onnx-community__mmBERT-small-ONNX/onnx/model_int8.onnx"),
    Model("XLM-R-base (e5-base)", "12 x 768", "fp32", "Xenova__multilingual-e5-base/onnx/model.onnx", 512),
    Model("XLM-R-base (e5-base)", "12 x 768", "int8", "Xenova__multilingual-e5-base/onnx/model_int8.onnx", 512),
    Model("mDeBERTa-v3-base", "12 x 768", "fp32", "Xenova__mDeBERTa-v3-base-xnli-multilingual-nli-2mil7/onnx/model.onnx", 512),
    Model("mDeBERTa-v3-base", "12 x 768", "int8", "Xenova__mDeBERTa-v3-base-xnli-multilingual-nli-2mil7/onnx/model_int8.onnx", 512),
    Model("mmBERT-base", "22 x 768", "fp32", "_stripped/mmBERT-base.fp32.onnx", 8192,
          strip_from="onnx-community__mmBERT-base-ONNX/onnx/model.onnx"),
    Model("mmBERT-base", "22 x 768", "int8", "_stripped/mmBERT-base.int8.onnx", 8192,
          strip_from="onnx-community__mmBERT-base-ONNX/onnx/model_int8.onnx"),
]

# Token ids every model's vocabulary contains (the smallest one has 35,298 entries).
TOKEN_ID_LOW, TOKEN_ID_HIGH = 1000, 30000


def strip_heads(models_dir: Path) -> None:
    for model in MODELS:
        if model.strip_from is None:
            continue
        target = models_dir / model.path
        target.parent.mkdir(parents=True, exist_ok=True)
        onnx.utils.extract_model(
            str(models_dir / model.strip_from),
            str(target),
            input_names=["input_ids", "attention_mask"],
            output_names=[MMBERT_ENCODER_OUTPUT],
        )
        print(f"{model.strip_from} -> {model.path} ({target.stat().st_size / 1e6:.0f} MB)")


def make_inputs(session: ort.InferenceSession, seq_len: int, rng: np.random.Generator) -> dict[str, np.ndarray]:
    ids = rng.integers(TOKEN_ID_LOW, TOKEN_ID_HIGH, size=(1, seq_len), dtype=np.int64)
    values = {
        "input_ids": ids,
        "attention_mask": np.ones_like(ids),
        "token_type_ids": np.zeros_like(ids),
    }
    return {i.name: values[i.name] for i in session.get_inputs()}


def time_runs(session: ort.InferenceSession, inputs: dict[str, np.ndarray], min_runs: int, min_seconds: float, max_runs: int) -> list[float]:
    session.run(None, inputs)  # warm-up: first call allocates buffers
    seconds: list[float] = []
    while len(seconds) < max_runs and (len(seconds) < min_runs or sum(seconds) < min_seconds):
        start = time.perf_counter()
        session.run(None, inputs)
        seconds.append(time.perf_counter() - start)
    return seconds


def run(models_dir: Path, out: Path, threads: list[int], seq_lens: list[int], min_runs: int, min_seconds: float, max_runs: int, seed: int) -> None:
    rng = np.random.default_rng(seed)
    rows = []
    for model in MODELS:
        path = models_dir / model.path
        for n_threads in threads:
            options = ort.SessionOptions()
            options.intra_op_num_threads = n_threads
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
            for seq_len in seq_lens:
                if seq_len > model.max_len:
                    continue
                seconds = time_runs(session, make_inputs(session, seq_len, rng), min_runs, min_seconds, max_runs)
                median = statistics.median(seconds)
                row = {
                    "model": model.name,
                    "shape": model.shape,
                    "precision": model.precision,
                    "file_mb": round(path.stat().st_size / 1e6, 1),
                    "threads": n_threads,
                    "seq_len": seq_len,
                    "runs": len(seconds),
                    "median_s": round(median, 4),
                    "min_s": round(min(seconds), 4),
                    "max_s": round(max(seconds), 4),
                    "tokens_per_s_median": round(seq_len / median, 1),
                }
                rows.append(row)
                print(json.dumps(row), flush=True)
            del session

    out.parent.mkdir(parents=True, exist_ok=True)
    cpu_model = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")), platform.processor())
    out.write_text(json.dumps({
        "machine": {"cpu": cpu_model, "logical_cpus": os.cpu_count(), "load_avg_at_end": os.getloadavg()},
        "versions": {"onnxruntime": ort.__version__, "onnx": onnx.__version__, "numpy": np.__version__, "python": platform.python_version()},
        "settings": {"batch_size": 1, "seed": seed, "min_runs": min_runs, "min_seconds": min_seconds, "max_runs": max_runs,
                     "input": "random token ids, full attention mask"},
        "model_revisions": (models_dir / "revisions.txt").read_text().splitlines(),
        "rows": rows,
    }, indent=2))
    print(f"wrote {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    strip = sub.add_parser("strip-heads")
    strip.add_argument("--models-dir", type=Path, required=True)
    bench = sub.add_parser("run")
    bench.add_argument("--models-dir", type=Path, required=True)
    bench.add_argument("--out", type=Path, required=True)
    bench.add_argument("--threads", type=int, nargs="+", default=[1, 4, 8])
    bench.add_argument("--seq-lens", type=int, nargs="+", default=[128, 512, 2048])
    bench.add_argument("--min-runs", type=int, default=5)
    bench.add_argument("--min-seconds", type=float, default=3.0)
    bench.add_argument("--max-runs", type=int, default=30)
    bench.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    if args.command == "strip-heads":
        strip_heads(args.models_dir)
    else:
        run(args.models_dir, args.out, args.threads, args.seq_lens, args.min_runs, args.min_seconds, args.max_runs, args.seed)


if __name__ == "__main__":
    main()
