"""fastino/gliner2-privacy-filter-PII-multi (Apache-2.0): GLiNER2 span extractor for 42 PII types.

Source: https://huggingface.co/fastino/gliner2-privacy-filter-PII-multi at the commit in REVISION.
Licence: Apache-2.0 (card front matter "license: apache-2.0" and its "License" section).
A schema-conditioned span model on microsoft/mdeberta-v3-base: the label names are part of
the input, and the model scores every span of up to 8 words (config.json "max_width": 8)
against each label. 307,098,645 parameters counted after loading (the card says 205M, the
paper arXiv:2605.09973 says 0.3B). Languages on the card: en, fr, es, de, it, pt, nl.

Files used (FILES): model.safetensors (FP32, 1.23 GB; there is no ONNX build), tokenizer.json,
tokenizer_config.json, config.json, encoder_config/config.json. They are fetched with piily.hub
at REVISION and loaded from that folder with the gliner2 library (2.1.0) and torch on CPU.
Loading by repo name is not used: gliner2 2.1.0 passes `revision` to the weights and configs
only, so the tokenizer would come from the main branch.

Settings from the authors:
  - labels: the 42 names of the card's table "Supported PII Labels (42 types)", in table order,
    all in one pass, without label descriptions (the card passes bare names);
  - threshold 0.5: the card's "Quick Start" and Listing 1 of the paper (also the library default);
  - long texts: the library's own chunker, split_text_into_chunks, with the library's
    documented starting point of 384-word chunks and a 64-word overlap (gliner2 tutorial
    12-long_context.md, "Choosing Chunk Settings"), and the model's own "whitespace" word
    splitter. A text of 384 words or fewer is one chunk. The plain call has no length limit
    of its own (it would feed any text to the encoder in one pass);
  - each chunk goes through the card's call (extract_entities, one chunk per encoder pass),
    so the spans of a text do not depend on the other texts of the batch. In a padded batch
    the scores move a little, and that can change a span: one chunk gave "2452 Lakewood Union
    Blvd" (0.717) alone and "Lakewood Union Blvd" (0.718) in a batch of two (measured);
  - decoding: the library default for span checkpoints (overlap_policy=None): inside one
    label, spans do not overlap; spans of different labels may overlap.
Model only: no regular expressions, no per-label thresholds, no dictionary filter.

One step is not the library's: the merge of the chunk results. The library's long-document
call (batch_extract_entities_long) keeps, per label, the set of non-overlapping spans with
the highest total score. A value cut by the end of a chunk is whole in the next chunk, and
both copies can score 1.00, so the cut copy can win. Measured: "+33 6 12 34 56 78" with its
last word in the next chunk came back as "+33 6 12 34 56" (1 of 24 values placed on a chunk
border). Here every span of every chunk is kept and joined as described under "Output", so a
span found in any chunk stays masked.

The library adds "." to a text (here: a chunk) that does not end with ".", "!" or "?", and a
span can include that added character ("The contact is Martin Luther King Jr" gave the span
"Martin Luther King Jr." with an end one past the text). Such a span is cut back to the real
text.

Output: the model often gives one value several labels (person, full_name, first_name). Spans
that overlap and map to the same policy label become one span (their union), so the masked
characters do not change and one value is one predicted span. Overlapping spans with
different policy labels are all kept.

Known limits:
  - a value longer than 8 words cannot be one span (punctuation marks count as words).
    Measured: "Flat 3, 27 St John's Wood Road" (10 words) and "Avenida da Liberdade, n.º 110,
    2.º Esq." (13 words) got no span at all, only their city and postal code were found;
  - a chunk that cuts a value sees only a part of it and can give that part another label
    (measured: the last four groups of an IBAN as phone_number, inside the whole IBAN span);
  - a chunk is counted in words, not sub-word tokens: the 42 labels in front take 186
    sub-word tokens (encoder input for an empty text), and one chunk of the test documents
    adds up to about 600 (30 documents of each of the 8 test sets). The total is more than
    the 512 of "max_position_embeddings" in encoder_config/config.json; the encoder uses
    relative positions, so this is not an error, and the effect on quality is not measured.
    Not tested: a chunk of 384 very long words (hashes, encoded data), which has no size cap;
  - one value can come back as two spans with different policy labels (for example PHONE and
    ID_NUMBER), which counts twice in span precision;
  - slow on CPU. Measured with 2 threads on a machine that ran other jobs: 1.6, 2.0 and 2.7 s
    per 1,000 characters on texts of 30,000 to 34,000 characters, and 1 to 4 s for one short
    text (the 186 label tokens are encoded again with every chunk);
  - from the card: precision is low (0.35-0.37 on SPY), names are over-predicted (common nouns,
    organisation and product names), the training data are synthetic, and only the SPY
    benchmark (legal and medical text) was measured.
"""

