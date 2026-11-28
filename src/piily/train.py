"""Fine-tune a Hugging Face encoder to tag PII tokens. Input: piily.types.Doc JSONL files.

    PYTHONPATH=src python -m piily.train --train data/synth/train_pilot/docs.jsonl \
        --model <HF id or local folder> --out runs/pilot

Label space: the data chooses it. The --train files are all v0, all v1 or all v2 documents (piily.policy); a mix is
an error.
- v0: BIO tags over the ten MUST_MASK labels (21 tags). Spans with an OPTIONAL label are "O".
- v1: BIO tags over the 56 classes (113 tags). v2: BIO tags over the 70 classes (141 tags). A v1 or v2 document must
  have every annotated class of its label space in meta["annotated_classes"]: a class that was not annotated would
  train as "O", and there is no loss mask. A v2 file may hold new documents and old documents with v2 labels
  (meta["relabel"], piily.synth.wide_remap).
Where two trained spans overlap, the span of a class that a mask policy holds stays, then the longer one. Every
token that shares a character with a span takes its tag: B- on the first token, I- on the others. A token that
two spans share (two values in one word) goes to the span of a class that a mask policy holds, then to the later span.

Windows: each document is tokenised whole and cut with the windows() function of the
inference code (--max-tokens counts the special tokens), so training sees the windows
that inference sees, also windows that start in the middle of a document or of a span.
Special and padding positions are ignored in the loss.

Loop: AdamW (no weight decay on biases and norm weights), linear warm-up over
--warmup-share of the steps then linear decay to zero, gradient clipping at norm 1.0,
bf16 autocast when CUDA is available (bf16 needs no gradient scaler). The weights are
float32, also when the encoder folder stores them in half precision. The batches of an
epoch depend only on (--seed, epoch); a batch holds windows of similar length.

Validation: --val-share of the documents is held out by document id and --seed. After
each epoch they run through the inference code (LocalTokenClassifier: windows, merge_windows,
the mask decision of the "legacy" policy, see detectors.piily_local) and piily.scoring.score_docs,
with v0 labels on both sides (policy.legacy_doc), so v0, v1 and v2 models are kept by the same rule.
On a GPU the forward pass of validation runs under bf16 autocast like training; the logits are cast to float32
before the softmax and the sum of the mask decision. The ONNX detector runs the whole forward pass in float32,
so the decision of a token close to the threshold can differ between validation on a GPU and the detector.
Score = miss rate + 10 x over-mask rate. The weight is 10 because our texts have about ten
ordinary characters for each PII character, so both terms count wrongly handled characters
on the same scale. A model that masks nothing scores 1.0 and loses to any useful model.
Threshold: each epoch takes the mask threshold of THRESHOLDS with the lowest score (the lower threshold on a tie).
Kept model: the epoch with the lowest score at its threshold (the earlier epoch on a tie).

Output in --out:
    model.safetensors, config.json, tokenizer files   the kept model (config.json has id2label, label2id,
                                                      piily_label_space, piily_policies, piily_threshold of the
                                                      kept epoch, piily_max_tokens, piily_overlap_tokens;
                                                      piily_policies of a v2 model also holds the presets)
    metrics.jsonl   one line per --log-steps steps (step, epoch, loss, lr) and one per epoch (threshold, validation
                    scores at this threshold, score of each threshold)
    run.json        arguments, label space, package versions, git commit, numbers of documents, windows and tokens,
                    spans_per_class (the spans of the training documents that train, for every label of the model;
                    the labels with 0 spans are also printed) and relabel_steps (training documents per value of
                    meta["relabel"]["steps"]; "none" for a document without it)
    checkpoint.pt   model, optimiser, scheduler, RNG states, step, epoch and the metric lines so far

Resume: checkpoint.pt is written every --save-steps steps and at the end of each epoch.
The same command run again continues from it, and does nothing if training has ended.
A checkpoint made with other arguments is an error, raised before any file in --out changes. So is a checkpoint
of a run made before the mask threshold existed (its epochs have no threshold).
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import os
import platform
import random
import subprocess
from pathlib import Path

import numpy as np
import safetensors
import tokenizers
import torch
import transformers
from transformers import AutoConfig, AutoModelForTokenClassification, AutoTokenizer, get_linear_schedule_with_warmup

from .detectors.onnx_token_classifier import windows
from .detectors.piily_local import LocalTokenClassifier
from .policy import LABEL_SPACES, MUST_MASK, V0, annotated_classes, check_doc, label_space, legacy_doc, policies, trained_labels
from .scoring import score_docs
from .types import Doc, Span, read_jsonl

ROOT = Path(__file__).resolve().parents[2]
# Per label space: the tags, their ids, the labels that train, and the labels that win a shared character or token.
TAGS = {space: ["O"] + [f"{prefix}-{label}" for label in trained_labels(space) for prefix in "BI"] for space in LABEL_SPACES}
TAG_IDS = {space: {tag: index for index, tag in enumerate(tags)} for space, tags in TAGS.items()}
TRAINED = {space: frozenset(trained_labels(space)) for space in LABEL_SPACES}
MASKED = {space: frozenset(policies(space)["legacy"]) | frozenset(policies(space)["default"]) for space in LABEL_SPACES}
IGNORE = -100  # label of special and padding positions: the loss skips them
MAX_GRAD_NORM = 1.0
CHUNK_BATCHES = 50  # windows are sorted by length inside chunks of this many batches
OVERMASK_WEIGHT = 10  # weight of the over-mask rate in the keep score (see the module docstring)
THRESHOLDS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)  # the mask thresholds that validation tries
VAL_POLICY = "legacy"  # the mask policy of validation
VAL_RATES = ("miss_rate", "overmask_rate", "span_recall_full", "span_recall_touched", "span_precision")

Window = tuple[list[int], list[int]]  # (input ids, labels), special tokens included


def training_spans(spans: list[Span], space: str) -> list[Span]:
    """The spans a model of this label space trains on, without overlaps.

    Of two spans that overlap, the one whose label a mask policy holds stays, then the longer one (the earlier on a tie).
    """
    kept: list[Span] = []
    for span in sorted((s for s in spans if s.label in TRAINED[space]), key=lambda s: (s.label not in MASKED[space], s.start - s.end, s.start)):
        if all(span.end <= other.start or other.end <= span.start for other in kept):
            kept.append(span)
    return sorted(kept)


def token_labels(offsets: list[tuple[int, int]], spans: list[Span], space: str) -> list[int]:
    """One tag id per token: B- on the first token of a span, I- on its other tokens.

    A token belongs to a span when they share a character. A token that two spans share goes to the span whose
    label a mask policy holds, then to the later span.
    """
    starts, ends = np.array(offsets, dtype=np.int64).reshape(-1, 2).T
    spans = training_spans(spans, space)
    owner = np.full(len(offsets), -1, dtype=np.int64)  # index of the span of each token
    for index in sorted(range(len(spans)), key=lambda index: spans[index].label in MASKED[space]):  # the last writer wins
        owner[np.maximum(starts, spans[index].start) < np.minimum(ends, spans[index].end)] = index
    tag_ids = TAG_IDS[space]
    labels = np.full(len(offsets), tag_ids["O"], dtype=np.int64)
    for index, span in enumerate(spans):
        tokens = np.flatnonzero(owner == index)
        labels[tokens[:1]] = tag_ids[f"B-{span.label}"]
        labels[tokens[1:]] = tag_ids[f"I-{span.label}"]
    return labels.tolist()


def cut_windows(ids: list[int], labels: list[int], size: int, overlap: int, prefix: list[int], suffix: list[int]) -> list[Window]:
    """Cut one tokenised document into the token ranges inference uses and add the special tokens."""
    no_prefix, no_suffix = [IGNORE] * len(prefix), [IGNORE] * len(suffix)
    return [
        (prefix + ids[start:end] + suffix, no_prefix + labels[start:end] + no_suffix)
        for start, end in windows(len(ids), size, overlap)
    ]


def build_windows(docs: list[Doc], tagger: LocalTokenClassifier, space: str) -> tuple[list[Window], int]:
    """The training windows of all documents, and the number of document tokens."""
    data: list[Window] = []
    n_tokens = 0
    for doc in docs:
        encoding = tagger.tokenizer.encode(doc.text, add_special_tokens=False)
        if not encoding.ids:
            continue
        n_tokens += len(encoding.ids)
        labels = token_labels(encoding.offsets, doc.spans, space)
        data += cut_windows(encoding.ids, labels, tagger.window_size, tagger.spec.overlap_tokens, tagger.prefix, tagger.suffix)
    return data, n_tokens


def load_docs(paths: list[Path]) -> tuple[list[Doc], str]:
    """The documents of the files and their label space. A mix of label spaces and a v1 or v2 document with a class that is not annotated are errors."""
    docs = [doc for path in paths for doc in read_jsonl(path)]
    for doc in docs:
        check_doc(doc)
    if len({doc.id for doc in docs}) != len(docs):
        raise ValueError("the --train files repeat document ids")
    spaces = sorted({label_space(doc) for doc in docs})
    if len(spaces) != 1:
        raise ValueError(f"the --train files must hold documents of one label space, found {spaces}")
    space = spaces[0]
    if space != V0:
        for doc in docs:
            if missing := sorted(annotated_classes(space) - set(doc.meta["annotated_classes"])):
                raise ValueError(f"{doc.source}/{doc.id}: the classes {missing} are not annotated: a {space} model trains only on fully annotated documents")
    return docs, space


def span_counts(docs: list[Doc], space: str) -> dict[str, dict[str, int]]:
    """What the run file says about the labels of the training documents.

    "spans_per_class": the spans that train (training_spans) for every label of the model, also the labels with 0.
    "relabel_steps": documents per value of meta["relabel"]["steps"] ("1", "1,2", ...), "none" for a document without it.
    """
    spans = collections.Counter(span.label for doc in docs for span in training_spans(doc.spans, space))
    steps = collections.Counter(",".join(map(str, doc.meta["relabel"]["steps"])) if "relabel" in doc.meta else "none" for doc in docs)
    return {"spans_per_class": {label: spans[label] for label in trained_labels(space)}, "relabel_steps": dict(sorted(steps.items()))}


def split_docs(docs: list[Doc], val_share: float, seed: int) -> tuple[list[Doc], list[Doc]]:
    """(training, held-out) documents.

    Documents are ranked by a hash of (seed, id) and the first round(val_share * n) are held
    out, so the split does not depend on the order of the files or of their lines.
    """
    ranked = sorted(docs, key=lambda doc: hashlib.sha256(f"{seed}:{doc.id}".encode()).hexdigest())
    n_val = round(val_share * len(docs))
    return ranked[n_val:], ranked[:n_val]


def epoch_batches(lengths: list[int], batch_size: int, seed: int, epoch: int) -> list[list[int]]:
    """Batches of window indices for one epoch, a pure function of the arguments so a resumed run repeats them.

    The windows are shuffled, cut into chunks of CHUNK_BATCHES batches and sorted by length
    inside each chunk. A batch then holds windows of similar length, and the batch order is random.
    """
    rng = random.Random(f"{seed}:{epoch}")
    order = list(range(len(lengths)))
    rng.shuffle(order)
    chunk = batch_size * CHUNK_BATCHES
    batches: list[list[int]] = []
    for at in range(0, len(order), chunk):
        part = sorted(order[at:at + chunk], key=lengths.__getitem__)
        batches += [part[i:i + batch_size] for i in range(0, len(part), batch_size)]
    rng.shuffle(batches)
    return batches


def collate(batch: list[Window], pad_id: int, device: torch.device) -> dict[str, torch.Tensor]:
    width = max(len(ids) for ids, _ in batch)
    input_ids = torch.full((len(batch), width), pad_id, dtype=torch.long)
    attention_mask = torch.zeros((len(batch), width), dtype=torch.long)
    labels = torch.full((len(batch), width), IGNORE, dtype=torch.long)
    for row, (ids, tags) in enumerate(batch):
        input_ids[row, :len(ids)] = torch.tensor(ids)
        attention_mask[row, :len(ids)] = 1
        labels[row, :len(ids)] = torch.tensor(tags)
    return {"input_ids": input_ids.to(device), "attention_mask": attention_mask.to(device), "labels": labels.to(device)}


def autocast(device: torch.device) -> torch.autocast:
    return torch.autocast(device.type, dtype=torch.bfloat16, enabled=device.type == "cuda")


class TorchSession:
    """The PyTorch model behind the run() interface of an ONNX Runtime session."""

    def __init__(self, model: torch.nn.Module, device: torch.device) -> None:
        self.model = model
        self.device = device

    def run(self, output_names: None, feeds: dict[str, np.ndarray]) -> list[np.ndarray]:
        inputs = {name: torch.from_numpy(values).to(self.device) for name, values in feeds.items()}
        with torch.no_grad(), autocast(self.device):
            logits = self.model(**inputs).logits
        return [logits.float().cpu().numpy()]  # float32: the softmax and the sum of the mask decision are never in bf16


def keep_score(row: dict) -> float:
    """Miss rate + OVERMASK_WEIGHT x over-mask rate: the lower, the better."""
    return row["miss_rate"] + OVERMASK_WEIGHT * row["overmask_rate"]


def validate(tagger: LocalTokenClassifier, model: torch.nn.Module, docs: list[Doc]) -> tuple[float, dict[str, dict[str, float | None]], dict[str, float]]:
    """Pick the mask threshold on the held-out documents (v0 labels).

    Returns the threshold of THRESHOLDS with the lowest keep score (the lower threshold on a tie), the scores at
    this threshold as {"all" or language: {rate name: value}}, and the keep score of each threshold.
    """
    model.eval()
    token_scores = tagger.token_scores([doc.text for doc in docs])
    model.train()
    by_lang = {}
    for threshold in THRESHOLDS:
        found = {doc.id: tagger.spans(doc.text, *scores, threshold) for doc, scores in zip(docs, token_scores, strict=True)}
        by_lang[threshold] = score_docs(docs, found)["by_lang"]
    best = min(THRESHOLDS, key=lambda threshold: (keep_score(by_lang[threshold]["all"]), threshold))
    scores = {lang: {rate: row[rate] for rate in VAL_RATES} for lang, row in by_lang[best].items()}
    return best, scores, {f"{threshold:g}": keep_score(rows["all"]) for threshold, rows in by_lang.items()}


def best_epoch(history: list[dict]) -> dict:
    """The row of the epoch to keep: the lowest keep score, the earlier epoch on a tie."""
    return min(history, key=lambda row: (keep_score(row), row["epoch"]))


def make_optimizer(model: torch.nn.Module, lr: float, weight_decay: float) -> torch.optim.AdamW:
    parameters = [p for p in model.parameters() if p.requires_grad]
    return torch.optim.AdamW([
        {"params": [p for p in parameters if p.ndim >= 2], "weight_decay": weight_decay},
        {"params": [p for p in parameters if p.ndim < 2], "weight_decay": 0.0},  # biases and norm weights
    ], lr=lr)


def train_step(model: torch.nn.Module, optimizer: torch.optim.Optimizer, scheduler: torch.optim.lr_scheduler.LRScheduler,
               batch: dict[str, torch.Tensor], device: torch.device) -> float:
    with autocast(device):
        loss = model(**batch).loss
    loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), MAX_GRAD_NORM)
    optimizer.step()
    scheduler.step()
    optimizer.zero_grad(set_to_none=True)
    return loss.item()


def save_checkpoint(path: Path, run_args: dict, model: torch.nn.Module, optimizer: torch.optim.Optimizer,
                    scheduler: torch.optim.lr_scheduler.LRScheduler, progress: dict) -> None:
    state = {
        "args": run_args, "progress": progress,
        "model": model.state_dict(), "optimizer": optimizer.state_dict(), "scheduler": scheduler.state_dict(),
        "torch_rng": torch.get_rng_state(),
        "cuda_rng": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else [],
    }
    partial = path.with_name(path.name + ".part")
    torch.save(state, partial)
    os.replace(partial, path)  # a job stopped during the write leaves the previous checkpoint whole


def read_checkpoint(path: Path, run_args: dict) -> dict:
    """The saved state. A checkpoint made before the mask threshold existed, or with other arguments, is an error."""
    state = torch.load(path, map_location="cpu", weights_only=True)
    if any("threshold" not in row for row in state["progress"]["history"]):
        raise ValueError(f"the run in {path.parent} was made before piily.train picked a mask threshold: its epochs have no threshold, "
                         f"so it cannot be resumed. Train again with another --out, or move {path.parent} away and use the same --out")
    if changed := sorted(name for name in run_args if run_args[name] != state["args"].get(name)):
        raise ValueError(f"{path} was made with other values of {changed}: use the same arguments or another --out")
    return state


def restore_checkpoint(state: dict, model: torch.nn.Module, optimizer: torch.optim.Optimizer,
                       scheduler: torch.optim.lr_scheduler.LRScheduler) -> dict:
    """Restore the training state in place and return the saved progress."""
    model.load_state_dict(state["model"])
    optimizer.load_state_dict(state["optimizer"])
    scheduler.load_state_dict(state["scheduler"])
    torch.set_rng_state(state["torch_rng"])
    if torch.cuda.is_available():
        torch.cuda.set_rng_state_all(state["cuda_rng"])
    return state["progress"]


def git_commit() -> str | None:
    """HEAD of the code folder, or None if the folder is not a git repository."""
    if not (ROOT / ".git").exists():
        return None
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def train(args: argparse.Namespace) -> None:
    transformers.logging.disable_progress_bar()
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    run_args = json.loads(json.dumps(vars(args), default=str))
    checkpoint = out / "checkpoint.pt"
    state = read_checkpoint(checkpoint, run_args) if checkpoint.exists() else None  # before any file of the run is rewritten

    docs, space = load_docs(args.train)
    config = AutoConfig.from_pretrained(args.model, id2label=dict(enumerate(TAGS[space])), label2id=TAG_IDS[space])
    config.piily_max_tokens, config.piily_overlap_tokens = args.max_tokens, args.overlap_tokens
    config.piily_label_space, config.piily_policies = space, policies(space)
    if state is not None and state["progress"]["history"]:  # the model in --out is the kept epoch of the stopped run
        config.piily_threshold = best_epoch(state["progress"]["history"])["threshold"]
    # float32 weights: transformers loads a folder in the type it is stored in, and mdeberta-v3-base is stored in
    # float16, where the loss is NaN after the first update
    model = AutoModelForTokenClassification.from_pretrained(args.model, config=config, dtype=torch.float32).to(device)
    config.architectures = [type(model).__name__]
    config.save_pretrained(out)
    AutoTokenizer.from_pretrained(args.model).save_pretrained(out)
    tagger = LocalTokenClassifier(out, TorchSession(model, device), VAL_POLICY, threshold=None, batch_size=args.batch_size)
    if not 0 <= args.overlap_tokens < tagger.window_size:
        raise ValueError(f"--overlap-tokens must be below the {tagger.window_size} content tokens of a window")

    train_docs, val_docs = split_docs(docs, args.val_share, args.seed)
    val_docs = [legacy_doc(doc, space) for doc in val_docs]
    if not any(span.label in MUST_MASK for doc in val_docs for span in doc.spans):
        raise ValueError("the held-out documents have no MUST_MASK span: raise --val-share")
    data, n_tokens = build_windows(train_docs, tagger, space)
    lengths = [len(ids) for ids, _ in data]
    steps_per_epoch = math.ceil(len(data) / args.batch_size)
    total_steps = steps_per_epoch * args.epochs
    counts = span_counts(train_docs, space)
    if empty := [label for label, n_spans in counts["spans_per_class"].items() if not n_spans]:
        print(f"{len(empty)} of the {len(TRAINED[space])} {'labels' if space == V0 else 'classes'} have no span in the training documents: {', '.join(empty)}")
    (out / "run.json").write_text(json.dumps({
        "args": run_args, "device": str(device), "git_commit": git_commit(), "label_space": space, "tags": len(TAGS[space]),
        "versions": {"python": platform.python_version(), "torch": torch.__version__, "transformers": transformers.__version__,
                     "tokenizers": tokenizers.__version__, "safetensors": safetensors.__version__, "numpy": np.__version__},
        "train_docs": len(train_docs), "val_docs": len(val_docs), "train_windows": len(data), "train_tokens": n_tokens,
        "steps_per_epoch": steps_per_epoch, "total_steps": total_steps, **counts,
    }, indent=2))

    optimizer = make_optimizer(model, args.lr, args.weight_decay)
    scheduler = get_linear_schedule_with_warmup(optimizer, round(args.warmup_share * total_steps), total_steps)
    progress = {"step": 0, "epoch": 0, "pending_losses": [], "history": [], "metrics": []}
    if state is not None:
        progress = restore_checkpoint(state, model, optimizer, scheduler)
        state = None  # free the saved copy of the weights and of the optimiser state
        print(f"resumed {checkpoint} at step {progress['step']} of {total_steps}")
    metrics_path = out / "metrics.jsonl"
    metrics_path.write_text("".join(json.dumps(row) + "\n" for row in progress["metrics"]))

    def log(row: dict) -> None:
        progress["metrics"].append(row)
        with metrics_path.open("a") as lines:
            lines.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)

    model.train()
    for epoch in range(progress["epoch"], args.epochs):
        batches = epoch_batches(lengths, args.batch_size, args.seed, epoch)
        for batch in batches[progress["step"] - epoch * steps_per_epoch:]:
            lr = scheduler.get_last_lr()[0]
            loss = train_step(model, optimizer, scheduler, collate([data[i] for i in batch], tagger.pad_id, device), device)
            progress["step"] += 1
            if not math.isfinite(loss):
                raise RuntimeError(f"the loss is {loss} at step {progress['step']}")
            progress["pending_losses"].append(loss)
            if progress["step"] % args.log_steps == 0:
                mean_loss = sum(progress["pending_losses"]) / len(progress["pending_losses"])
                progress["pending_losses"] = []
                log({"step": progress["step"], "epoch": round(progress["step"] / steps_per_epoch, 4), "loss": mean_loss, "lr": lr})
            if progress["step"] % args.save_steps == 0 and progress["step"] % steps_per_epoch:
                save_checkpoint(checkpoint, run_args, model, optimizer, scheduler, progress)

        threshold, scores, keep_scores = validate(tagger, model, val_docs)
        history = progress["history"]
        history.append({"epoch": epoch + 1, "threshold": threshold, "miss_rate": scores["all"]["miss_rate"], "overmask_rate": scores["all"]["overmask_rate"]})
        best = best_epoch(history)["epoch"]
        if best == epoch + 1:  # a stop during this write is safe: the resumed run ends the epoch again
            model.config.piily_threshold = threshold
            model.save_pretrained(out)
        log({"step": progress["step"], "epoch": epoch + 1, "threshold": threshold, "val": scores, "keep_scores": keep_scores, "best_epoch": best})
        progress["epoch"] = epoch + 1
        save_checkpoint(checkpoint, run_args, model, optimizer, scheduler, progress)

    kept = best_epoch(progress["history"])
    print(f"done: epoch {kept['epoch']} with the threshold {kept['threshold']} is in {out}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--train", type=Path, nargs="+", required=True, help="piily.types.Doc JSONL files")
    parser.add_argument("--model", required=True, help="Hugging Face id or local folder of the encoder")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-tokens", type=int, default=512, help="window length, special tokens included")
    parser.add_argument("--overlap-tokens", type=int, default=128)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--lr", type=float, default=3e-5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--warmup-share", type=float, default=0.1, help="share of the steps with linear warm-up")
    parser.add_argument("--weight-decay", type=float, default=0.01)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--val-share", type=float, default=0.05, help="share of the documents held out for validation")
    parser.add_argument("--threads", type=int, default=4, help="PyTorch CPU threads")
    parser.add_argument("--log-steps", type=int, default=50)
    parser.add_argument("--save-steps", type=int, default=500)
    return parser.parse_args(argv)


if __name__ == "__main__":
    train(parse_args())
