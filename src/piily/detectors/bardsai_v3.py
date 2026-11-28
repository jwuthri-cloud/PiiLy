"""bardsai/eu-pii-anonimization-multilang-v3 (Apache-2.0): mmBERT-base token classifier, 24 EU languages.

Source: https://huggingface.co/bardsai/eu-pii-anonimization-multilang-v3 at the commit in REVISION.
307M parameters, 37 entity types in BIO format (75 labels).
File used here: onnx/model.onnx (FP32, 1.23 GB). The module bardsai_v3_int8 runs
onnx/model_quantized.onnx (the authors' dynamic INT8 build, 0.31 GB) with the same code.

Inference follows the decoder that the authors ship and recommend (pii_detector.py in the
repo, "How the decoder works" on the card), steps 1 to 3:
  1. 512-token windows (510 content tokens) with a 128-token overlap. The model accepts
     8,192 tokens, but the authors' decoder and their reported scores use 512.
  2. One label per word: the sum of the label probabilities of the word's tokens, with the
     B- and I- probability added per entity type. Where windows overlap, a token counts once
     per window. Words are split on white space and on , ; | " < > ( ) [ ] { } * ^ and edge
     punctuation is trimmed.
  3. Neighbouring words of the same type form one span, unless the next word starts with a
     B- probability of 0.5 or more, or the gap holds an empty line or any character other
     than space , - / . ( ).
There is no score threshold: a word is PII when its best type is not "O".
The card's calibration (the bias of the "O" label lowered by 1.0) is built into the weights
(classifier.bias in the ONNX file: -0.99 for "O", -0.03 to 0.02 for the other labels), so no
code is needed for it. The FP32 file gives the logits of the PyTorch weights (model.safetensors,
largest difference 1e-5 on the card's example), and on 22 test texts the authors' decoder gives
the same spans with either.

Left out on purpose, because this harness scores the model only:
  4. the format checks of pii_detector.py (a link must look like a URL, a phone number needs
     5 digits, ID types need 2 digits), which drop spans by rule;
  5. its e-mail regular expression, which adds every matched address as EMAIL_ADDRESS.
The scores on the card use steps 1 to 5, so they are not the scores of this adapter.

Each text runs alone, all its windows in one padded batch, as in pii_detector.py. The INT8
file gives other labels when other texts share the batch (measured: 8 of 339 tokens changed
between a batch of 1 and a batch of 8); the FP32 file does not. Texts with more than
MAX_WINDOWS_PER_RUN windows (more than 6,240 tokens) run in several batches to bound memory;
pii_detector.py has no such bound, so INT8 output on longer texts can differ from it.

Label map notes:
- ACCOUNT_IDENTIFIER -> ID_NUMBER: the model uses it for customer and employee numbers and
  also for login names.
- BIOMETRIC_DATA -> ID_NUMBER: the model uses it for biometric identifier strings
  ("BIO-5728946130"), which the Nemotron-PII data set labels as identifiers.
- ORGANIZATION_IDENTIFIER -> OTHER: the card defines it as company registration and VAT
  numbers, "not personal IDs". Measured on four samples of 23 to 30 documents: 5 spans (two
  order or ticket references, two company VAT numbers, one register number), none on a gold
  ID_NUMBER span.
  Personal tax and government numbers come out as PERSON_IDENTIFIER.
- PERSON_ALIAS -> PERSON: another name of a person. The card does not define the type.
- PERSON_ATTRIBUTE -> OTHER: age, gender, language, education in one type.

Known limits:
- The card's example ("Kontakt: Jan Kowalski, tel. ...") shows "Jan Kowalski" as PERSON_NAME.
  This adapter and pii_detector.py itself, with both ONNX files and with the PyTorch weights,
  find the phone number, the e-mail and the address of that text but not the name.
- Short texts outside the training style can lose names, phone numbers, URLs and IP addresses.
- The model puts PERSON_ALIAS, PROPER_NAME and CRIMINAL_OFFENCE_DATA on some ordinary words.
- From the card: multi-line addresses, labels glued to values, names glued to the next word,
  and venue or organisation names tagged as locations.
- A word whose tokens all start before the word (inside trimmed punctuation) gets no label,
  as in pii_detector.py.
"""

