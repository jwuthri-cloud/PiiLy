"""Export a folder written by piily.train to ONNX, for the piily_local detector.

    PYTHONPATH=src python -m piily.export_onnx runs/pilot

Writes into the folder:
    model.onnx        float32; inputs input_ids and attention_mask, output logits; dynamic batch and sequence axes
    model_fp16.onnx   the same graph with float16 weights; inputs and outputs keep their types

Check: ONNX Runtime and PyTorch must give the same decisions for every token of
CHECK_TEXTS, run as one padded batch and one text at a time (so both dynamic axes are
used), and for every token of one full window (piily_max_tokens tokens: the short texts
do not reach the long-distance attention code of ModernBERT and DeBERTa). The decisions of
a token are its arg-max tag and, for each mask policy of the model, whether it is masked
(the decision of detectors.piily_local at the piily_threshold of the model; a folder without
a threshold is an error). A difference in model.onnx is an error. For model_fp16.onnx the
number of tokens with a different decision is reported, because half precision can flip a near tie.

The export uses the TorchScript exporter of PyTorch (dynamo=False): the newer exporter
needs the onnxscript package. The onnx package has no float16 converter; the conversion
is the one that ships inside onnxruntime (onnxruntime.transformers.float16).
The command prints the file sizes and the check counts as JSON.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
from onnxruntime.transformers.float16 import convert_float_to_float16
from transformers import AutoModelForTokenClassification, AutoTokenizer

from .detectors.onnx_token_classifier import softmax
from .detectors.piily_local import INPUT_NAMES, MODEL_FILE, model_threshold, policy_membership, read_config

FP16_FILE = "model_fp16.onnx"
OPSET = 17
CHECK_TEXTS = [
    "Please call Maria Schneider on +49 30 1234567 or write to maria.schneider@example.org before Friday.",
    "Bonjour, je m'appelle Luc Moreau, né le 3 mars 1984. Mon IBAN est FR76 3000 6000 0112 3456 7890 189.",
    "El servidor 192.168.10.24 rechazó al usuario jgarcia_82; la contraseña temporal es Tq9!xLm2.",
    "Nessun dato personale qui: la riunione è alle dieci.",
    "ok",
]

Batch = dict[str, np.ndarray]


class Logits(torch.nn.Module):
    """The model as a function (input_ids, attention_mask) -> logits, the signature of the ONNX graph."""

    def __init__(self, model: torch.nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        return self.model(input_ids=input_ids, attention_mask=attention_mask).logits


def decisions(logits: np.ndarray, memberships: list[np.ndarray], threshold: float) -> np.ndarray:
    """Per token: the arg-max tag, then one 0/1 mask decision per mask policy. Shape (batch, sequence, 1 + policies)."""
    probabilities = softmax(logits)
    masked = [(probabilities @ membership).sum(axis=-1) > threshold for membership in memberships]
    return np.stack([logits.argmax(axis=-1), *masked], axis=-1)


def different_tokens(onnx_path: Path, expected: list[np.ndarray], batches: list[Batch], memberships: list[np.ndarray], threshold: float) -> int:
    """The number of real (not padding) tokens for which ONNX Runtime gives a decision that is not the expected one."""
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(onnx_path), options, providers=["CPUExecutionProvider"])
    return sum(
        int((decisions(session.run(["logits"], batch)[0], memberships, threshold) != wanted).any(axis=-1)[batch["attention_mask"] == 1].sum())
        for batch, wanted in zip(batches, expected, strict=True)
    )


def export(folder: Path) -> dict:
    config = read_config(folder)
    threshold = model_threshold(config)
    memberships = [policy_membership(config, policy)[1] for policy in config["piily_policies"]]
    model = Logits(AutoModelForTokenClassification.from_pretrained(folder, dtype=torch.float32)).eval()
    tokenizer = AutoTokenizer.from_pretrained(folder)
    max_tokens = config["piily_max_tokens"]
    full_window = " ".join(CHECK_TEXTS * max_tokens)  # more than max_tokens tokens: truncation cuts it to one window
    encoded = [
        tokenizer(texts, padding=True, truncation=True, max_length=max_tokens, return_tensors="pt")
        for texts in [CHECK_TEXTS, *([text] for text in [*CHECK_TEXTS, full_window])]
    ]
    with torch.no_grad():
        expected = [decisions(model(batch["input_ids"], batch["attention_mask"]).numpy(), memberships, threshold) for batch in encoded]
    batches = [{name: batch[name].numpy() for name in INPUT_NAMES} for batch in encoded]

    model_path, fp16_path = folder / MODEL_FILE, folder / FP16_FILE
    axes = {0: "batch", 1: "sequence"}
    torch.onnx.export(
        model, (encoded[0]["input_ids"], encoded[0]["attention_mask"]), str(model_path), dynamo=False, opset_version=OPSET,
        input_names=INPUT_NAMES, output_names=["logits"], dynamic_axes={name: axes for name in [*INPUT_NAMES, "logits"]},
    )
    if wrong := different_tokens(model_path, expected, batches, memberships, threshold):
        raise RuntimeError(f"{model_path}: the decisions of {wrong} tokens differ from PyTorch")
    onnx.save(convert_float_to_float16(onnx.load(model_path), keep_io_types=True), fp16_path)
    return {
        "checked_tokens": sum(int(batch["attention_mask"].sum()) for batch in batches),
        "fp16_different_tokens": different_tokens(fp16_path, expected, batches, memberships, threshold),
        "bytes": {path.name: path.stat().st_size for path in (folder / "model.safetensors", model_path, fp16_path)},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="the --out folder of piily.train")
    print(json.dumps(export(parser.parse_args().folder), indent=2))
