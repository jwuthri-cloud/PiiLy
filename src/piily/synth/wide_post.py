"""Post transforms of the wide generator: code changes of a labelled document that keep its labels right.

These are the variations of stage "post" in taxonomy.VARIATIONS. Each one changes the text after labelling:
- zero_width_or_homoglyph: zero-width characters, look-alike letters or full-width digits inside a value.
- split_over_lines: one to three values broken by a line break, a hyphen at the line end, the '>' marks of a
  quoted mail or the indentation of a column. A value is broken at one of its spaces; inside a word only a name or an
  address, with a hyphen. A value of one word that takes no hyphen (a URL, a card number, a host name) stays whole.
- typographic_noise: quote marks, brackets, punctuation, an emoji or a '#' that touch a value. Only where a person types in a
  casual register (Draft.casual): a layout of CASUAL_LAYOUTS or a domain of CASUAL_DOMAINS. A clinic report, the letter of an
  office and a form hold no emoji and no '#'; such a document stays as it is. A line of a key block or a private key and a
  value inside a string with a syntax (a URL, a query, a connection string) get no mark.
- ocr_noise: a label and its value on different lines, broken columns, O/0 and l/1 confusion, lost accents,
  a stamp word inside a line.
- pdf_text_layer: lines wrapped at a fixed width (also inside values), hyphens and soft hyphens, ligatures,
  two columns side by side, a running head and page numbers (none where the text holds a page mark already).

    doc = apply(doc, variation_ids, rng)

A mark must not give the label away. The first three variations choose values. For each value that they change,
they change a stretch of words outside the spans in the same way (Outside.stretch: about as long as the value; for
full-width digits, words with about as many digits). So about half of the marks of a document stand outside every
span. A value with no such stretch in its document stays as it is. The last two variations go over the whole text
and do not choose values.

Data files. A document of a layout of DATA_FILES is read by a program and must stay valid:
- Only the variations of DATA_FILE_VARIATIONS change it. The others break lines or put signs into the text; they
  leave a data file as it is.
- Draft.fixed holds the characters that no transform changes, with nothing put between two of them:
  json: all but the text of the string values (the keys, the bare numbers, true, false, null and the signs);
  xml: the tags, comments, processing instructions and CDATA sections (the text of the elements is free);
  csv: the first row (the names of the columns), the quote mark and the signs that can be a delimiter;
  config: the key and the separator of a line, the first word of a line without a separator, a section head, a
  value that is a number, and an unquoted value outside the spans (a switch, the name of a mode);
  every layout: an escape (ESCAPE).

Forms and tables. A person fills in the values of a form; the labels and the headers are printed. In the layouts of
LABEL_LAYOUTS the characters outside the spans that belong to a field label or to a column header are fixed too:
  form, table, key_value: in a line with columns (a "|", a tab or a gap of two or more spaces), all of the line; in another
  line with a label, the label up to its separator ("Name:", "key ="); a line with neither that is no sentence of
  SENTENCE_WORDS words or more with a full stop, "!", "?" or "…" at its end (a title, a section head, a line of boxes);
  fixed_width: all of the file (the tags of a record format are its labels: ":70:", "1 NAME").
A span is never fixed by these rules: the noise inside a value is what the variation is for. So a look-alike letter or a
zero-width character stands inside a value, inside the free text of a form (a sentence, the unlabelled value of a field) or
nowhere. A file of fixed-width records has no free text: no transform that pairs a value with a stretch changes it.

Dialogues. The program that shows a chat or a transcript writes the head of each line: the time stamp and the speaker before
the first ": " ("[18.4.2026, 8:45] Erich: ", "02/08/2022 09:02 - Christian: ", "[15/01/2023, 21.28 h] Me: "). In the layouts
of DIALOGUE_LAYOUTS, zero_width_or_homoglyph, typographic_noise and split_over_lines change no value and no word of a head
(Draft.heads), and split_over_lines does not quote a paragraph ('> ' before every line of a chat is no chat).

How the spans follow the text. A Draft holds one Char for each character of the document. A transform changes
what a Char shows, inserts a Char or moves Chars; it never edits offsets. Draft.runs() then reads the spans
from the Chars:
- A span never crosses a line break: a value on two lines gives one span per line, with the same class and
  the same entries in meta["span_types"] and meta["span_sources"].
- A span starts and ends on a character of the value. Inserted characters at its ends (a quote mark, the
  hyphen of a line end, a soft hyphen before a line break) and white space are outside.
- A character that a transform puts inside a value (a zero-width character, a soft hyphen) stays inside the
  span: a span is never cut into fragments on one line.
- A character that is replaced (a look-alike letter, "0" for "O", "e" for "é", a ligature) stays in its span.

Places without a label. meta["no_label"] of a document of the wide generator lists [start, end, kind] for each string that has
no label on purpose (a look-alike of the sheet, a cell of a plain column of a block). The entries follow their characters as the
spans do (Draft.unlabelled): an entry starts and ends on a character of the old place that shows something; a place on two lines gives
one entry per line; a character that a transform puts inside the place stays inside. No transform chooses a place: it is text
outside the spans. Three rules keep a place as the writer side gave it. No word and no mark of a transform stands inside a place: the
stamp word of ocr_noise never goes into a space inside a place, and typographic_noise puts no mark next to such a space. And
pdf_text_layer repeats the first line of the document only when it holds no place (the copy of a look-alike would stand in the
text without an entry). A document without the key gets none. ValueError for a key that is no list of [start, end, kind] with
whole-number offsets inside the text, for an entry that shows nothing, and for an entry that overlaps a span or another entry.

A variation that finds nothing to change in a document (no span of its classes, no long line) leaves the
document as it is. meta["post_applied"] lists the variations that changed the text.

A transform adds no personal value: a stamp word, a page number and a copy of the first line of the document
(only when that line holds no span and no place without a label) are the only words it adds.
"""

from __future__ import annotations

import random
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence, Set
from dataclasses import dataclass
from functools import partial
from itertools import accumulate
from typing import NamedTuple

