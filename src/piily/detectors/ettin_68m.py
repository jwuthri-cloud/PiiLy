"""kalyan-ks/ettin-68m-nemotron-pii (MIT): ModernBERT-style 68M encoder (ettin-encoder-68m), English only.

Source: https://huggingface.co/kalyan-ks/ettin-68m-nemotron-pii, fine-tuned on nvidia/Nemotron-PII.
55 entity types in BIO format (107 labels: cvv, employee_id, gender and ssn have a B- tag only,
so every token of an SSN is tagged B-ssn). The original repo has PyTorch weights only.
File used: model.onnx (full precision, fp32, 274 MB, one file) of
rulesentry-io/ettin-68m-nemotron-pii-onnx (MIT) at the pinned revision, the only ONNX build.
Its id2label and tokenizer.json are the same as the original's (compared at original
revision 7d166a6dcb6c2966d45dde4b9ae851f7dc37ecb0).

One constant of that file is corrected in memory at load, because the export does not
compute the original model. The original config.json (written by transformers 5.0.0) sets
the rotary position base ("rope_theta") to 160000 for the full-attention and for the
sliding-attention layers, like its base model. The export's config.json (transformers
4.57.6) says local_rope_theta 10000, and its graph uses 10000 for the 12 sliding-attention
layers. Measured on 25 token sequences (23 short texts and two 1,024-token windows, 3,299
tokens) against the original PyTorch weights in float32: largest logit difference 10.4 and a
different best tag on 196 tokens as shipped; 0.0003 and 0 tokens after the correction. The
graph holds each base as one Constant node, so the correction copies the 160000 constant
over the 10000 one. Nothing else in the file changes.

Settings and their source:
- Decoding: the model card's own code ("Without using Ettin PII Library"). It runs the
  transformers pipeline with aggregation_strategy="simple" (argmax per token, no word
  aggregation), then format_pii_entities(): two groups of the same entity type become one
  span when the second starts at most one character after the first ends, and white space
  is stripped from the span edges. Token ranges include the leading space, so this joins
  B-/B- splits and bridges one "O" token of one character (a hyphen, a dot). The shared
  word_aggregation options cannot express the one-character bridge, so EttinClassifier
  builds the spans itself. The merge compares the model's entity types, before the policy
  mapping, as on the card. Checked against the card code run on the original weights in
  float32: the same spans on 35 of 35 short texts and on 150 of 150 sample documents.
- No score threshold: the card code has none.
- Windows: 1024 tokens with 128 overlap. The model accepts 7,999 tokens (config
  max_position_embeddings), and the card code sends a whole text in one pass (cut at 8,192
  tokens). tokenizer.json was saved with truncation at 1,024 tokens, so 1,024 is probably
  the fine-tuning length; the card does not state it.

Known limits:
- English only (card). Other languages are outside its training data.
- Model only. The author's ettin-pii library adds a confidence threshold on the best group
  score of each span (default 0.50; 0.6 in the card example). It does not run here. Measured
  on 30 English documents per data set, the 0.50 threshold would leave more characters
  unmasked: openpii 11.0% -> 16.8%, piily_test 8.3% -> 10.7%, nemotron 0.0% -> 0.0%.
- The card code with the default settings of transformers 5 computes in bfloat16 (the stored
  type); this file computes in float32. On 23 short texts, 4 differ between the two, on
  low-confidence tokens.
- The card says occupation, time, age and state are its weakest types, and the ONNX card
  says the training data is synthetic.
- city, county and state map to ADDRESS because the model has dedicated address-part
  labels, so a city written alone is also masked as ADDRESS.
- Text that is not in Unicode NFC form: the tokenizer's offsets leave out a combining mark
  at the end of a token, so a span can end before the accent mark ("Zoe" for "Zoe" + U+0308).
  The card code has the same offsets, and it takes the length of an unmerged span from the
  decoded tokens, which is shorter again for such text.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import numpy_helper

from .. import hub
from ..types import Span
from .onnx_token_classifier import OnnxTokenClassifier, TokenClassifierSpec, merge_windows, split_tag, windows

NAME = "ettin_68m"

LABEL_MAP = {
    "first_name": "PERSON", "last_name": "PERSON",
    "email": "EMAIL",
    "phone_number": "PHONE", "fax_number": "PHONE",
    "street_address": "ADDRESS", "postcode": "ADDRESS", "city": "ADDRESS", "county": "ADDRESS", "state": "ADDRESS",
    "country": "LOCATION", "coordinate": "LOCATION",
    "ssn": "ID_NUMBER", "national_id": "ID_NUMBER", "tax_id": "ID_NUMBER",
    "certificate_license_number": "ID_NUMBER", "license_plate": "ID_NUMBER", "vehicle_identifier": "ID_NUMBER",
    "medical_record_number": "ID_NUMBER", "health_plan_beneficiary_number": "ID_NUMBER",
    "biometric_identifier": "ID_NUMBER", "customer_id": "ID_NUMBER", "employee_id": "ID_NUMBER",
    "unique_id": "ID_NUMBER",
    "credit_debit_card": "FINANCIAL", "cvv": "FINANCIAL", "account_number": "FINANCIAL",
    "bank_routing_number": "FINANCIAL", "swift_bic": "FINANCIAL",
    "date_of_birth": "DATE_OF_BIRTH",
    "user_name": "USERNAME",
    "ipv4": "IP_ADDRESS", "ipv6": "IP_ADDRESS", "mac_address": "IP_ADDRESS", "device_identifier": "IP_ADDRESS",
    "password": "SECRET", "api_key": "SECRET", "pin": "SECRET", "http_cookie": "SECRET",
    "company_name": "ORG",
    "date": "DATE", "date_time": "DATE", "time": "DATE",
    "url": "URL",
    "age": "AGE",
    "gender": "OTHER", "occupation": "OTHER", "education_level": "OTHER", "employment_status": "OTHER",
    "language": "OTHER", "blood_type": "OTHER", "race_ethnicity": "OTHER", "religious_belief": "OTHER",
    "political_view": "OTHER", "sexuality": "OTHER",
}

SPEC = TokenClassifierSpec(
    name=NAME,
    repo="rulesentry-io/ettin-68m-nemotron-pii-onnx",
    revision="84aab6066563d41b91060f654d691d4ada0822e0",
    model_file="model.onnx",
    tokenizer_file="tokenizer.json",
    config_file="config.json",
    label_map=LABEL_MAP,
    max_tokens=1024,
    overlap_tokens=128,
)

HEAD_SIZE = 64  # hidden_size 512 / 8 attention heads (config.json): the rotary dimension
ORIGINAL_ROPE_THETA = 160000.0  # original config.json: rope_parameters, both attention types
EXPORTED_SLIDING_ROPE_THETA = 10000.0  # ONNX repo config.json: local_rope_theta


def rope_constant(graph: onnx.GraphProto, theta: float) -> onnx.TensorProto:
    """The one Constant tensor of the graph that holds the rotary inverse frequencies for `theta`."""
    expected = 1.0 / theta ** (np.arange(0, HEAD_SIZE, 2) / HEAD_SIZE)
    found = [
        node.attribute[0].t
        for node in graph.node
        if node.op_type == "Constant"
        and node.attribute[0].type == onnx.AttributeProto.TENSOR
        and list(node.attribute[0].t.dims) == [1, HEAD_SIZE // 2, 1]
        and np.allclose(numpy_helper.to_array(node.attribute[0].t).reshape(-1), expected, rtol=1e-5, atol=0.0)
    ]
    if len(found) != 1:
        raise ValueError(f"expected one rotary constant for theta {theta}, found {len(found)}")
    return found[0]


def session_with_original_rope(model_path: Path, threads: int) -> ort.InferenceSession:
    """Load the export with the sliding-attention rotary base of the original model (see the module docstring)."""
    model = onnx.load(str(model_path))
    exported = rope_constant(model.graph, EXPORTED_SLIDING_ROPE_THETA)
    exported.CopyFrom(rope_constant(model.graph, ORIGINAL_ROPE_THETA))
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    return ort.InferenceSession(model.SerializeToString(), options, providers=["CPUExecutionProvider"])


def card_spans(text: str, offsets: list[tuple[int, int]], tags: list[str]) -> list[tuple[int, int, str]]:
    """Per-token tags -> (start, end, model entity type), as the card's pipeline plus format_pii_entities()."""
    merged: list[list] = []  # [start, end, entity], in text order
    for (start, end), tag in zip(offsets, tags, strict=True):
        entity = split_tag(tag)[1]
        if entity is None:
            continue
        if merged and merged[-1][2] == entity and start <= merged[-1][1] + 1:
            merged[-1][1] = end
        else:
            merged.append([start, end, entity])

    spans: list[tuple[int, int, str]] = []
    for start, end, entity in merged:
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        if start < end:
            spans.append((start, end, entity))
    return spans