from __future__ import annotations

import re

import numpy as np

from ..types import Span
from .onnx_token_classifier import OnnxTokenClassifier, TokenClassifierSpec, split_tag, windows

NAME = "bardsai_v3"
REPO = "bardsai/eu-pii-anonimization-multilang-v3"
REVISION = "091984b5fbce4c161abc4776ed0f4e3206e1b374"
MAX_WINDOWS_PER_RUN = 16

LABEL_MAP = {
    "PERSON_NAME": "PERSON", "PERSON_ALIAS": "PERSON",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "POSTAL_ADDRESS": "ADDRESS",
    "LOCATION": "LOCATION", "GEO_LOCATION": "LOCATION",
    "PERSON_IDENTIFIER": "ID_NUMBER", "DOCUMENT_IDENTIFIER": "ID_NUMBER", "VEHICLE_IDENTIFIER": "ID_NUMBER",
    "ACCOUNT_IDENTIFIER": "ID_NUMBER", "BIOMETRIC_DATA": "ID_NUMBER",
    "BANK_ACCOUNT_IDENTIFIER": "FINANCIAL", "PAYMENT_CARD": "FINANCIAL", "PAYMENT_CARD_SECURITY": "FINANCIAL",
    "AUTH_SECRET": "SECRET",
    "IP_ADDRESS": "IP_ADDRESS", "DEVICE_IDENTIFIER": "IP_ADDRESS",
    "CONTACT_HANDLE": "USERNAME",
    "DATE_OF_BIRTH": "DATE_OF_BIRTH",
    "DATE_TIME": "DATE",
    "URL": "URL", "IDENTIFYING_LINK": "URL",
    "ORGANIZATION_NAME": "ORG",
    "PERSON_ATTRIBUTE": "OTHER", "PERSON_ROLE_OR_TITLE": "OTHER", "PROPER_NAME": "OTHER",
    "FINANCIAL_AMOUNT": "OTHER", "DOCUMENT_REFERENCE": "OTHER", "ORGANIZATION_IDENTIFIER": "OTHER",
    "HEALTH_DATA": "OTHER", "ETHNIC_ORIGIN": "OTHER", "POLITICAL_OPINION": "OTHER", "RELIGION_OR_BELIEF": "OTHER",
    "SEXUAL_ORIENTATION": "OTHER", "TRADE_UNION_MEMBERSHIP": "OTHER", "CRIMINAL_OFFENCE_DATA": "OTHER",
}

# Word rules of pii_detector.py.
_WORD = re.compile(r"[^\s,;|\"<>()\[\]{}*^]+")
_OPENING = "([{<\"'«„"
_CLOSING = ")]}>\"'».,;:!?"
_JOINERS = " ,-/.()"


