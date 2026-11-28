"""onnx-community/nym-pii-multilingual-ONNX (MIT): 4-bit build of Wismut/nym-pii-multilingual.

Files used: onnx/model_q4.onnx (graph, 0.7 MB) with its weights file
onnx/model_q4.onnx_data (195 MB) at the pinned revision. The card describes it as a
4-bit backbone and packed 4-bit embedding with an fp32 classifier head.

Settings: the same as nym_base (label map, argmax BIO decoding, 1024-token windows with
128 overlap), so the two detectors differ only in weights. config.json has the same
id2label as nym_base and tokenizer.json is the same file (same SHA-256).

Known limits:
- The card says q4 is lossy and can change entity predictions, and that the benchmark
  scores of the original card do not apply to it. Measured against nym_base on 30 test
  documents: 87 of 11,237 token tags differ, and 21 documents get the same masked
  letters and digits.
- The card's own example runs through Transformers.js. Here the graph runs in
  onnxruntime on CPU with the same plain BIO decoding. The Transformers.js output was
  not compared.
- onnxruntime prints 44 "Removing initializer" warnings when it loads this graph. Each
  one names a constant that no node uses.
- Smaller on disk, not faster: on CPU it took about the same time as nym_base.
- All limits of nym_base apply.
"""

from __future__ import annotations

from dataclasses import replace

from . import nym_base
from .onnx_token_classifier import OnnxTokenClassifier

NAME = "nym_base_q4"

SPEC = replace(
    nym_base.SPEC,
    name=NAME,
    repo="onnx-community/nym-pii-multilingual-ONNX",
    revision="7ce7f1a4dfc55a8037c3ae539b538fee2d44e5f0",
    model_file="onnx/model_q4.onnx",
    extra_files=("onnx/model_q4.onnx_data",),
)


def load(threads: int = 4) -> OnnxTokenClassifier:
    return OnnxTokenClassifier(SPEC, threads=threads)