class EttinClassifier(OnnxTokenClassifier):
    """The shared windowed tagger with the original rotary base and the model card's span building.

    spec.word_aggregation is not used: card_spans() replaces the shared span building.
    """

    def __init__(self, spec: TokenClassifierSpec, threads: int) -> None:
        super().__init__(spec, threads=threads)
        entities = {split_tag(tag)[1] for tag in self.id2label.values()} - {None}
        if unmapped := sorted(entity for entity in entities if spec.label_map.get(entity) is None):
            raise KeyError(f"{self.name}: model entity types missing from label_map: {unmapped}")
        self.session = session_with_original_rope(hub.hf_file(spec.repo, spec.revision, spec.model_file), threads)

    def detect(self, texts: list[str]) -> list[list[Span]]:
        encodings = [self.tokenizer.encode(text, add_special_tokens=False) for text in texts]
        jobs = [
            (doc, start, end)
            for doc, encoding in enumerate(encodings) if encoding.ids
            for start, end in windows(len(encoding.ids), self.window_size, self.spec.overlap_tokens)
        ]
        jobs.sort(key=lambda job: job[2] - job[1], reverse=True)  # similar lengths together: less padding
        parts: dict[int, list[tuple[int, int, np.ndarray]]] = {doc: [] for doc in range(len(texts))}
        for at in range(0, len(jobs), self.batch_size):
            batch = jobs[at:at + self.batch_size]
            tag_ids = self._run([encodings[doc].ids[start:end] for doc, start, end in batch])
            for (doc, start, end), row in zip(batch, tag_ids, strict=True):
                parts[doc].append((start, end, row[:end - start]))

        results: list[list[Span]] = []
        for doc, (text, encoding) in enumerate(zip(texts, encodings, strict=True)):
            if not encoding.ids:
                results.append([])
                continue
            tags = [self.id2label[int(tag)] for tag in merge_windows(len(encoding.ids), parts[doc])]
            results.append([
                Span(start, end, self.spec.label_map[entity])
                for start, end, entity in card_spans(text, encoding.offsets, tags)
            ])
        return results


def load(threads: int = 4) -> EttinClassifier:
    return EttinClassifier(SPEC, threads=threads)