from ..types import Doc, Span
from . import taxonomy

ZERO_WIDTH = ("​", "‌", "‍", "⁠", "﻿")
SOFT_HYPHEN = "­"
# Latin letter -> the Cyrillic letter that looks the same.
HOMOGLYPHS = dict(zip("aceopxyisjABCEHKMOPTX", "асеорхуіѕјАВСЕНКМОРТХ"))
FULL_WIDTH_DIGITS = {str(digit): chr(0xFF10 + digit) for digit in range(10)}
OCR_CONFUSIONS = {"O": "0", "0": "O", "l": "1", "1": "l", "I": "l", "S": "5", "5": "S", "B": "8", "8": "B", "Z": "2", "m": "rn"}
LIGATURES = {"ff": "ﬀ", "fi": "ﬁ", "fl": "ﬂ"}
# (before, after) a value
PAIRS = (("«", "»"), ("“", "”"), ("„", "“"), ("‘", "’"), ('"', '"'), ("(", ")"), ("[", "]"), ("<", ">"), ("*", "*"), ("**", "**"), ("`", "`"))
TRAILING = (".", ",", ";", ":", "!", "?", "…", "...", "!!", "?!")
# An escape inside a value of a data file: an XML character reference ("Am&#233;lie", "&amp;") or a backslash escape of JSON ("Am\u00e9lie",
# "08\/25"). The file does not parse any more when a character of an escape changes or a character is put inside one.
ESCAPE = re.compile(r"&#?\w+;|\\u[0-9a-fA-F]{4}|\\.")
DATA_FILES = frozenset({"json", "xml", "csv", "config"})  # layouts that a program reads: see the module text
DATA_FILE_VARIATIONS = frozenset({"zero_width_or_homoglyph"})  # the variations that change a data file
LABEL_LAYOUTS = frozenset({"form", "table", "key_value", "fixed_width"})  # layouts with printed labels and headers: see the module text
COLUMNS = re.compile(r"\||\t|(?<=\S) {2,}(?=\S)")  # what stands between two columns of a line
LABEL_END = re.compile(r":(?=\s|$)|=")  # the separator after a field label
SENTENCE_WORDS = 5  # a line without a label and without columns is free text only with this many words and a sentence mark at its end
SENTENCE_ENDS = (".", "!", "?", "…")
# Where a person types in a casual register: the same layouts and domains as wide_sheets.LOOSE_REGISTER_LAYOUTS and wide_sheets.PRIVATE_DOMAINS.
CASUAL_LAYOUTS = frozenset({"chat", "short_text", "transcript", "subtitle", "prompt", "email"})
CASUAL_DOMAINS = frozenset({"family", "social", "community", "assistant", "gaming"})
DIALOGUE_LAYOUTS = frozenset({"chat", "transcript", "subtitle"})  # layouts whose lines start with a head that a program writes (Draft.heads)
JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
JSON_KEY_END = re.compile(r"\s*:")  # what follows a string that is a key
XML_MARKUP = re.compile(r"""<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|<(?:[^<>"']|"[^"]*"|'[^']*')*>""", re.DOTALL)
CSV_SIGNS = '",;|\t'  # the quote mark and the delimiters of a CSV file
CONFIG_COMMENT = re.compile(r"\s*(?:#|;|//)")
CONFIG_SECTION = re.compile(r"\s*\[.*\]\s*$")
# The start of a config line that is not its value: "export KEY=", "key: ", "- key: "; without a separator, the first word ("Host ", "server_name ").
CONFIG_HEAD = re.compile(r"\s*(?:-\s+)?(?:(?:export|set)\s+)?[^\s=:]+\s*(?:=|:(?=\s|$))\s*|\s*\S+\s*")
CONFIG_NUMBER = re.compile(r"[-+]?[\d.,_]+")
EMOJI = ("📞", "📧", "👉", "✅", "⭐", "🔥", "📍", "👍", "❗", "🙏")
STAMPS = {
    "en": ("COPY", "PAID", "RECEIVED", "ORIGINAL", "CONFIDENTIAL", "DRAFT", "VOID"),
    "fr": ("COPIE", "PAYÉ", "REÇU", "ORIGINAL", "CONFIDENTIEL", "ANNULÉ"),
    "es": ("COPIA", "PAGADO", "RECIBIDO", "ORIGINAL", "CONFIDENCIAL", "ANULADO"),
    "de": ("KOPIE", "BEZAHLT", "EINGEGANGEN", "ORIGINAL", "VERTRAULICH", "ENTWURF"),
    "it": ("COPIA", "PAGATO", "RICEVUTO", "ORIGINALE", "RISERVATO", "ANNULLATO"),
    "pt": ("CÓPIA", "PAGO", "RECEBIDO", "ORIGINAL", "CONFIDENCIAL", "ANULADO"),
}
PAGE_NUMBERS = {
    "en": ("Page {n} of {m}", "Page {n}", "- {n} -"), "fr": ("Page {n} sur {m}", "Page {n}", "- {n} -"), "es": ("Página {n} de {m}", "Pág. {n}", "- {n} -"),
    "de": ("Seite {n} von {m}", "Seite {n}", "- {n} -"), "it": ("Pagina {n} di {m}", "Pag. {n}", "- {n} -"), "pt": ("Página {n} de {m}", "Pág. {n}", "- {n} -"),
}
WORD_CLASSES = ("PERSON_NAME", "STREET_ADDRESS")  # values of words: a line break inside one of their words takes a hyphen
MIN_SPLIT_LENGTH = 8  # a shorter value is not broken over two lines
MAX_SPLITS = 3  # values that one document breaks over two lines: a real text wraps a few values, not every line of a key block
SPLIT_KINDS = ("break", "break", "quote", "column", "hyphen")
MAX_RUNNING_HEAD = 60  # a longer first line is not repeated as the head of each page
# A page mark that the writer wrote: "Page 1/1", "Pagina 2 di 2", "Seite 3", "Pág. 2", or a line that is "- 2 -".
PAGE_MARK = re.compile(r"(?i)(?<![^\W_])(?:pages?|pagina|página|seite|pág\.|pag\.)\s*\d+|^[ \t]*-[ \t]*\d+[ \t]*-[ \t]*$", re.MULTILINE)
KEY_CLASS = "PRIVATE_KEY"  # the class of the lines of a key block and of a private key on one line
KEY_BLOCK_END = re.compile(r"-----(?:BEGIN|END) [A-Z0-9 ]+-----")  # the first and the last line of a key block
# What stands right before and right after a value that a person can type marks around: white space or an end of the text, and after the value
# also a sentence mark or a closing bracket before white space. A value inside a string with a syntax ("//host:3306", "user=anna&") has neither.
TYPED_BEFORE, TYPED_AFTER = re.compile(r"(?:^|[\s(])$"), re.compile(r"[.,;:!?)]?(?:\s|$)")