from __future__ import annotations

import torch
from gliner2 import GLiNER2
from gliner2.inference.chunking import TextChunk, split_text_into_chunks

from .. import hub
from ..types import Span

NAME = "gliner2_pii"
REPO = "fastino/gliner2-privacy-filter-PII-multi"
REVISION = "1cb4166094dc58fa8d836429f060d6c95f62b495"
FILES = ("config.json", "encoder_config/config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors")
THRESHOLD = 0.5
CHUNK_WORDS = 384
CHUNK_OVERLAP_WORDS = 64

# The card's 42 labels in the card's order; the keys are the label list given to the model.
LABEL_MAP = {
    "person": "PERSON", "full_name": "PERSON", "first_name": "PERSON", "middle_name": "PERSON",
    "last_name": "PERSON",
    "date_of_birth": "DATE_OF_BIRTH",
    "email": "EMAIL",
    "phone_number": "PHONE",
    "address": "ADDRESS", "street_address": "ADDRESS", "city": "ADDRESS", "state_or_region": "ADDRESS",
    "postal_code": "ADDRESS",
    "country": "LOCATION",
    "government_id": "ID_NUMBER", "national_id_number": "ID_NUMBER", "passport_number": "ID_NUMBER",
    "drivers_license_number": "ID_NUMBER", "license_number": "ID_NUMBER", "tax_id": "ID_NUMBER",
    "tax_number": "ID_NUMBER",
    "bank_account": "FINANCIAL", "account_number": "FINANCIAL", "routing_number": "FINANCIAL",
    "iban": "FINANCIAL", "payment_card": "FINANCIAL", "card_number": "FINANCIAL",
    "card_expiry": "DATE",
    "card_cvv": "FINANCIAL",
    "username": "USERNAME",
    "ip_address": "IP_ADDRESS",
    "account_id": "ID_NUMBER", "sensitive_account_id": "ID_NUMBER",
    "password": "SECRET", "secret": "SECRET", "api_key": "SECRET", "access_token": "SECRET",
    "recovery_code": "SECRET",
    "sensitive_date": "DATE", "document_date": "DATE", "expiration_date": "DATE", "transaction_date": "DATE",
}


def chunk_spans(chunk: TextChunk, entities: dict[str, list[dict]]) -> list[Span]:
    """Policy spans, at document offsets, from the library's {model label: [{"text", "start", "end"}]} of one chunk."""
    # The library adds "." to a text that does not end with ".", "!" or "?". Its offsets index that text.
    seen = chunk.text if chunk.text.endswith((".", "!", "?")) else chunk.text + "."
    found: list[Span] = []
    for model_label, items in entities.items():
        label = LABEL_MAP[model_label]
        for item in items:
            start, end = item["start"], item["end"]
            if not 0 <= start < end <= len(seen) or seen[start:end] != item["text"]:
                raise ValueError(f"{NAME}: span {item} of label {model_label!r} does not match the text")
            end = min(end, len(chunk.text))  # the added "." is not a character of the document
            if start < end:
                found.append(Span(chunk.start_char + start, chunk.start_char + end, label))
    return found


def union(found: list[Span]) -> list[Span]:
    """Spans that overlap and have the same label become one span."""
    merged: list[Span] = []
    for span in sorted(found, key=lambda s: (s.label, s.start, s.end)):
        if merged and merged[-1].label == span.label and span.start < merged[-1].end:
            merged[-1] = Span(merged[-1].start, max(merged[-1].end, span.end), span.label)
        else:
            merged.append(span)
    return sorted(merged)


class Gliner2Pii:
    name = NAME

    def __init__(self, threads: int = 4) -> None:
        torch.set_num_threads(threads)
        paths = [hub.hf_file(REPO, REVISION, filename) for filename in FILES]
        self.model = GLiNER2.from_pretrained(str(paths[0].parent), map_location="cpu")  # FILES[0] is at the repo root

    def detect(self, texts: list[str]) -> list[list[Span]]:
        return [self._detect(text) for text in texts]

    def _detect(self, text: str) -> list[Span]:
        chunks = split_text_into_chunks(text, CHUNK_WORDS, CHUNK_OVERLAP_WORDS, self.model.processor.word_splitter)
        found: list[Span] = []
        for chunk in chunks:
            result = self.model.extract_entities(chunk.text, list(LABEL_MAP), threshold=THRESHOLD, include_spans=True)
            found += chunk_spans(chunk, result["entities"])
        return union(found)


def load(threads: int = 4) -> Gliner2Pii:
    return Gliner2Pii(threads=threads)
