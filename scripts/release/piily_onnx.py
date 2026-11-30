"""PiiLy: find personal data (PII) in a text of any length. Needs onnxruntime, tokenizers and numpy.

    from piily_onnx import PiiLy, mask
    piily = PiiLy("path/to/model_folder")
    spans = piily.detect("Call Anna Keller on +41 44 555 01 23.")   # [(start, end, class), ...]
    print(mask(text, spans))
"""
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


class PiiLy:
    """classes: "default" (38 classes), "all" (70 classes), another policy name of config.json, or a list of class names.
    add / remove: class names to add to or take out of `classes`.
    threshold: 0 to 1. Lower = misses less and masks more ordinary text. Default: the value of config.json."""

    def __init__(self, folder=".", onnx_file="onnx/model_int8.onnx", classes="default", add=(), remove=(), threshold=None, threads=4):
        folder = Path(folder)
        config = json.loads((folder / "config.json").read_text())
        policies = config["piily_policies"]
        self.threshold = config["piily_threshold"] if threshold is None else threshold
        self.overlap = config["piily_overlap_tokens"]

        chosen = list(policies[classes]) if isinstance(classes, str) else list(classes)
        chosen += [name for name in add if name not in chosen]
        chosen = [name for name in chosen if name not in set(remove)]
        unknown = sorted((set(chosen) | set(remove)) - set(policies["all"]))
        if unknown:
            raise ValueError(f"unknown class names: {unknown}. The class names are in config.json, piily_policies['all'].")
        if not chosen:
            raise ValueError("no class to mask")
        self.classes = chosen

        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        bare = self.tokenizer.encode("a", add_special_tokens=False).ids
        full = self.tokenizer.encode("a", add_special_tokens=True).ids
        at = next(i for i in range(len(full)) if full[i:i + len(bare)] == bare)
        self.prefix, self.suffix = full[:at], full[at + len(bare):]  # the start and end tokens of a window
        self.size = config["piily_max_tokens"] - len(self.prefix) - len(self.suffix)

        # member[tag, k] = 1 when the tag is the B- or I- tag of class k
        tags = [config["id2label"][str(i)] for i in range(len(config["id2label"]))]
        self.member = np.array([[tag[2:] == name for name in self.classes] for tag in tags], dtype=np.float32)
        # with more classes than the default ones, a token that the default classes mask keeps its default class
        default = set(policies["default"])
        inner = np.array([name in default for name in self.classes])
        self.inner = np.flatnonzero(inner) if default < set(self.classes) else None

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(folder / onnx_file), options, providers=["CPUExecutionProvider"])

    def _windows(self, n):
        """Token ranges that cover n tokens. The last window is moved back so that it is full size."""
        if n <= self.size:
            return [(0, n)]
        starts = [min(start, n - self.size) for start in range(0, n - self.overlap, self.size - self.overlap)]
        return [(start, start + self.size) for start in starts]

    def _class_probabilities(self, ids):
        """Per token: the probability of each class. Where windows overlap, a token takes the window in which it is
        farthest from a cut edge."""
        n = len(ids)
        result = np.zeros((n, len(self.classes)), dtype=np.float32)
        best = np.full(n, -1.0)
        for start, end in self._windows(n):
            sequence = self.prefix + ids[start:end] + self.suffix
            feeds = {"input_ids": np.array([sequence], dtype=np.int64),
                     "attention_mask": np.ones((1, len(sequence)), dtype=np.int64)}
            logits = self.session.run(None, feeds)[0][0, len(self.prefix):len(self.prefix) + end - start]
            exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
            probabilities = (exp / exp.sum(axis=-1, keepdims=True)) @ self.member
            position = np.arange(start, end)
            left = np.inf if start == 0 else position - start
            right = np.inf if end == n else end - 1 - position
            margin = np.minimum(left, right) * np.ones(end - start)
            better = margin > best[start:end]
            result[start:end][better] = probabilities[better]
            best[start:end][better] = margin[better]
        return result

    def detect(self, text):
        """The spans to mask: a list of (start, end, class), character positions in `text`."""
        encoding = self.tokenizer.encode(text, add_special_tokens=False)
        if not encoding.ids:
            return []
        offsets = encoding.offsets
        probabilities = self._class_probabilities(encoding.ids)
        masked = probabilities.sum(axis=1) > self.threshold
        top = probabilities.argmax(axis=1)
        if self.inner is not None:
            inside = probabilities[:, self.inner]
            top = np.where(inside.sum(axis=1) > self.threshold, self.inner[inside.argmax(axis=1)], top)

        spans, run = [], []  # run = the tokens of the open span

        def close():
            if run:
                start, end = offsets[run[0]][0], offsets[run[-1]][1]
                while start < end and text[start].isspace():
                    start += 1
                while end > start and text[end - 1].isspace():
                    end -= 1
                if start < end:
                    spans.append((start, end, self.classes[top[run[0]]]))
                run.clear()

        for index, (start, _) in enumerate(offsets):
            if index + 1 < len(offsets) and offsets[index + 1][0] == start:
                continue  # a prefix token of the tokenizer: it shares its first character with the next token
            if not masked[index] or (run and top[index] != top[run[0]]):
                close()
            if masked[index]:
                run.append(index)
        close()
        return whole_words(text, spans)


GROW_MOST = 8  # characters that a span can grow on each side, see whole_words


def _in_word(text, i):
    """A letter or a digit, or one of . , between two digits: "2.17" is one word."""
    return text[i].isalnum() or (text[i] in ".," and 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit())


def whole_words(text, spans):
    """No span stops inside a word, and the masked pieces of one key or token are one span.

    1. A span that starts or ends inside a word grows to the edge of the word, by GROW_MOST characters at most:
       a longer rest is another field of a record without spaces, and stays as it is.
    2. Where two spans then share a word, the first one keeps the word.
    3. Two spans of the same class become one span when the text between them holds only letters, digits and - _ .
       (the characters of a key or a token)."""
    result = []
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


def mask(text, spans):
    """Replace each span by its class name in square brackets."""
    for start, end, label in sorted(spans, reverse=True):
        text = text[:start] + f"[{label}]" + text[end:]
    return text