@dataclass(eq=False)
class Char:
    """One character of the document, or a string that a transform inserted. Two Chars are equal only if they are the same object."""

    text: str  # what the document shows now: the character, its replacement, "" (a ligature took it) or the inserted string; a line break is always "\n" alone
    source: int | None  # index of the character in the text before apply(); None: inserted
    span: int | None  # index of the span the character belongs to; an inserted Char with a span stays inside that span


class Run(NamedTuple):
    """A span of the document as it is now, or a stretch of words outside the spans: Draft.chars[first:end], on one line."""

    span: int | None  # index of the span before apply(); None: a stretch outside the spans
    first: int
    end: int


def _fixed(doc: Doc) -> frozenset[int]:
    """The indexes of the characters of doc.text that no transform changes (the module text says which, for each layout)."""
    text, layout = doc.text, doc.meta["layout"]
    fixed = {index for match in ESCAPE.finditer(text) for index in range(*match.span())}
    if layout == "json":
        values = [match for match in JSON_STRING.finditer(text) if not JSON_KEY_END.match(text, match.end())]
        fixed |= set(range(len(text))) - {index for match in values for index in range(match.start() + 1, match.end() - 1)}
    elif layout == "xml":
        fixed |= {index for match in XML_MARKUP.finditer(text) for index in range(*match.span())}
    elif layout == "csv":
        first_row = next((match for match in re.finditer(r"[^\n]+", text) if not match.group().startswith("#")), None)
        fixed |= {index for index, char in enumerate(text) if char in CSV_SIGNS} | set(range(*first_row.span()) if first_row else ())
    elif layout == "config":
        labelled = {index for span in doc.spans for index in range(span.start, span.end)}
        start = 0
        for line in text.split("\n"):
            if line.strip() and not CONFIG_COMMENT.match(line):
                head = len(line) if CONFIG_SECTION.match(line) else CONFIG_HEAD.match(line).end()
                value = line[head:].strip()
                whole = CONFIG_NUMBER.fullmatch(value) is not None
                quoted = value[:1] in ("'", '"')
                fixed |= {start + index for index in range(len(line)) if index < head or whole or not (quoted or start + index in labelled)}
            start += len(line) + 1
    elif layout in LABEL_LAYOUTS:
        labelled = {index for span in doc.spans for index in range(span.start, span.end)}
        start = 0
        for line in text.split("\n"):
            fixed |= {start + index for index in range(_printed(line, layout)) if start + index not in labelled}
            start += len(line) + 1
    return frozenset(fixed)


def _printed(line: str, layout: str) -> int:
    """How many characters at the start of a line of a form, a table or a file of records are a label or a header (LABEL_LAYOUTS in the
    module text): all of the line, the label with its separator, or none (a sentence)."""
    if layout == "fixed_width" or COLUMNS.search(line.strip()):
        return len(line)
    label = LABEL_END.search(line)
    if label:
        return label.end()
    sentence = len(line.split()) >= SENTENCE_WORDS and line.rstrip().endswith(SENTENCE_ENDS)
    return 0 if sentence else len(line)