class WordDecoder(OnnxTokenClassifier):
    """Steps 1 to 3 of the authors' word-level decoder (see the module docstring)."""

    def __init__(self, name: str, model_file: str, threads: int) -> None:
        spec = TokenClassifierSpec(
            name=name, repo=REPO, revision=REVISION, model_file=model_file, tokenizer_file="tokenizer.json",
            config_file="config.json", label_map=LABEL_MAP, max_tokens=512, overlap_tokens=128,
        )
        super().__init__(spec, threads=threads, batch_size=MAX_WINDOWS_PER_RUN)
        tags = [split_tag(self.id2label[index]) for index in range(len(self.id2label))]
        self.types = sorted({entity for _, entity in tags if entity is not None})
        if unmapped := [entity for entity in self.types if entity not in LABEL_MAP]:
            raise KeyError(f"{name}: model entity types missing from LABEL_MAP: {unmapped}")
        # Column of each label in the pooled probabilities: one per entity type, "O" last.
        self.pool = np.zeros((len(tags), len(self.types) + 1))
        for index, (_, entity) in enumerate(tags):
            self.pool[index, len(self.types) if entity is None else self.types.index(entity)] = 1.0
        self.begins = np.array([float(prefix == "B") for prefix, _ in tags])

    def _probabilities(self, batch: list[list[int]]) -> np.ndarray:
        """Label probabilities of the content tokens, shape (len(batch), longest window, labels)."""
        longest = max(len(ids) for ids in batch)
        input_ids = np.full((len(batch), len(self.prefix) + longest + len(self.suffix)), self.pad_id, dtype=np.int64)
        attention = np.zeros_like(input_ids)
        for row, ids in enumerate(batch):
            sequence = self.prefix + ids + self.suffix
            input_ids[row, :len(sequence)] = sequence
            attention[row, :len(sequence)] = 1
        logits = self.session.run(None, {"input_ids": input_ids, "attention_mask": attention})[0]
        logits = logits[:, len(self.prefix):len(self.prefix) + longest]
        exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
        return exp / exp.sum(axis=-1, keepdims=True)

    def _evidence(self, text: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Per character: pooled type probabilities, token count and B- probability, each summed
        over the tokens (in every window) whose first non-space character is that character."""
        encoding = self.tokenizer.encode(text, add_special_tokens=False)
        tokens: list[int] = []
        characters: list[int] = []
        for token, (start, end) in enumerate(encoding.offsets):
            if end > start:
                while start < end - 1 and text[start].isspace():  # offsets include the leading space
                    start += 1
                tokens.append(token)
                characters.append(start)
        token_at = np.array(tokens, dtype=np.int64)
        char_at = np.array(characters, dtype=np.int64)

        pooled = np.zeros((len(text), len(self.types) + 1))
        count = np.zeros(len(text))
        begin = np.zeros(len(text))
        parts = windows(len(encoding.ids), self.window_size, self.spec.overlap_tokens)
        for at in range(0, len(parts), self.batch_size):
            batch = parts[at:at + self.batch_size]
            probabilities = self._probabilities([encoding.ids[start:end] for start, end in batch])
            for (start, end), window in zip(batch, probabilities, strict=True):
                inside = (token_at >= start) & (token_at < end)
                rows = window[token_at[inside] - start]
                np.add.at(pooled, char_at[inside], rows @ self.pool)
                np.add.at(count, char_at[inside], 1.0)
                np.add.at(begin, char_at[inside], rows @ self.begins)
        return pooled, count, begin

    def _detect(self, text: str) -> list[Span]:
        if not text.strip():
            return []
        pooled, count, begin = self._evidence(text)
        spans: list[tuple[int, int, str]] = []  # start, end, model entity type
        for word in _WORD.finditer(text):
            start, end = word.span()
            while start < end and text[start] in _OPENING:
                start += 1
            while end > start and text[end - 1] in _CLOSING:
                end -= 1
            anchored = np.flatnonzero(count[start:end])
            if not anchored.size:
                continue
            best = int(pooled[start:end].sum(axis=0).argmax())
            if best == len(self.types):
                continue
            entity = self.types[best]
            first = start + int(anchored[0])
            starts_entity = begin[first] / count[first] >= 0.5
            if spans and spans[-1][2] == entity and not starts_entity:
                gap = text[spans[-1][1]:start]
                if not gap.strip(_JOINERS) and "\n\n" not in gap:
                    spans[-1] = (spans[-1][0], end, entity)
                    continue
            spans.append((start, end, entity))
        return [Span(start, end, LABEL_MAP[entity]) for start, end, entity in spans]

    def detect(self, texts: list[str]) -> list[list[Span]]:
        return [self._detect(text) for text in texts]


def load(threads: int = 4) -> WordDecoder:
    return WordDecoder(NAME, "onnx/model.onnx", threads)
