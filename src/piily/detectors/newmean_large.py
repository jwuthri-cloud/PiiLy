"""newmean-ai/pii-large (Apache-2.0): mMiniLMv2-L6-H384 student, 24.4M parameters, 54 languages.

Files used, Hugging Face revision 19a761b6 (main; model release v1.1.0): onnx/model_q4e.onnx
(15.5 MB, 4-bit weights and embeddings, the SDK default file for this size; its SHA-256
576a030d... is the value SDK 1.6.2 pins), tokenizer.json, config.json ("id2label": 13 labels as
BIO, 27 logits; "window": 256, "stride": 64). The word and emoji tables come from the SDK source
at commit 4b63a4c1 of github.com/newmean-ai/pii (js/src/word_tables.ts, js/src/pictographic.ts;
Apache-2.0).

This module reproduces `detect()` of the authors' SDK (@newmean-ai/pii 1.6.2) with its default
options, for plain text. Source of each step, all under js/src/ of that commit:
- emoji.ts: emoji runs and keycap marks are removed from the text the model reads (keepEmoji false)
  and never masked; a span that held an emoji run is split there.
- redactor.ts, decode.ts makeWindows: windows of 256 tokens including <s> and </s>, 64 tokens of
  overlap; a token in two windows takes the window where it is farther from an edge (bestTags).
  The core's windows() and merge_windows() give the same result for these sizes.
- engines/onnxruntime.ts: one text at a time, batches of 8 windows, padded with the tokenizer's
  <pad> id. (The SDK's default engine is its own WebAssembly engine; its authors state that both
  engines give the same spans.)
- sensitivity 0 (default): nothing is added to the O logit, so the tag is the plain argmax.
- decode.ts decodeSpans, mergeAdjacent: BIO tags to spans; same-label spans with only white space
  between them become one span.
- redactor.ts combine, without regex spans: spans that overlap become one span. Two tokens can
  cover the same character (a lone "▁" token and the token after it; "½" read as "1", "⁄", "2").
- table.ts snapGraphemes with wholeWords true (default since SDK 1.3.0): a span that starts or ends
  inside a word is widened to the whole word; spans that then overlap become one span.

Left out: the regex layer, strictShortNames, the allow and block lists (all off by default), table
mode, and the last SDK step that widens spans to whole grapheme clusters (it needs a grapheme
segmenter, which is not among this project's packages; the SDK itself skips the step where
Intl.Segmenter is missing).

One difference from the SDK: white space at the edge of a span is cut, as for every detector of
this project. It only occurs when the text holds the string "<mask>" after white space (the
tokenizer reads that string as its mask token and gives it the white space before it).

Known limits:
- The model has no label for plain dates, ages, IP addresses or places written alone. It learned
  IP addresses as ID_NUMBER, so this detector never returns IP_ADDRESS.
- The model tags an organisation only when a person belongs to it, and dates only as birth dates
  (model card).
- Without the grapheme step, a span edge can fall inside a character cluster in scripts written
  without spaces (Thai, Khmer, ...). Not expected for Latin-script text.
- tokenizer.json is read with Hugging Face `tokenizers`; the SDK uses its own port of the same
  tokenizer (tokenizer.web.json). The two were not compared token by token here. The SDK's own
  checks for this model file (js/test/words.test.ts) give the same output with this module.
- The SDK was not run here. Each step was compared with a line-by-line copy of the SDK source.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from itertools import accumulate

from .. import hub
from ..types import Span
from .onnx_token_classifier import OnnxTokenClassifier, TokenClassifierSpec, merge_windows, split_tag, windows

NAME = "newmean_large"

# Level 2 labels are indirect identifiers: PERSON_L2 is a surname with a title, a nickname or
# initials; URL_L2 is a link that does not point to a person (technical report, section 3).
LABEL_MAP = {
    "PERSON": "PERSON", "PERSON_L2": "PERSON",
    "EMAIL": "EMAIL",
    "PHONE": "PHONE",
    "ADDRESS": "ADDRESS",
    "ID_NUMBER": "ID_NUMBER",
    "FINANCIAL": "FINANCIAL",
    "ORG": "ORG",
    "USERNAME": "USERNAME",
    "URL": "URL", "URL_L2": "URL",
    "DATE_OF_BIRTH": "DATE_OF_BIRTH",
    "SECRET": "SECRET",
}

SPEC = TokenClassifierSpec(
    name=NAME,
    repo="newmean-ai/pii-large",
    revision="19a761b64f0850e196d413f55a981c17ebc784a6",
    model_file="onnx/model_q4e.onnx",
    tokenizer_file="tokenizer.json",
    config_file="config.json",
    label_map=LABEL_MAP,
    max_tokens=256,
    overlap_tokens=64,
)

_SDK_SOURCE = "https://raw.githubusercontent.com/newmean-ai/pii/4b63a4c142aab3f35b202fc07254f3a626430beb/js/src/"
_PICTOGRAPHIC_SHA256 = "52743e44776af203657dbf3d7dc6c2b6d81d7b0e6f7ba594f7e032dc6864a4c3"
_WORD_TABLES_SHA256 = "a9bd293262e2d9c19e214bd8c553fe4d8e51ca3ab0a507c196f1f497e5ec86c3"

_JS_SPACE = "\t\n\v\f\r \u00a0\u1680" + "".join(map(chr, range(0x2000, 0x200B))) + "\u2028\u2029\u202f\u205f\u3000\ufeff"  # JavaScript \s
_KEYCAP_MARKS = "\ufe0f\u20e3"
_EMOJI_PARTS = "\u200d\ufe0e\ufe0f\u20e3\U0001f3fb-\U0001f3ff\U000e0020-\U000e007f"  # joiner, selectors, skin tones, tags
_REGIONAL_INDICATORS = "\U0001f1e6-\U0001f1ff"
_WORD_JOINERS = "'\u2019-\u2010"  # apostrophes and hyphens join two words: O'Brien, Jean-Luc
_HANGUL = re.compile("[\u1100-\u11ff\u3130-\u318f\ua960-\ua97f\uac00-\ud7ff\uffa0-\uffdc]")
_LONGEST_PARTICLE = 3  # table.ts particlesOnly tries pieces of 1 to 3 characters

ModelSpan = tuple[int, int, str]  # start, end, model label


def _sdk_constant(source: str, name: str) -> str:
    """The value text of `const <name> = <value>;` in a TypeScript file of the SDK."""
    match = re.search(rf"const {name}\b[^=]*= (.*?);", source, re.DOTALL)
    if match is None:
        raise ValueError(f"constant {name} is missing from the SDK table file")
    return match.group(1)


def _numbers(value: str) -> list[int]:
    if not re.fullmatch(r"\[[\d,\s]+\]", value):
        raise ValueError(f"expected a list of decimal numbers, got {value[:40]!r}")
    return [int(number) for number in re.findall(r"\d+", value)]


def decode_spans(text: str, offsets: list[tuple[int, int]], tags: list[str]) -> list[ModelSpan]:
    """decode.ts decodeSpans and mergeAdjacent in one pass."""
    spans: list[list] = []
    inside = False  # the previous token was part of spans[-1]
    for (start, end), tag in zip(offsets, tags, strict=True):
        if start == end:  # decodeSpans skips a token without characters
            continue
        prefix, label = split_tag(tag)
        if label is None:
            inside = False
            continue
        same_label = bool(spans) and spans[-1][2] == label
        if same_label and (inside and prefix != "B" or not text[spans[-1][1]:start].strip(_JS_SPACE)):
            spans[-1][1] = end
        else:
            spans.append([start, end, label])
        inside = True
    return [(start, end, label) for start, end, label in spans]


def merge_overlapping(spans: list[tuple[int, int, str, int]]) -> list[ModelSpan]:
    """Spans (start, end, label, length) in start order: spans that overlap become one span with the
    label of the longest one (the earlier one on a tie)."""
    merged: list[list] = []
    longest = 0
    for start, end, label, length in spans:
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
            if length > longest:
                merged[-1][2], longest = label, length
        else:
            merged.append([start, end, label])
            longest = length
    return [(start, end, label) for start, end, label in merged]


def combine(spans: list[ModelSpan]) -> list[ModelSpan]:
    """redactor.ts combine for model spans, with every label enabled."""
    return merge_overlapping(sorted(
        ((start, end, label, end - start) for start, end, label in spans), key=lambda span: (span[0], -span[1])))


def kept_positions(removed: re.Pattern[str], text: str) -> list[int]:
    """The index in `text` of every character that no match of `removed` covers."""
    keep: list[int] = []
    at = 0
    for match in removed.finditer(text):
        keep.extend(range(at, match.start()))
        at = match.end()
    keep.extend(range(at, len(text)))
    return keep


def restore_spans(text: str, spans: list[ModelSpan], keep: list[int]) -> list[ModelSpan]:
    """emoji.ts restoreSpans: spans of the stripped text, in the offsets of `text`.

    A span is split where an emoji run was removed inside it, and the pieces lose the white
    space next to the run. Keycap marks never split a span: they stay with their character.
    """
    def marks_only(start: int, end: int) -> bool:
        return all(ch in _KEYCAP_MARKS for ch in text[start:end])

    restored: list[ModelSpan] = []
    for span_start, span_end, label in spans:
        piece = span_start
        while piece < span_end:
            piece_end = piece + 1
            while piece_end < span_end and marks_only(keep[piece_end - 1] + 1, keep[piece_end]):
                piece_end += 1
            start, end = keep[piece], keep[piece_end - 1] + 1
            next_kept = keep[piece_end] if piece_end < len(keep) else len(text)
            while end < next_kept and text[end] in _KEYCAP_MARKS:
                end += 1
            while piece > span_start and start < end and text[start] in _JS_SPACE:
                start += 1
            while piece_end < span_end and end > start and text[end - 1] in _JS_SPACE:
                end -= 1
            if start < end:
                restored.append((start, end, label))
            piece = piece_end
    return restored


def policy_span(text: str, start: int, end: int, label: str) -> Span:
    """The span with its policy label, without white space at its edges."""
    value = text[start:end]
    if not value.strip():
        raise ValueError(f"{NAME}: span {start}-{end} holds no character to mask")
    return Span(start + len(value) - len(value.lstrip()), end - len(value) + len(value.rstrip()), LABEL_MAP[label])


class NewmeanDetector(OnnxTokenClassifier):
    def __init__(self, threads: int) -> None:
        super().__init__(SPEC, threads=threads)
        entities = {entity for _, entity in map(split_tag, self.id2label.values()) if entity is not None}
        if entities != LABEL_MAP.keys():
            raise KeyError(f"{NAME}: LABEL_MAP and the model's labels differ: {sorted(entities ^ LABEL_MAP.keys())}")
        self.pad_id = self.tokenizer.token_to_id("<pad>")  # config.json has no pad_token_id; the SDK pads with this id

        pictographic = _numbers(_sdk_constant(
            hub.url_file(_SDK_SOURCE + "pictographic.ts", _PICTOGRAPHIC_SHA256).read_text(encoding="utf-8"), "PICTOGRAPHIC"))
        emoji_base = _REGIONAL_INDICATORS + "".join(
            f"{chr(low)}-{chr(high)}" for low, high in zip(pictographic[0::2], pictographic[1::2], strict=True))
        # An emoji run, or the marks of a keycap (a digit, "#" or "*", an optional U+FE0F, U+20E3).
        self.emoji = re.compile(f"[{emoji_base}][{emoji_base}{_EMOJI_PARTS}]*|(?<=[0-9#*])\ufe0f?\u20e3")

        word_tables = hub.url_file(_SDK_SOURCE + "word_tables.ts", _WORD_TABLES_SHA256).read_text(encoding="utf-8")
        # Letters, digits and marks (Unicode 17.0) outside the scripts written without spaces.
        word_ranges = list(accumulate(_numbers(_sdk_constant(word_tables, "DELTAS"))))
        self.word_range_starts, self.word_range_ends = word_ranges[0::2], word_ranges[1::2]
        self.particles = frozenset(re.findall(r'"([^"]+)"', _sdk_constant(word_tables, "KO_PARTICLES")))
        self.max_particle_run = int(_sdk_constant(word_tables, "MAX_PARTICLE_RUN"))

    def detect(self, texts: list[str]) -> list[list[Span]]:
        return [self._detect(text) for text in texts]

    def _detect(self, text: str) -> list[Span]:
        if self.emoji.search(text):
            spans = restore_spans(text, self._model_spans(self.emoji.sub("", text)), kept_positions(self.emoji, text))
        else:
            spans = self._model_spans(text)
        return [policy_span(text, *span) for span in self._whole_words(text, combine(spans))]

    def _model_spans(self, text: str) -> list[ModelSpan]:
        encoding = self.tokenizer.encode(text, add_special_tokens=False)
        if not encoding.ids:
            return []
        token_windows = windows(len(encoding.ids), self.window_size, self.spec.overlap_tokens)
        parts = []
        for at in range(0, len(token_windows), self.batch_size):
            batch = token_windows[at:at + self.batch_size]
            tag_ids = self._run([encoding.ids[start:end] for start, end in batch])
            parts.extend((start, end, row[:end - start]) for (start, end), row in zip(batch, tag_ids, strict=True))
        tags = [self.id2label[int(tag)] for tag in merge_windows(len(encoding.ids), parts)]
        return decode_spans(text, encoding.offsets, tags)

    def _whole_words(self, text: str, spans: list[ModelSpan]) -> list[ModelSpan]:
        """table.ts snapGraphemes with words=true, without its grapheme step.

        Spans that overlap after widening become one span with the label of the span that was
        longest before widening (the earlier one on a tie).
        """
        widened = [(self._word_start(text, start), self._word_end(text, end), label, end - start) for start, end, label in spans]
        return merge_overlapping(sorted(widened, key=lambda span: span[0]))

    def _is_word_char(self, ch: str) -> bool:
        at = bisect_right(self.word_range_starts, ord(ch)) - 1
        return at >= 0 and ord(ch) <= self.word_range_ends[at]

    def _same_word(self, ch: str, hangul: bool) -> bool:
        """A word ends where Hangul meets another word character ("010-1234-5678입니다")."""
        return self._is_word_char(ch) and bool(_HANGUL.match(ch)) == hangul

    def _word_start(self, text: str, at: int) -> int:
        """table.ts wordStart: start of the word that text[at] belongs to; `at` if it is not a word character."""
        if at >= len(text) or not self._is_word_char(text[at]):
            return at
        hangul = bool(_HANGUL.match(text[at]))
        while at > 0:
            joined = text[at - 1] in _WORD_JOINERS and at > 1 and self._same_word(text[at - 2], hangul)
            if not joined and not self._same_word(text[at - 1], hangul):
                break
            at -= 1
        return at

    def _word_end(self, text: str, at: int) -> int:
        """table.ts wordEnd: end of the word that text[at - 1] belongs to; `at` if it is not a word
        character, or if it is Hangul and the rest of the word is only Korean particles."""
        if at <= 0 or not self._is_word_char(text[at - 1]):
            return at
        hangul = bool(_HANGUL.match(text[at - 1]))
        end = at
        while end < len(text):
            joined = text[end] in _WORD_JOINERS and end + 1 < len(text) and self._same_word(text[end + 1], hangul)
            if not joined and not self._same_word(text[end], hangul):
                break
            end += 1
        return at if hangul and self._particles_only(text[at:end]) else end

    def _particles_only(self, rest: str) -> bool:
        """table.ts particlesOnly: `rest` is a run of Korean particles ("님께" = 님 + 께)."""
        if not 0 < len(rest) <= self.max_particle_run:
            return False
        splits = [True]  # splits[i]: rest[:i] is a run of particles
        for end in range(1, len(rest) + 1):
            starts = range(max(0, end - _LONGEST_PARTICLE), end)
            splits.append(any(splits[start] and rest[start:end] in self.particles for start in starts))
        return splits[-1]


def load(threads: int = 4) -> NewmeanDetector:
    return NewmeanDetector(threads)
