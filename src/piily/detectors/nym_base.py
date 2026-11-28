"""Wismut/nym-pii-multilingual (MIT): mmBERT-base token classifier, 22 layers, 22 languages.

File used: model.onnx (full precision, fp32, 1.23 GB, one file, no external data) at the
pinned revision. The card calls it the accuracy-first build of the nym CLI.

Settings and their source:
- Labels: config.json has the same id2label as nym_small (81 BIO tags, 40 entity types,
  compared at the pinned revisions), so the label map is imported from nym_small.
- Decoding: argmax per token, BIO tags, no threshold, no word aggregation. The author's
  benchmark code (byteowlz/nym, scripts/eval_ood.py, the source of the card's scores)
  also takes the plain argmax. The nym CLI default (card: threshold = 0.5) drops tags
  below probability 0.5; on 30 test documents that raised the missed characters from 26
  to 38 of 2,013, so it is not used. "first" word aggregation was tested and rejected:
  the tokenizer makes the space before a number its own token, so the first digit group
  lost its tag ("4111" of a card number, a postal code) and end punctuation joined the
  spans.
- Windows: 1024 tokens with 128 overlap, the same as nym_small, so the nym detectors
  differ only in weights. The model accepts 8192 tokens. The nym CLI uses 480 tokens with
  64 overlap, and its source says span quality is the same at 512, 1024 and 2048.

Known limits:
- Model only. The nym CLI adds regex patterns and span clean-up rules (postal-code
  context, secret expansion, edge punctuation, joining of same-type fragments). None of
  these run here. Its optional recall_first decoding (mask a token when 1 - P(O) passes
  the threshold; the card calls it the right mode for redaction) is off by default in
  nym and is not used here.
- The model has no IP-address label (MAC_ADDRESS is its only network label). In our
  checks IPv4 addresses were missed or tagged PHONE.
- The card says reference-style IDs (ticket or case numbers) are its weakest class.
- CITY and STATE map to ADDRESS because the model has dedicated address-part labels, so
  a city written alone is also masked as ADDRESS.
- A long token without spaces (an e-mail with a long name, an unusual place name) can
  come out as several spans with different labels. The tag can change from SURNAME to
  COMPANY_NAME inside a hyphenated surname; that part maps to ORG and is not masked.
- The tokenizer adds a prefix token with the offsets of the next character when a number
  starts a line. The decoder can then return a one-character span inside the span of the
  whole number (3 of 477 spans on 30 documents). The masked characters do not change.
"""

from __future__ import annotations

from .nym_small import LABEL_MAP
from .onnx_token_classifier import OnnxTokenClassifier, TokenClassifierSpec

NAME = "nym_base"

SPEC = TokenClassifierSpec(
    name=NAME,
    repo="Wismut/nym-pii-multilingual",
    revision="0ed0242d67a30ca6a83e5f118506ff1e1daf83ca",
    model_file="model.onnx",
    tokenizer_file="tokenizer.json",
    config_file="config.json",
    label_map=LABEL_MAP,
    max_tokens=1024,
    overlap_tokens=128,
)


def load(threads: int = 4) -> OnnxTokenClassifier:
    return OnnxTokenClassifier(SPEC, threads=threads)