class Draft:
    """A document while the transforms change it."""

    def __init__(self, doc: Doc) -> None:
        types, sources = doc.meta.get("span_types"), doc.meta.get("span_sources")
        for key, entries in (("span_types", types), ("span_sources", sources)):
            if not isinstance(entries, list) or len(entries) != len(doc.spans):
                raise ValueError(f"{doc.id}: meta[{key!r}] must be a list with one entry for each of the {len(doc.spans)} spans")
        self.layout = doc.meta.get("layout")
        if self.layout not in taxonomy.LAYOUTS:
            raise ValueError(f"{doc.id}: meta['layout'] must be a layout of taxonomy.LAYOUTS, not {self.layout!r}")
        domain = doc.meta.get("domain")
        if domain not in taxonomy.DOMAIN:
            raise ValueError(f"{doc.id}: meta['domain'] must be a domain of taxonomy.DOMAINS, not {domain!r}")
        self.casual = self.layout in CASUAL_LAYOUTS or domain in CASUAL_DOMAINS
        self.fixed = _fixed(doc)
        self.base = doc
        self.chars = [Char(char, index, None) for index, char in enumerate(doc.text)]
        self.labels = [span.label for span in doc.spans]
        self.types, self.sources = list(types), list(sources)
        end = 0
        for number, span in enumerate(doc.spans):
            if not end <= span.start < span.end <= len(doc.text):
                raise ValueError(f"{doc.id}: the span {span} is outside the text, out of order or overlaps the span before it")
            for char in self.chars[span.start:span.end]:
                char.span = number
            end = span.end
        self.no_label: list[list] | None = None  # None: a document without the key
        in_place: set[int] = set()
        if "no_label" in doc.meta:
            self.no_label = doc.meta["no_label"]
            if not isinstance(self.no_label, list):
                raise ValueError(f"{doc.id}: meta['no_label'] must be a list of [start, end, kind], not {self.no_label!r}")
            for entry in self.no_label:
                if not (isinstance(entry, list) and len(entry) == 3 and isinstance(entry[2], str) and all(type(offset) is int for offset in entry[:2])
                        and 0 <= entry[0] < entry[1] <= len(doc.text) and doc.text[entry[0]:entry[1]].strip()):
                    raise ValueError(f"{doc.id}: meta['no_label'] must be a list of [start, end, kind] inside the text that show something, not {entry!r}")
                place = range(entry[0], entry[1])
                if any(self.chars[index].span is not None for index in place):
                    raise ValueError(f"{doc.id}: the no_label entry {entry} overlaps a span")
                if not in_place.isdisjoint(place):
                    raise ValueError(f"{doc.id}: the no_label entry {entry} overlaps another entry")
                in_place.update(place)
        self.in_place = frozenset(in_place)  # the indexes of the characters of the old text that stand in a place without a label

    def runs(self) -> list[Run]:
        """The spans as the Chars give them now, in the order of the text (see the module text)."""
        runs: list[Run] = []
        span: int | None = None  # the span of the run that is open
        first = end = 0
        for index, char in enumerate(self.chars):
            if span is not None and (char.span != span or char.text == "\n"):
                runs.append(Run(span, first, end))
                span = None
            if char.span is not None and char.source is not None and char.text.strip():  # a character of the value that shows something
                if span is None:
                    span, first = char.span, index
                end = index + 1
        return runs + ([Run(span, first, end)] if span is not None else [])

    def targets(self, classes: Sequence[str] = taxonomy.EVERY_CLASS, min_length: int = 1) -> list[tuple[Char, Char]]:
        """The first and the last Char of every run of these classes. Indexes move when Chars are inserted; the Chars of a run do not change."""
        return [(self.chars[run.first], self.chars[run.end - 1]) for run in self.runs()
                if (classes == taxonomy.EVERY_CLASS or self.labels[run.span] in classes) and run.end - run.first >= min_length]

    def place(self, target: tuple[Char, Char]) -> Run:
        """Where a target stands now: a value of targets() or a stretch of Outside."""
        first = self.chars.index(target[0])
        return Run(target[0].span, first, self.chars.index(target[1], first) + 1)

    def free(self, char: Char) -> bool:
        """True for a character of the old text that a transform may change (Draft.fixed)."""
        return char.source is not None and char.source not in self.fixed

    def gaps(self, first: int, end: int) -> list[int]:
        """The indexes inside chars[first:end] where a character may be put: next to a character that may change."""
        return [index for index in range(first + 1, end) if self.free(self.chars[index - 1]) or self.free(self.chars[index])]

    def lines(self) -> list[tuple[int, int]]:
        """(index of the first Char, index of the line break or of the end) of every line."""
        breaks = [index for index, char in enumerate(self.chars) if char.text == "\n"]
        return list(zip([0] + [index + 1 for index in breaks], breaks + [len(self.chars)]))

    def heads(self) -> set[Char]:
        """The Chars of the heads of the lines of a dialogue: from the start of a line to the first colon of the old text that stands before
        white space or at the line end ("[18.4.2026, 8:45] Erich:"; the colon of "8:45" is none). Empty for another layout."""
        heads: set[Char] = set()
        if self.layout in DIALOGUE_LAYOUTS:
            for start, end in self.lines():
                line = self.chars[start:end]
                colon = next((index for index, char in enumerate(line) if char.text == ":" and char.source is not None
                              and (index + 1 == len(line) or line[index + 1].text.isspace())), None)
                if colon is not None:
                    heads.update(line[:colon + 1])
        return heads

    def key_lines(self) -> set[Char]:
        """The Chars of the lines that hold a part of a private key (a span of KEY_CLASS) or the first or last line of a key block."""
        keys: set[Char] = set()
        for start, end in self.lines():
            line = self.chars[start:end]
            if any(char.span is not None and self.labels[char.span] == KEY_CLASS for char in line) or KEY_BLOCK_END.search("".join(char.text for char in line)):
                keys.update(line)
        return keys

    def unlabelled(self, offsets: Sequence[int]) -> list[list]:
        """The entries of meta["no_label"] as the Chars give them now, sorted: [start, end, kind] in the text whose Chars start at
        `offsets` (see the module text). An entry follows the characters of its old place that are still there and show something: a
        transform may drop a character of the old text (the two columns of pdf_text_layer drop the line break that its wrap put in
        place of a space inside "482 915 603"). A place whose characters all went gives no entry."""
        index_of = {char.source: index for index, char in enumerate(self.chars) if char.source is not None}
        entries = []
        for start, end, kind in self.no_label:
            shown = sorted(index_of[source] for source in range(start, end) if source in index_of and self.chars[index_of[source]].text.strip())
            first = last = None
            for index in shown:
                if last is not None and any(char.text == "\n" for char in self.chars[last:index]):
                    entries.append([offsets[first], offsets[last + 1], kind])
                    first = None
                first, last = index if first is None else first, index
            if first is not None:
                entries.append([offsets[first], offsets[last + 1], kind])
        return sorted(entries)

    def doc(self, applied: list[str]) -> Doc:
        """The document as it is now, with its spans, meta["span_types"], meta["span_sources"] and, if it had the key, meta["no_label"]."""
        offsets = list(accumulate((len(char.text) for char in self.chars), initial=0))
        runs = self.runs()
        base = self.base
        meta = {**base.meta, "span_types": [self.types[run.span] for run in runs], "span_sources": [self.sources[run.span] for run in runs], "post_applied": applied}
        if self.no_label is not None:
            meta["no_label"] = self.unlabelled(offsets)
        spans = [Span(offsets[run.first], offsets[run.end], self.labels[run.span]) for run in runs]
        return Doc(base.id, base.source, base.lang, "".join(char.text for char in self.chars), spans, meta)


