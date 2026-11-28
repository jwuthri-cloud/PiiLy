"""bardsai/eu-pii-anonimization-multilang-v3 (Apache-2.0), dynamic INT8 build.

File used: onnx/model_quantized.onnx (0.31 GB), the authors' own quantization of
onnx/model.onnx. Same revision, labels and decoder as bardsai_v3: see that module for the
source, the inference settings and the known limits.
"""

from __future__ import annotations

from .bardsai_v3 import WordDecoder

NAME = "bardsai_v3_int8"


def load(threads: int = 4) -> WordDecoder:
    return WordDecoder(NAME, "onnx/model_quantized.onnx", threads)
