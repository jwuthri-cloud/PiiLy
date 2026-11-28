"""Evaluation commands. Run from the repo root with PYTHONPATH=src.

    python -m piily.eval prepare tab --per-lang 300        # build data/eval/tab.jsonl
    python -m piily.eval predict nym_small tab             # write results/predictions/nym_small/tab.jsonl
    python -m piily.eval score                             # write results/eval/scores.json and print a table

REPORT RULE for a PiiLy model of the label space v1 (the 56 classes) or v2 (the 70 classes):
- Miss rate and over-mask rate on a test set of the label space of the model: only from predictions made with
  PIILY_POLICY=default.
- Miss rate and over-mask rate on the eight old test sets (v0 gold): only from PIILY_POLICY=legacy.
- PIILY_POLICY=all is for the recall per class and per tier only ("by_class", "by_tier" in scores.json). Do not
  report its miss rate or its over-mask rate: "all" also masks tokens that the default policy leaves visible, so
  its numbers are not the numbers of the product. The table of `score` leaves out the runs with the policy "all".

A data set holds documents of one label space (piily.policy): v0 (the old test sets), v1 (the 56 classes) or v2
(the 70 classes). `score` gives a v1 or v2 set its scores over the default mask policy of its label space, and
"by_class" and "by_tier" in place of "by_label" (piily.scoring).

The piily_local detector serves any PiiLy model (PIILY_MODEL_DIR) with any mask policy (PIILY_POLICY), so its
files carry both. <model> is the name of the model folder:
    results/predictions/piily_local/<model>/<policy>/<dataset>.jsonl         each line also has "model" and "policy"
    results/predictions/piily_local/<model>/<policy>/<dataset>.timing.json   also the threshold, the label space and the
                                                                             folder of the model, and the SHA-256 of model.onnx
    results/eval/scores.json                                                 "detector": "piily_local/<model>/<policy>", "model", "policy"
Two different models with the same folder name are an error: the second one would write over the first.
A policy that does not fit the label space of the data set is an error in `predict` and in `score`: "legacy" fits
a v0 set, "default" and "all" fit a v1 or v2 set (policy.check_policy); a preset of a v2 model fits no set.
`predict` also refuses "default" and "all" when the label space of the model is not the one of the data set: the
model would give the labels of another label space. The other detectors have one model each and keep
results/predictions/<detector>/<dataset>.jsonl.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import pkgutil
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from . import datasets, detectors
from .detectors.base import Detector
from .detectors.piily_local import EVAL_POLICY, MODEL_FILE, LocalTokenClassifier
from .policy import check_doc, check_policy, label_space
from .scoring import score_docs
from .types import Doc, Span, read_jsonl, write_jsonl

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "eval"
PREDICTIONS = ROOT / "results" / "predictions"
SCORES = ROOT / "results" / "eval" / "scores.json"
_NOT_PLUGINS = {"base", "onnx_token_classifier"}


def plugin_names(package) -> list[str]:
    return sorted(m.name for m in pkgutil.iter_modules(package.__path__) if m.name not in _NOT_PLUGINS)


def plugin(package, name: str):
    if name not in plugin_names(package):
        raise SystemExit(f"unknown name {name!r}; choose from {plugin_names(package)}")
    return importlib.import_module(f"{package.__name__}.{name}")


def prepare(name: str, per_lang: int, seed: int) -> None:
    module = plugin(datasets, name)
    docs = module.build(per_lang=per_lang, seed=seed)
    ids = Counter(doc.id for doc in docs)
    if repeated := [doc_id for doc_id, count in ids.items() if count > 1]:
        raise ValueError(f"{name}: repeated document ids, e.g. {repeated[:3]}")
    for doc in docs:
        check_doc(doc)
    write_jsonl(DATA / f"{name}.jsonl", docs)
    manifest = {
        "dataset": name, "license": module.LICENSE, "source": module.SOURCE, "per_lang": per_lang, "seed": seed,
        "docs_by_lang": dict(Counter(doc.lang for doc in docs)),
        "spans_by_label": dict(Counter(span.label for doc in docs for span in doc.spans)),
        "characters": sum(len(doc.text) for doc in docs),
    }
    (DATA / f"{name}.manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))


def model_run(detector: Detector) -> dict | None:
    """What tells apart two runs of the piily_local detector: the model and the mask policy. None for the other detectors."""
    if not isinstance(detector, LocalTokenClassifier):
        return None
    with (detector.folder / MODEL_FILE).open("rb") as model_file:
        model_sha256 = hashlib.file_digest(model_file, "sha256").hexdigest()
    return {"model": detector.model_name, "policy": detector.policy, "threshold": detector.threshold,
            "model_label_space": detector.label_space, "model_dir": str(detector.folder), "model_sha256": model_sha256}


def check_run_policy(policy: str, dataset_name: str, docs: list[Doc]) -> str:
    """Raise if the mask policy of a piily_local run does not fit the label space of the data set. Returns that label space."""
    spaces = sorted({label_space(doc) for doc in docs})
    if len(spaces) != 1:
        raise ValueError(f"data set {dataset_name!r}: the documents must be of one label space, found {spaces}")
    try:
        check_policy(policy, spaces[0])
    except ValueError as error:
        raise ValueError(f"data set {dataset_name!r}: {error} (PIILY_POLICY names the policy; without it the policy is {EVAL_POLICY!r})") from error
    return spaces[0]


def check_model_space(run: dict, dataset_name: str, data_space: str) -> None:
    """Raise if the model of a piily_local run gives the labels of another label space than the one of the data set.

    The policy "legacy" gives v0 labels for a model of any label space. "default" and "all" give the labels of the
    label space of the model: scored on a set of another label space, a class that only one of the two tables has
    would count as a miss or would not count as a mask.
    """
    model_space = run["model_label_space"]
    if run["policy"] != "legacy" and model_space != data_space:
        raise ValueError(f"data set {dataset_name!r}: the mask policy {run['policy']!r} of a model of the label space {model_space} gives the labels "
                         f"of {model_space}, not of {data_space}: use a model of the label space {data_space}")


def check_same_model(folder: Path, run: dict) -> None:
    """Raise if the prediction folder of this model name holds the predictions of a model with other weights."""
    for path in sorted(folder.glob("*/*.timing.json")):
        other = json.loads(path.read_text())
        if other["model_sha256"] != run["model_sha256"]:
            raise ValueError(f"{path} is from another model with the folder name {run['model']!r} ({other['model_dir']}): "
                             f"give the folder {run['model_dir']} another name, so that the two models do not share prediction files")


def predict(detector_name: str, dataset_name: str, threads: int, chunk: int) -> None:
    docs = list(read_jsonl(DATA / f"{dataset_name}.jsonl"))
    detector = plugin(detectors, detector_name).load(threads=threads)
    run = model_run(detector)
    folder, row_tags = PREDICTIONS / detector_name, {}
    if run is not None:
        data_space = check_run_policy(run["policy"], dataset_name, docs)
        check_model_space(run, dataset_name, data_space)
        check_same_model(folder / run["model"], run)
        folder, row_tags = folder / run["model"] / run["policy"], {"model": run["model"], "policy": run["policy"]}
    out_path = folder / f"{dataset_name}.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    with out_path.open("w", encoding="utf-8") as out:
        for at in range(0, len(docs), chunk):
            batch = docs[at:at + chunk]
            for doc, spans in zip(batch, detector.detect([doc.text for doc in batch]), strict=True):
                out.write(json.dumps({"id": doc.id, "spans": [asdict(span) for span in spans], **row_tags}, ensure_ascii=False) + "\n")
    seconds = time.perf_counter() - started
    characters = sum(len(doc.text) for doc in docs)
    timing = {"detector": folder.relative_to(PREDICTIONS).as_posix(), "dataset": dataset_name, "docs": len(docs), "characters": characters,
              "seconds": round(seconds, 1), "characters_per_second": round(characters / seconds), "threads": threads, **(run or {})}
    out_path.with_suffix(".timing.json").write_text(json.dumps(timing, indent=2))
    print(json.dumps(timing))


def score() -> None:
    results = []
    for path in sorted([*PREDICTIONS.glob("*/*.jsonl"), *PREDICTIONS.glob("*/*/*/*.jsonl")]):
        folders, dataset_name = path.parent.relative_to(PREDICTIONS).parts, path.stem
        row_tags = dict(zip(("model", "policy"), folders[1:]))  # empty for a detector without model and policy folders
        docs = list(read_jsonl(DATA / f"{dataset_name}.jsonl"))
        if row_tags:
            check_run_policy(row_tags["policy"], dataset_name, docs)
        predictions = {}
        with path.open(encoding="utf-8") as lines:
            for line in lines:
                row = json.loads(line)
                if any(row.get(key) != value for key, value in row_tags.items()):
                    raise ValueError(f"{path}: the line of {row['id']!r} does not name the model and the policy of its folder")
                predictions[row["id"]] = [Span(**span) for span in row["spans"]]
        if missing := [doc.id for doc in docs if doc.id not in predictions]:
            raise ValueError(f"{path}: no prediction for {len(missing)} documents, e.g. {missing[:3]}")
        results.append({"detector": "/".join(folders), "dataset": dataset_name, **row_tags, **score_docs(docs, predictions)})
    SCORES.parent.mkdir(parents=True, exist_ok=True)
    SCORES.write_text(json.dumps(results, indent=2))

    def percent(value: float | None) -> str:
        return "   n/a" if value is None else f"{100 * value:6.1f}"

    recall_only = [result for result in results if result.get("policy") == "all"]  # the report rule in the module docstring
    table = [result for result in results if result.get("policy") != "all"]
    width = max([22, *(len(result["detector"]) + 2 for result in table)])
    print(f"{'dataset':<16}{'lang':<5}{'detector':<{width}}{'docs':>6}{'miss%':>7}{'over%':>7}{'full%':>7}{'prec%':>7}{'clean flagged%':>15}")
    for result in sorted(table, key=lambda r: (r["dataset"], r["detector"])):
        for lang, row in result["by_lang"].items():
            print(f"{result['dataset']:<16}{lang:<5}{result['detector']:<{width}}{row['docs']:>6}"
                  f"{percent(row['miss_rate']):>7}{percent(row['overmask_rate']):>7}{percent(row['span_recall_full']):>7}"
                  f"{percent(row['span_precision']):>7}{percent(row['clean_flagged_rate']):>15}")
    for result in recall_only:
        print(f"{result['dataset']} {result['detector']}: recall per class and per tier only, see by_class and by_tier in {SCORES.name}")
    print(f"wrote {SCORES}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("dataset")
    p.add_argument("--per-lang", type=int, default=300)
    p.add_argument("--seed", type=int, default=0)
    p = sub.add_parser("predict")
    p.add_argument("detector")
    p.add_argument("dataset")
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--chunk", type=int, default=32)
    sub.add_parser("score")
    sub.add_parser("list")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.dataset, args.per_lang, args.seed)
    elif args.command == "predict":
        predict(args.detector, args.dataset, args.threads, args.chunk)
    elif args.command == "score":
        score()
    else:
        print("datasets: ", plugin_names(datasets))
        print("detectors:", plugin_names(detectors))


if __name__ == "__main__":
    main()
