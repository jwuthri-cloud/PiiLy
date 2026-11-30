"""Run any ONNX token-classification model on texts of any length.

Long texts are cut into overlapping token windows. Where windows overlap, each token
takes the prediction of the window in which it is farthest from a window edge, because
the model has the most context there.

Two ways from logits to spans:
- top tag (OnnxTokenClassifier, the baseline models): each token takes its arg-max tag, tags_to_spans() joins them.
- mask policy (PiiLy models, see piily_local): softmax(), then the summed probability of the classes of a
  policy decides for each token, and mask_spans() joins the neighbouring masked tokens that have the same label.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .. import hub
from ..types import Span

_TAG_PREFIXES = {"B", "I", "E", "S", "L", "U"}
_STARTS_ENTITY = {"B", "S", "U"}


@dataclass(frozen=True)
class TokenClassifierSpec:
    name: str
    repo: str
    revision: str  # full commit hash
    model_file: str
    tokenizer_file: str
    config_file: str  # JSON file with "id2label"
    label_map: dict[str, str | None]  # model entity type -> policy label; None = not PII under our policy
    max_tokens: int = 512
    overlap_tokens: int = 128
    # "none": every token keeps its own tag. "first": every token of a white-space word
    # takes the tag of the word's first token (for models trained to tag first sub-words).
    word_aggregation: str = "none"
    extra_files: tuple[str, ...] = ()  # e.g. ONNX external-data files that must sit next to the model


def split_tag(tag: str) -> tuple[str, str | None]:
    """'B-EMAIL' -> ('B', 'EMAIL'); 'O' -> ('O', None); 'EMAIL' -> ('I', 'EMAIL')."""
    if tag == "O":
        return "O", None
    prefix, _, entity = tag.partition("-")
    if entity and prefix in _TAG_PREFIXES:
        return prefix, entity
    return "I", tag


def windows(n_tokens: int, size: int, overlap: int) -> list[tuple[int, int]]:
    """Token ranges [start, end) that cover n_tokens with the given overlap."""
    if n_tokens <= size:
        return [(0, n_tokens)]
    step = size - overlap
    # The last window is moved back so that it is full size: a short tail window has too
    # little context and gives junk predictions.
    starts = [min(start, n_tokens - size) for start in range(0, n_tokens - overlap, step)]
    return [(start, start + size) for start in starts]


def merge_windows(n_tokens: int, parts: list[tuple[int, int, np.ndarray]]) -> np.ndarray:
    """Pick, for each token, the tag (or the row of values) from the window where it is farthest from a cut edge."""
    first = parts[0][2]
    tags = np.zeros((n_tokens, *first.shape[1:]), dtype=first.dtype)
    best = np.full(n_tokens, -1.0)
    for start, end, window_tags in parts:
        position = np.arange(start, end)
        left = np.inf if start == 0 else position - start
        right = np.inf if end == n_tokens else end - 1 - position
        margin = np.minimum(left, right) * np.ones(end - start)
        better = margin > best[start:end]
        tags[start:end][better] = window_tags[better]
        best[start:end][better] = margin[better]
    return tags


def tags_to_spans(text: str, offsets: list[tuple[int, int]], tags: list[str], word_aggregation: str) -> list[tuple[int, int, str]]:
    """Turn per-token tags into (start, end, model entity type) character spans."""
    if word_aggregation == "first":
        tags = list(tags)
        for i in range(1, len(tags)):
            gap = text[offsets[i - 1][1]:offsets[i][0]]
            starts_word = any(ch.isspace() for ch in gap) or text[offsets[i][0]:offsets[i][1]][:1].isspace()
            if not starts_word:
                prefix, entity = split_tag(tags[i - 1])
                tags[i] = "O" if entity is None else f"I-{entity}"
    elif word_aggregation != "none":
        raise ValueError(f"unknown word_aggregation {word_aggregation!r}")

    spans: list[tuple[int, int, str]] = []
    current: list[int] | None = None  # [start, end] in characters
    current_entity: str | None = None

    def close() -> None:
        nonlocal current, current_entity
        if current is not None:
            start, end = current
            while start < end and text[start].isspace():
                start += 1
            while end > start and text[end - 1].isspace():
                end -= 1
            if start < end:
                spans.append((start, end, current_entity))
        current, current_entity = None, None

    for index, ((start, end), tag) in enumerate(zip(offsets, tags, strict=True)):
        if index + 1 < len(offsets) and offsets[index + 1][0] == start:
            continue  # a tokenizer's own prefix token ("▁"): it shares its first character with the next token
        prefix, entity = split_tag(tag)
        if entity is None:
            close()
        elif entity != current_entity or prefix in _STARTS_ENTITY:
            close()
            current, current_entity = [start, end], entity
        else:
            current[1] = end
    close()
    return spans


def softmax(logits: np.ndarray) -> np.ndarray:
    """Probabilities over the last axis."""
    exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return exp / exp.sum(axis=-1, keepdims=True)


def mask_spans(text: str, offsets: list[tuple[int, int]], class_probabilities: np.ndarray, labels: list[str],
               threshold: float, first: np.ndarray | None = None) -> list[tuple[int, int, str]]:
    """Turn the per-token probabilities of the classes of a mask policy into (start, end, label) character spans.

    class_probabilities[token, k] is the probability that the token belongs to the class labels[k] (its B- and
    I- tags together). A token is masked when the sum over the classes is above the threshold, whatever the
    top tag is: probability mass that is split between two classes of the policy cannot cause a miss.
    The label of a masked token is the label with the highest probability; classes that share a label (the
    "legacy" policy of a v1 model) count together. Neighbouring masked tokens with the same label form one span.
    A span ends where the label changes, so a value that touches a value of another class keeps its own class.

    `first` (one boolean per class) marks a smaller policy inside the policy. A token that the classes of `first`
    alone mask takes its label among them. The wider policy then adds masked tokens, and it never gives a token
    of the smaller policy the label of a class outside it (piily_local: the default policy inside "all").
    """
    masked = class_probabilities.sum(axis=1) > threshold
    names = list(dict.fromkeys(labels))
    same_label = np.array([[label == name for name in names] for label in labels], dtype=class_probabilities.dtype)
    top = (class_probabilities @ same_label).argmax(axis=1)  # per token: the index in names of its label
    if first is not None:
        inner = class_probabilities[:, first]
        top = np.where(inner.sum(axis=1) > threshold, (inner @ same_label[first]).argmax(axis=1), top)
    spans: list[tuple[int, int, str]] = []
    run: list[int] = []  # the tokens of the open span

    def close() -> None:
        if run:
            start, end = offsets[run[0]][0], offsets[run[-1]][1]
            while start < end and text[start].isspace():
                start += 1
            while end > start and text[end - 1].isspace():
                end -= 1
            if start < end:
                spans.append((start, end, names[top[run[0]]]))
            run.clear()

    for index, (start, _) in enumerate(offsets):
        if index + 1 < len(offsets) and offsets[index + 1][0] == start:
            continue  # a tokenizer's own prefix token ("▁"), as in tags_to_spans
        if not masked[index] or (run and top[index] != top[run[0]]):
            close()
        if masked[index]:
            run.append(index)
    close()
    return spans


GROW_MOST = 8  # characters that a span can grow on each side, see whole_words


def _in_word(text: str, i: int) -> bool:
    """A letter or a digit, or one of . , between two digits: "2.17" is one word."""
    return text[i].isalnum() or (text[i] in ".," and 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit())


def whole_words(text: str, spans: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    """No span stops inside a word, and the masked pieces of one key or token are one span.

    A model tags tokens, and a word or a number can be several tokens: "1955" masked as "955" shows the "1".
    1. A span that starts or ends inside a word grows to the edge of the word, by GROW_MOST characters at most:
       a longer rest is another field of a record without spaces (a bank message), and stays as it is.
    2. Where two spans then share a word, the first one keeps the word.
    3. Two spans of the same label become one span when the text between them holds only letters, digits and
       - _ . (the characters of a key or a token): a key that the model tagged in pieces is masked as one value.
       Other text between two spans stays: a comma, a quote or a "=" ends a value, as in CSV or JSON without spaces.
    The same function is in scripts/release/piily_onnx.py, the helper file inside a released model.
    """
    result: list[tuple[int, int, str]] = []
    for start, end, label in sorted(spans):
        left, right = start, end
        while left > 0 and _in_word(text, left - 1) and _in_word(text, left):
            left -= 1
        while right < len(text) and _in_word(text, right - 1) and _in_word(text, right):
            right += 1
        start = left if start - left <= GROW_MOST else start
        end = right if right - end <= GROW_MOST else end
        if result:
            first_start, first_end, first_label = result[-1]
            if label == first_label and all(ch.isalnum() or ch in "-_." for ch in text[first_end:max(start, first_end)]):
                result[-1] = (first_start, max(first_end, end), first_label)
                continue
            start = max(start, first_end)
            while start < end and text[start].isspace():
                start += 1
        if start < end:
            result.append((start, end, label))
    return result


class OnnxTokenClassifier:
    def __init__(self, spec: TokenClassifierSpec, threads: int = 4, batch_size: int = 8) -> None:
        self.spec = spec
        self.name = spec.name
        self.batch_size = batch_size
        fetch = lambda filename: hub.hf_file(spec.repo, spec.revision, filename)  # noqa: E731
        for filename in spec.extra_files:
            fetch(filename)
        config = json.loads(fetch(spec.config_file).read_text())
        self.id2label = {int(index): label for index, label in config["id2label"].items()}
        entities = {split_tag(tag)[1] for tag in self.id2label.values()} - {None}
        if missing := sorted(entities - spec.label_map.keys()):
            raise KeyError(f"{self.name}: model entity types missing from label_map: {missing}")

        self.tokenizer = Tokenizer.from_file(str(fetch(spec.tokenizer_file)))
        self.pad_id = config.get("pad_token_id")
        if self.pad_id is None:
            self.pad_id = next((i for i in map(self.tokenizer.token_to_id, ("<pad>", "[PAD]")) if i is not None), None)
        if self.pad_id is None:
            raise ValueError(f"{self.name}: no pad_token_id in the config and no <pad> or [PAD] token in the tokenizer")
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        bare = self.tokenizer.encode("a", add_special_tokens=False).ids
        full = self.tokenizer.encode("a", add_special_tokens=True).ids
        at = next(i for i in range(len(full)) if full[i:i + len(bare)] == bare)
        self.prefix, self.suffix = full[:at], full[at + len(bare):]
        self.window_size = spec.max_tokens - len(self.prefix) - len(self.suffix)

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(fetch(spec.model_file)), options, providers=["CPUExecutionProvider"])
        self.input_names = [i.name for i in self.session.get_inputs()]

    def _logits(self, batch: list[list[int]]) -> np.ndarray:
        """Logits for each window of content tokens, shape (len(batch), longest window, number of tags)."""
        longest = max(len(ids) for ids in batch)
        width = len(self.prefix) + longest + len(self.suffix)
        input_ids = np.full((len(batch), width), self.pad_id, dtype=np.int64)
        attention = np.zeros((len(batch), width), dtype=np.int64)
        for row, ids in enumerate(batch):
            sequence = self.prefix + ids + self.suffix
            input_ids[row, :len(sequence)] = sequence
            attention[row, :len(sequence)] = 1
        feeds = {"input_ids": input_ids, "attention_mask": attention, "token_type_ids": np.zeros_like(input_ids)}
        logits = self.session.run(None, {name: feeds[name] for name in self.input_names})[0]
        return logits[:, len(self.prefix):len(self.prefix) + longest]

    def _run(self, batch: list[list[int]]) -> np.ndarray:
        """Tag ids for each window of content tokens, shape (len(batch), longest window)."""
        return self._logits(batch).argmax(axis=-1)

    def _merged(self, texts: list[str]) -> list[tuple[list[tuple[int, int]], np.ndarray | None]]:
        """Per text: the character offsets of its tokens and the output of _run for each token, windows merged (None for a text without tokens)."""
        encodings = [self.tokenizer.encode(text, add_special_tokens=False) for text in texts]
        jobs = [
            (doc, start, end)
            for doc, encoding in enumerate(encodings)
            for start, end in (windows(len(encoding.ids), self.window_size, self.spec.overlap_tokens) if encoding.ids else [])
        ]
        jobs.sort(key=lambda job: job[2] - job[1], reverse=True)  # similar lengths together: less padding
        parts: dict[int, list[tuple[int, int, np.ndarray]]] = {doc: [] for doc in range(len(texts))}
        for at in range(0, len(jobs), self.batch_size):
            batch = jobs[at:at + self.batch_size]
            outputs = self._run([encodings[doc].ids[start:end] for doc, start, end in batch])
            for (doc, start, end), row in zip(batch, outputs, strict=True):
                parts[doc].append((start, end, row[:end - start]))
        return [(encoding.offsets, merge_windows(len(encoding.ids), parts[doc]) if encoding.ids else None) for doc, encoding in enumerate(encodings)]

    def detect(self, texts: list[str]) -> list[list[Span]]:
        results: list[list[Span]] = []
        for text, (offsets, tag_ids) in zip(texts, self._merged(texts), strict=True):
            spans = []
            if tag_ids is not None:
                tags = [self.id2label[int(tag)] for tag in tag_ids]
                for start, end, entity in tags_to_spans(text, offsets, tags, self.spec.word_aggregation):
                    label = self.spec.label_map[entity]
                    if label is not None:
                        spans.append(Span(start, end, label))
            results.append(spans)
        return results