class Outside:
    """The words outside the spans of a draft: where a transform puts the same noise as into the values.

    A word is a run of characters that may change, outside the spans and without white space, from its first letter or digit to its
    last ("confirmed" of "(confirmed),", "7.7.5063"). A run that touches a span gives no word. A word is given once: `taken` holds the
    numbers of the words that a stretch or digit_words() gave."""

    def __init__(self, draft: Draft, without: Set[Char] = frozenset()) -> None:
        """`without`: Chars that give no word (the heads of the lines of a dialogue)."""
        chars = draft.chars
        places: list[tuple[int, int]] = []  # (first, end) of each word
        first: int | None = None  # where the run that is open started
        for index in range(len(chars) + 1):
            char = chars[index] if index < len(chars) else None
            if char is not None and char.span is None and char.text.strip() and draft.free(char) and char not in without:
                first = index if first is None else first
            elif first is not None:
                letters = [place for place in range(first, index) if chars[place].text.isalnum()]
                touches_span = (first > 0 and chars[first - 1].span is not None) or (char is not None and char.span is not None)
                if letters and not touches_span:
                    places.append((letters[0], letters[-1] + 1))
                first = None
        self.words = [chars[first:end] for first, end in places]
        # for each word, the one space between it and the next word; None: the next word is not one space after it
        self.spaces = [chars[end] if after == end + 1 and chars[end].text == " " and draft.free(chars[end]) else None
                       for (_, end), (after, _) in zip(places, places[1:])] + [None]
        self.taken: set[int] = set()

    def stretch(self, rng: random.Random, length: int, fits: Callable[[list[Char]], bool]) -> tuple[Char, Char] | None:
        """The first and the last Char of a stretch of words that gets the same noise as a value of `length` characters.

        A stretch is on one line: a word, and the next words after one space each while the stretch is shorter than the value. `fits`
        says if the Chars of a stretch can hold the noise. The stretch is drawn from those within half the length of the value; if none
        of them fits, it is the nearest in length that fits. None: no stretch of the document fits."""
        options = []
        for number, word in enumerate(self.words):
            if number in self.taken:
                continue
            last, stretch = number, list(word)
            while len(stretch) < length and self.spaces[last] is not None and last + 1 not in self.taken:
                stretch += [self.spaces[last], *self.words[last + 1]]
                last += 1
            options.append((abs(len(stretch) - length), number, last, stretch))
        near = [option for option in options if option[0] <= length // 2]
        rng.shuffle(near)
        far = sorted((option for option in options if option[0] > length // 2), key=lambda option: option[0])
        for _, number, last, stretch in near + far:
            if fits(stretch):
                self.taken.update(range(number, last + 1))
                return stretch[0], stretch[-1]
        return None

    def digit_words(self, rng: random.Random, digits: int) -> list[tuple[Char, Char]] | None:
        """The first and the last Char of words that hold two thirds to three halves of `digits` digits together: they get the full-width
        digits that a value with `digits` digits gets. None: the document has no such words."""
        chosen, total = [], 0
        for number in rng.sample(range(len(self.words)), len(self.words)):
            count = sum(char.text in FULL_WIDTH_DIGITS for char in self.words[number])
            if count and number not in self.taken and total < digits and 2 * (total + count) <= 3 * digits:
                chosen.append(number)
                total += count
        if 3 * total < 2 * digits:
            return None
        self.taken.update(chosen)
        return [(self.words[number][0], self.words[number][-1]) for number in chosen]


def _noise(text: str, span: int | None = None) -> Char:
    return Char(text, None, span)


def _some(rng: random.Random, items: list, low: float, high: float) -> list:
    """A random share of the items, one or more."""
    return rng.sample(items, max(1, round(len(items) * rng.uniform(low, high)))) if items else []


def _blank(chars: Sequence[Char]) -> bool:
    return not "".join(char.text for char in chars).strip()


# ---- zero_width_or_homoglyph ----


def _places(draft: Draft, first: int, end: int) -> dict[str, list]:
    """What each kind of noise can change in chars[first:end]: the indexes where a zero-width character can go, the Chars of the letters
    that have a look-alike, the Chars of the digits. A fixed character (Draft.fixed) is no place."""
    chars = [char for char in draft.chars[first:end] if draft.free(char)]
    return {
        "zero_width": draft.gaps(first, end),
        "homoglyph": [char for char in chars if char.text in HOMOGLYPHS],
        "full_width": [char for char in chars if char.text in FULL_WIDTH_DIGITS],
    }


def _obscure(draft: Draft, rng: random.Random, target: tuple[Char, Char], kind: str, count: int) -> None:
    """Put the noise of one kind into a value or a stretch: `count` zero-width characters, `count` look-alike letters, or every digit in full width."""
    run = draft.place(target)
    places = _places(draft, run.first, run.end)[kind]
    if kind == "zero_width":
        for index in sorted(rng.sample(places, count), reverse=True):
            draft.chars.insert(index, _noise(rng.choice(ZERO_WIDTH), run.span))
    elif kind == "homoglyph":
        for char in rng.sample(places, count):
            char.text = HOMOGLYPHS[char.text]
    else:
        for char in places:
            char.text = FULL_WIDTH_DIGITS[char.text]


def _holds(stretch: list[Char], kind: str, count: int) -> bool:
    """True if a stretch has `count` places for zero-width characters (one between every two of its characters) or for look-alike letters."""
    return len(stretch) > count if kind == "zero_width" else sum(char.text in HOMOGLYPHS for char in stretch) >= count


def zero_width_or_homoglyph(draft: Draft, rng: random.Random) -> bool:
    """In a share of the values of its classes: one to three zero-width characters, one to three look-alike letters, or every digit in full width.
    The same noise goes into a stretch outside the spans; full-width digits go into words outside the spans (Outside.digit_words). A value
    gets a kind of noise only if the document has such a stretch or such words. In a dialogue the head of a line stays as it is (Draft.heads)."""
    changed = False
    heads = draft.heads()
    outside = Outside(draft, heads)
    values = [target for target in draft.targets(taxonomy.VARIATION["zero_width_or_homoglyph"].applies_to, 2) if target[0] not in heads]
    for value in _some(rng, values, 0.3, 0.8):
        run = draft.place(value)
        places = _places(draft, run.first, run.end)
        for kind in rng.sample(sorted(places), len(places)):
            if not places[kind]:
                continue
            count = min(rng.randint(1, 3), len(places[kind]))
            if kind == "full_width":
                partners = outside.digit_words(rng, len(places[kind]))
            else:
                stretch = outside.stretch(rng, run.end - run.first, partial(_holds, kind=kind, count=count))
                partners = [stretch] if stretch else None
            if partners:
                for target in (value, *partners):
                    _obscure(draft, rng, target, kind, count)
                changed = True
                break
    return changed


# ---- split_over_lines ----


def _quote_paragraph(draft: Draft, index: int) -> None:
    """Put '> ' before every line of the paragraph (the lines without an empty line between them) that holds draft.chars[index]."""
    lines = draft.lines()
    number = next(number for number, (start, end) in enumerate(lines) if start <= index <= end)
    first = last = number
    while first > 0 and not _blank(draft.chars[slice(*lines[first - 1])]):
        first -= 1
    while last + 1 < len(lines) and not _blank(draft.chars[slice(*lines[last + 1])]):
        last += 1
    for start, _ in reversed(lines[first:last + 1]):
        draft.chars.insert(start, _noise("> "))


def _inner_spaces(chars: Sequence[Char]) -> list[int]:
    """The indexes of the spaces of a value or a stretch where a line break leaves two characters or more on each line."""
    return [index for index in range(2, len(chars) - 2) if chars[index].text == " "]


def _in_words(chars: Sequence[Char]) -> list[int]:
    """The indexes inside a value or a stretch where a hyphen and a line break leave three letters or more of one word on each line."""
    return [index for index in range(3, len(chars) - 2) if all(char.text.isalpha() for char in chars[index - 3:index + 3])]


def _break(draft: Draft, rng: random.Random, target: tuple[Char, Char], kind: str) -> None:
    """Break a value or a stretch in two: with the kind "hyphen" inside a word, with a hyphen; else at one of its spaces. The caller gives
    a kind that the target can take (_split_kinds for a value; a stretch has a space). With the kind "column" the next line starts under
    the column where the value or the stretch started."""
    run, chars = draft.place(target), draft.chars
    start = next((index + 1 for index in range(run.first - 1, -1, -1) if chars[index].text == "\n"), 0)  # where the line starts
    column = sum(len(char.text) for char in chars[start:run.first])
    in_word = [run.first + index for index in _in_words(chars[run.first:run.end])]
    if kind == "hyphen" and in_word:
        at = rng.choice(in_word)
        chars[at:at] = [_noise("-"), _noise("\n")]
    else:
        at = rng.choice([run.first + index for index in _inner_spaces(chars[run.first:run.end])])
        chars[at].text = "\n"
    if kind == "column" and column:
        chars.insert(next(index for index in range(at, len(chars)) if chars[index].text == "\n") + 1, _noise(" " * min(column, 40)))


def _split_kinds(draft: Draft, run: Run, quote: bool) -> list[str]:
    """The kinds of SPLIT_KINDS that can break a value: "hyphen" for a name or an address with a long word; the others for a value with a
    space (a line break inside a word without a hyphen cuts "Nicholas" into "Nich" and "olas"); "quote" only where `quote` allows it."""
    chars = draft.chars[run.first:run.end]
    hyphen = draft.labels[run.span] in WORD_CLASSES and bool(_in_words(chars))
    space = bool(_inner_spaces(chars))
    return [kind for kind in SPLIT_KINDS if (hyphen if kind == "hyphen" else space) and (kind != "quote" or quote)]


def split_over_lines(draft: Draft, rng: random.Random) -> bool:
    """Break one to MAX_SPLITS of the long values in two (_break), and for each of them a stretch of two or more words outside the spans, in
    the same way. A value stays whole if the document has no such stretch or if no kind can break it (_split_kinds).

    The next line starts at once, after '> ' (the whole paragraph of the value is then a quoted mail; one paragraph of a document at most,
    and none in a dialogue) or under the column where the value or the stretch started. Only a name or an address is broken inside a word,
    with a hyphen. In a dialogue the head of a line stays as it is (Draft.heads)."""
    changed = quoted = False
    heads = draft.heads()
    outside = Outside(draft, heads)
    targets = [target for target in draft.targets(taxonomy.VARIATION["split_over_lines"].applies_to, MIN_SPLIT_LENGTH)
               if target[0] not in heads and _split_kinds(draft, draft.place(target), quote=False)]
    for value in rng.sample(targets, min(len(targets), rng.randint(1, MAX_SPLITS))):
        run = draft.place(value)
        stretch = outside.stretch(rng, run.end - run.first, lambda chars: bool(_inner_spaces(chars)))
        if stretch is None:
            continue
        kind = rng.choice(_split_kinds(draft, run, quote=not quoted and draft.layout not in DIALOGUE_LAYOUTS))
        for target in (value, stretch):
            _break(draft, rng, target, kind)
        if kind == "quote":
            _quote_paragraph(draft, draft.place(value).first)
            quoted = True
        changed = True
    return changed


# ---- typographic_noise ----


def _open_side(chars: list[Char], index: int) -> bool:
    """True if chars[index] is white space or outside the text: a mark next to it touches no other word."""
    return not 0 <= index < len(chars) or chars[index].text.isspace()


def _typed_alone(chars: list[Char], run: Run) -> bool:
    """True if a value stands as a word of its own, where a person can type marks around it (TYPED_BEFORE, TYPED_AFTER)."""
    before = "".join(char.text for char in chars[max(0, run.first - 2):run.first])
    after = "".join(char.text for char in chars[run.end:run.end + 2])
    return bool(TYPED_BEFORE.search(before) and TYPED_AFTER.match(after))


def typographic_noise(draft: Draft, rng: random.Random) -> bool:
    """Around a share of the values: a pair of quote marks or brackets, an emoji, punctuation after the value or '#' before it. All outside the span.
    For each of these values, a stretch outside the spans with white space on both sides gets marks of the same kind. A value stays as it
    is if the document has no such stretch. A stretch that starts or ends at a space inside a place without a label (Draft.in_place) is
    none: its mark would stand inside the place ("185 #min").
    A value that stands on two lines (split_over_lines) gets none: a mark at the end of its first line would stand inside the value. In a
    dialogue no value and no stretch of the head of a line gets a mark (Draft.heads: "[**18.4.2026, 8:55**] Nikola:" and "09:40? - Vendedor:"
    are no lines of a chat). No value and no stretch of a line of a key block or a private key gets one (Draft.key_lines: nobody types an
    emoji at the end of a line of an SSH key), and no value inside a string with a syntax (_typed_alone: "//**host**:3306" is no URL).
    A document that is not casual (Draft.casual) stays as it is."""
    if not draft.casual:
        return False
    changed = False
    heads = draft.heads() | draft.key_lines()
    outside = Outside(draft, heads)
    chars = draft.chars

    def open_sides(stretch: list[Char]) -> bool:
        run = draft.place((stretch[0], stretch[-1]))
        return all(_open_side(chars, index) and not (0 <= index < len(chars) and chars[index].source in draft.in_place) for index in (run.first - 1, run.end))

    lines = Counter(run.span for run in draft.runs())
    values = [target for target in draft.targets() if lines[target[0].span] == 1 and target[0] not in heads and _typed_alone(chars, draft.place(target))]
    for value in _some(rng, values, 0.2, 0.5):
        run = draft.place(value)
        stretch = outside.stretch(rng, run.end - run.first, open_sides)
        if stretch is None:
            continue
        kind = rng.choice(["pair", "pair", "emoji"] + ["punctuation"] * _open_side(chars, run.end) + ["hashtag"] * _open_side(chars, run.first - 1))
        for target in (value, stretch):
            if kind == "pair":
                before, after = rng.choice(PAIRS)
            elif kind == "emoji":
                before, after = rng.choice((("", rng.choice(EMOJI)), (rng.choice(EMOJI), "")))
            elif kind == "punctuation":
                before, after = "", rng.choice(TRAILING)
            else:
                before, after = "#", ""
            run = draft.place(target)
            if after:
                chars.insert(run.end, _noise(after))
            if before:
                chars.insert(run.first, _noise(before))
        changed = True
    return changed


# ---- ocr_noise ----


def _break_columns(draft: Draft, rng: random.Random) -> bool:
    """A label and its value on different lines, broken columns: the gap between two columns of a line becomes a line break.

    A gap is white space outside the spans, inside a line: a tab, two or more spaces, or the space after a colon."""
    chars = draft.chars
    gaps, index = [], 1
    while index < len(chars):
        end = index
        while end < len(chars) and chars[end].text in (" ", "\t") and chars[end].span is None:
            end += 1
        inside_line = end < len(chars) and "\n" not in (chars[index - 1].text, chars[end].text) and not chars[index - 1].text.isspace()
        if end > index and inside_line and (end - index >= 2 or chars[index].text == "\t" or chars[index - 1].text == ":"):
            gaps.append((index, end))
        index = max(end, index + 1)
    for start, end in _some(rng, gaps, 0.2, 0.7):
        chars[start].text = "\n"
        for char in chars[start + 1:end]:
            char.text = ""
    return bool(gaps)


def _confuse_characters(draft: Draft, rng: random.Random) -> bool:
    """O/0, l/1, S/5, B/8, m/rn: a few characters of the text, also inside values."""
    rate = rng.uniform(0.01, 0.04)
    hits = [char for char in draft.chars if char.source is not None and char.text in OCR_CONFUSIONS and rng.random() < rate]
    for char in hits:
        char.text = OCR_CONFUSIONS[char.text]
    return bool(hits)


def _lose_accents(draft: Draft, rng: random.Random) -> bool:
    """Letters without their accents: all of them, or a share."""
    rate = rng.choice((1.0, rng.uniform(0.2, 0.6)))
    changed = False
    for char in draft.chars:
        letter, *marks = unicodedata.normalize("NFD", char.text) or [""]
        if marks and all(map(unicodedata.combining, marks)) and rng.random() < rate:
            char.text = letter
            changed = True
    return changed


def _stamp(draft: Draft, rng: random.Random) -> bool:
    """A stamp printed over the text: its word stands inside a line, between two words that are outside the spans, and not inside a
    place without a label (Draft.in_place: "185 ORIGINAL min" would be the entry of a duration)."""
    chars = draft.chars
    places = [index for index in range(1, len(chars) - 1) if chars[index].text == " " and chars[index].span is None and chars[index].source not in draft.in_place
              and not chars[index - 1].text.isspace() and not chars[index + 1].text.isspace() and chars[index - 1].text and chars[index + 1].text]
    if places:
        chars.insert(rng.choice(places), _noise(f" {rng.choice(STAMPS[draft.base.lang])}"))
    return bool(places)


def _apply_some(draft: Draft, rng: random.Random, effects: Sequence[Callable[[Draft, random.Random], bool]], count: int) -> bool:
    """Apply the effects in a random order until `count` of them changed the document. True if one did."""
    changed = 0
    for effect in rng.sample(effects, len(effects)):
        if changed < count and effect(draft, rng):
            changed += 1
    return changed > 0


def ocr_noise(draft: Draft, rng: random.Random) -> bool:
    """One to three of: columns broken into lines, confused characters, lost accents, a stamp word."""
    return _apply_some(draft, rng, (_break_columns, _confuse_characters, _lose_accents, _stamp), rng.randint(1, 3))


# ---- pdf_text_layer ----


def _wrap(draft: Draft, rng: random.Random, width: int) -> bool:
    """Break every line that is longer than `width` at a space, also at a space inside a value; a word that is longer, inside it.

    One break in eight goes into the word after the space, with a hyphen or a soft hyphen at the line end."""
    chars = draft.chars
    changed = False
    index = column = 0
    space: int | None = None
    while index < len(chars):
        text = chars[index].text
        if text == "\n":
            column, space = 0, None
        else:
            column += len(text)
            if text == " ":
                space = index
            if column > width and (space is not None or column > len(text)):  # a line of one long Char stays as it is
                word = 0 if space is None else next((end for end in range(space + 1, len(chars)) if not chars[end].text.isalpha()), len(chars)) - space - 1
                if space is None:
                    chars.insert(index, _noise("\n"))
                elif word >= 7 and rng.random() < 0.125:
                    index = space + 1 + rng.randint(3, word - 3)
                    chars[index:index] = [_noise(rng.choice(("-", SOFT_HYPHEN))), _noise("\n")]
                    index += 1
                else:
                    chars[space].text = "\n"
                    index = space
                changed = True
                continue  # read the line break at chars[index]: it starts the next line
        index += 1
    return changed


def _ligatures(draft: Draft, rng: random.Random) -> bool:
    """ff, fi and fl as one character, where both letters are in the same span or both outside the spans."""
    chars = draft.chars
    changed = False
    for first, second in zip(chars, chars[1:]):
        pair = first.text + second.text
        if pair in LIGATURES and len(first.text) == 1 and first.span == second.span and None not in (first.source, second.source) and rng.random() < 0.7:
            first.text, second.text = LIGATURES[pair], ""
            changed = True
    return changed


def _soft_hyphens(draft: Draft, rng: random.Random) -> bool:
    """A soft hyphen inside a few long words. Inside a value it stays in the span."""
    chars = draft.chars
    places = [index for index in range(4, len(chars) - 3) if all(char.text.isalpha() and char.span == chars[index].span for char in chars[index - 4:index + 4])]
    for index in sorted(_some(rng, places, 0.005, 0.02), reverse=True):
        chars.insert(index, _noise(SOFT_HYPHEN, chars[index].span))
    return bool(places)


def _two_columns(draft: Draft, rng: random.Random, width: int) -> bool:
    """A page of two columns as a text layer gives it: line 1 of the left column, a gap, line 1 of the right column, and so on."""
    lines = [draft.chars[start:end] for start, end in draft.lines()]
    if len(lines) < 8:
        return False
    per_column = min(rng.randint(12, 40), (len(lines) + 1) // 2)
    gap = rng.randint(3, 6)
    out: list[Char] = []
    for page in range(0, len(lines), 2 * per_column):
        left, right = lines[page:page + per_column], lines[page + per_column:page + 2 * per_column]
        for number, line in enumerate(left):
            other = right[number] if number < len(right) else []
            size = sum(len(char.text) for char in line)
            out += [*line, *([_noise(" " * (max(width - size, 0) + gap)), *other] if not _blank(other) else []), _noise("\n")]
    draft.chars[:] = out[:-1]
    return True


def _head_and_page_numbers(draft: Draft, rng: random.Random) -> bool:
    """A page number at the foot of each page, and the first line of the document again at the head of each next page (when it holds no span
    and no place without a label: the copy of a look-alike would have no entry in meta["no_label"]).
    A text that holds a page mark already (PAGE_MARK: the writer wrote "Page 1/1") gets none: it would count its pages in two ways."""
    lines = draft.lines()
    if len(lines) < 16 or PAGE_MARK.search(draft.base.text):
        return False
    per_page = min(rng.randint(20, 45), len(lines) // 2)
    pages = -(-len(lines) // per_page)
    first = draft.chars[slice(*lines[0])]
    title = "".join(char.text for char in first).strip()
    unmarked = all(char.span is None and char.source not in draft.in_place for char in first)
    head = title if title and len(title) <= MAX_RUNNING_HEAD and unmarked and rng.random() < 0.7 else ""
    number = rng.choice(PAGE_NUMBERS[draft.base.lang])
    for page in range(pages - 1, 0, -1):  # from the last page, so that the indexes before it stay true
        noise = [_noise(number.format(n=page, m=pages)), _noise("\n")] + ([_noise(head), _noise("\n")] if head else [])
        at = lines[page * per_page][0]
        draft.chars[at:at] = noise
    draft.chars += [_noise("\n"), _noise(number.format(n=pages, m=pages))]
    return True


def pdf_text_layer(draft: Draft, rng: random.Random) -> bool:
    """Lines wrapped at one width; then, each by chance: soft hyphens, ligatures, two columns side by side, a running head and page numbers."""
    two_columns = rng.random() < 0.3
    width = rng.randint(34, 46) if two_columns else rng.randint(56, 92)
    changed = [_wrap(draft, rng, width)]
    changed += [effect(draft, rng) for effect in (_soft_hyphens, _ligatures) if rng.random() < 0.5]
    if two_columns:
        changed.append(_two_columns(draft, rng, width))
    if rng.random() < 0.5:
        changed.append(_head_and_page_numbers(draft, rng))
    return any(changed) or _apply_some(draft, rng, (_ligatures, _soft_hyphens), 1)


# variation id -> the transform; it returns True if it changed the document
TRANSFORMS: dict[str, Callable[[Draft, random.Random], bool]] = {
    "zero_width_or_homoglyph": zero_width_or_homoglyph, "split_over_lines": split_over_lines, "typographic_noise": typographic_noise,
    "ocr_noise": ocr_noise, "pdf_text_layer": pdf_text_layer,
}


def transform(draft: Draft, variation_id: str, rng: random.Random) -> bool:
    """Apply one post variation to the draft. True if it changed the document. A data file changes only by a variation of DATA_FILE_VARIATIONS."""
    if draft.layout in DATA_FILES and variation_id not in DATA_FILE_VARIATIONS:
        return False
    return TRANSFORMS[variation_id](draft, rng)


def apply(doc: Doc, variation_ids: list[str], rng: random.Random) -> Doc:
    """The document after the post variations, in the order given. ValueError for an id that is not a post variation with a transform."""
    unknown = [variation_id for variation_id in variation_ids if variation_id not in TRANSFORMS]
    if unknown:
        raise ValueError(f"{doc.id}: no post transform for {unknown}")
    draft = Draft(doc)
    return draft.doc([variation_id for variation_id in variation_ids if transform(draft, variation_id, rng)])
