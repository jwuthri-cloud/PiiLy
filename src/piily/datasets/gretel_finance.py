"""gretelai/synthetic_pii_finance_multilingual: synthetic financial documents with PII spans.

Source: https://huggingface.co/datasets/gretelai/synthetic_pii_finance_multilingual
Licence: Apache-2.0 (card metadata `license: apache-2.0`; the card's "License" section says
"All data in this generated dataset is Apache 2.0 licensed and can be used for any purpose
that is not harmful"), read on the dataset card at the pinned revision. Not gated.

File used: data/test-00000-of-00001.parquet, the `test` split of the default config (5,594
rows; en 2,962, de 476, es 444, it 441, fr 394; Dutch and Swedish rows are skipped; there
is no Portuguese). The repo also holds per-language files (data/English_test-..., ...). They
are NOT used: they come from a different random partition of the same records, and about 90%
of their documents are in the default `train` split (measured: 2,570 of 2,891 English rows).

Span format: `pii_spans` is a JSON string, a list of {"start", "end", "label"} with Python
character offsets into `generated_text` and an exclusive end.

The labels are machine-made (the card: a NER library labelled the PII, an LLM judge filtered
the records, people only spot-checked), and the `name` label is often wrong outside English.
Measured before the repairs below, 40 `name` spans read per language: 5 (en), 6 (fr), 17 (es),
14 (de) and 11 (it) were not names ("Gastos", "Damen", "Ihr Vertrauen", "El Prestatario",
"Peso Lordo", "Merci"). As PERSON gold they are false misses for every detector. The loader
therefore keeps a MUST_MASK label only when the text looks like a value of its kind. All other
spans become OTHER, which is OPTIONAL: not scored either way.

Rows dropped (4,717 rows of the five languages -> 4,573: en 2,954, es 419, it 414, de 413,
fr 373):
- 7 rows have a span that ends after the text: their spans were made for another version of
  the text and the in-range ones are misplaced too.
- 3 rows repeat the text of another test row: the row with the lowest `index` is kept.
- 134 rows of fr, es, de or it are English prose, or a machine format (SWIFT, FIX, EDI) with
  an English explanation (de 63, it 27, es 24, fr 20). Test: 10% of the words or more are
  English function words.

Spans repaired (the 4,573 rows have 29,931 source spans; 29,668 remain):
- `name` -> PERSON only for a full name: two or more capitalised words, none of which occurs
  in lower case as a word of its own in the rows of that language ("Der Teilnehmer" fails on
  "der"). Else OTHER: 2,458 of 7,423 `name` spans (en 23%, fr 38%, de 47%, it 46%, es 51%).
  `first_name` and `last_name` are clean (40 read, 0 wrong) and are always PERSON.
- A kind whose values hold a digit (address, phone, identifiers, bank numbers, date of birth,
  IP, PIN) with no digit is a label word ("BBAN", "date of birth") or a city alone
  ("Toronto, Canada"): OTHER (93 spans). An `email` with no "@" is OTHER (4 spans).
- A span in square or angle brackets with no digit and no "@" is a template slot
  ("[Customer Name]", "<inserire data di nascita>"): OTHER (359 spans).
- A span that starts or ends inside a word ("[John]son", "We[d]") is a broken annotation. If
  no whole span covers it, it is widened to the whole word and labelled OTHER.
- White space at the ends of a span is trimmed (4 spans).
- A span inside another span with the same piily label is dropped ("Booth" in "Mr. Booth").
- When the same characters carry both `company` and `name` (11 cases), the span is ORG.

Label choices: `local_latlng` (coordinates) -> LOCATION; `account_pin` -> SECRET;
`date_time` and `time` -> DATE; `bban`, `bank_routing_number`, `swift_bic_code` and
`credit_card_security_code` -> FINANCIAL. Doc.meta["labels"] holds the source label of each
span, in span order.

Known limits (read on the output for per_lang=300):
- Wrong gold that remains. 100 random MUST_MASK spans: 3 wrong ("Chère Cliente" and
  "Transferor or Transferee" as names, a promotion code as card security code). 150 PERSON
  spans: 1 wrong, and 3 hold a greeting ("Hola Maria").
- PERSON gold is mostly full names. A `name` span of one word is OTHER: of 100 `name`
  spans made OTHER, about 30 were real names. Name spans often include the title
  ("Herr Mustermann", "Mme Lundin").
- PII with no span. In 4 of 15 documents read, a MUST_MASK value has no span (a whole CSV row
  of name, address and tax code; an IBAN; a postal code and city next to a labelled street).
  16 of 340 e-mail addresses found by a pattern have no full MUST_MASK span. Over-mask
  numbers are inflated.
- URLs, ages, plain cities and countries, and job titles are not annotated at all, so masks
  on them count as over-masking. A date of birth is sometimes labelled plain `date`.
- A short number can be a piece of a longer one (CVV "123" in "1234567890", a routing number
  inside an IBAN; about 30 spans in the split). They are not repaired.
- About 29% of the fr, es, de and it documents have almost no prose (SWIFT, EDI, FIX, XML,
  CSV, tables, forms). Names and addresses come from many countries, whatever the language.
- 8 test rows (5 distinct short English texts) also occur word for word in the train split.
"""

from __future__ import annotations

import json
import random
import re
from collections.abc import Iterable

import pyarrow.parquet as pq

from ..hub import hf_file
from ..policy import MUST_MASK
from ..types import Doc, Span

NAME = "gretel_finance"
LICENSE = "Apache-2.0"
REPO = "gretelai/synthetic_pii_finance_multilingual"
REVISION = "7b844d16738527a04264f50214cb426a4cea0897"
FILE = "data/test-00000-of-00001.parquet"
SOURCE = f"https://huggingface.co/datasets/{REPO} @ {REVISION} ({FILE})"

LANGUAGES = {"English": "en", "France": "fr", "German": "de", "Italian": "it", "Spanish": "es"}
SKIPPED_LANGUAGES = {"Dutch", "Swedish"}

LABEL_MAP = {
    "name": "PERSON", "first_name": "PERSON", "last_name": "PERSON",
    "email": "EMAIL",
    "phone_number": "PHONE",
    "street_address": "ADDRESS",
    "ssn": "ID_NUMBER", "passport_number": "ID_NUMBER", "driver_license_number": "ID_NUMBER",
    "customer_id": "ID_NUMBER", "employee_id": "ID_NUMBER",
    "credit_card_number": "FINANCIAL", "credit_card_security_code": "FINANCIAL", "iban": "FINANCIAL",
    "bban": "FINANCIAL", "bank_routing_number": "FINANCIAL", "swift_bic_code": "FINANCIAL",
    "date_of_birth": "DATE_OF_BIRTH",
    "user_name": "USERNAME",
    "ipv4": "IP_ADDRESS", "ipv6": "IP_ADDRESS",
    "password": "SECRET", "api_key": "SECRET", "account_pin": "SECRET",
    "company": "ORG",
    "local_latlng": "LOCATION",
    "date": "DATE", "date_time": "DATE", "time": "DATE",
}
# Kinds whose real values hold a digit. Without one the span is a label word or a city alone.
DIGIT_KINDS = frozenset({
    "phone_number", "street_address", "ssn", "passport_number", "driver_license_number", "customer_id",
    "employee_id", "credit_card_number", "credit_card_security_code", "iban", "bban", "bank_routing_number",
    "date_of_birth", "ipv4", "ipv6", "account_pin",
})
# In English prose these are 15% of the words (median of the en rows); in the other languages under 1%.
ENGLISH_WORDS = frozenset({"the", "and", "of", "to", "is", "for", "with", "this", "that", "are"})
_WORD = re.compile(r"[^\W\d_]{2,}")


def _cuts_word(text: str, at: int) -> bool:
    """True if position `at` is inside a word: a letter, then a lower-case letter."""
    return 0 < at < len(text) and text[at - 1].isalpha() and text[at].islower()


def _widen_to_word(text: str, start: int, end: int) -> tuple[int, int]:
    while _cuts_word(text, start):
        start -= 1
    while _cuts_word(text, end):
        end += 1
    return start, end


def _is_placeholder(value: str) -> bool:
    """True for a template slot such as "[Customer Name]": brackets, and no digit or "@"."""
    bracketed = value[0] in "[<" or value[-1] in "]>" or value.startswith("&lt;")
    return bracketed and not any(ch.isdigit() or ch == "@" for ch in value)


def _is_english(text: str) -> bool:
    """True if 10% of the words or more are English function words."""
    words = [word.lower() for word in _WORD.findall(text)]
    return sum(word in ENGLISH_WORDS for word in words) >= max(1, 0.1 * len(words))


def _ordinary_words(texts: Iterable[str]) -> set[str]:
    """Words written in lower case between white space: proof that a word is not only a name."""
    return {word for text in texts for word in text.split() if word.isalpha() and word.islower()}


def _is_full_name(value: str, ordinary: set[str]) -> bool:
    """True for two or more capitalised words, none of them an ordinary word of the language."""
    words = [word for word in _WORD.findall(value) if word[0].isupper()]
    return len(words) >= 2 and not any(word.lower() in ordinary for word in words)


def _label(source_label: str, value: str, ordinary: set[str]) -> str:
    """The piily label of one source span: OTHER when the text is not a value of its kind."""
    label = LABEL_MAP[source_label]
    if (
        _is_placeholder(value)
        or (source_label in DIGIT_KINDS and not any(ch.isdigit() for ch in value))
        or (source_label == "email" and "@" not in value)
        or (source_label == "name" and not _is_full_name(value, ordinary))
    ):
        return "OTHER"
    return label


def _rank(label: str) -> int:
    """Which label wins on the same characters: a named OPTIONAL label, then MUST_MASK, then OTHER."""
    if label == "OTHER":
        return 0
    return 1 if label in MUST_MASK else 2


def _inside(inner: tuple[int, int], outer: tuple[int, int]) -> bool:
    return inner != outer and outer[0] <= inner[0] and inner[1] <= outer[1]


def _spans(text: str, raw: list[dict], ordinary: set[str]) -> tuple[list[Span], list[str]]:
    """Clean spans of one document, and the source label of each one."""
    whole: dict[tuple[int, int], tuple[str, str]] = {}  # (start, end) -> (piily label, source label)
    broken: dict[tuple[int, int], str] = {}  # widened (start, end) -> source label
    for item in raw:
        start, end, source_label = item["start"], item["end"], item["label"]
        value = text[start:end]
        start += len(value) - len(value.lstrip())
        end -= len(value) - len(value.rstrip())
        if start >= end:
            raise ValueError(f"empty span {item} in text {text[:60]!r}")
        label = _label(source_label, text[start:end], ordinary)
        if _cuts_word(text, start) or _cuts_word(text, end):
            broken[_widen_to_word(text, start, end)] = source_label
            continue
        known = whole.get((start, end))
        if known is None or _rank(label) > _rank(known[0]):
            whole[(start, end)] = (label, source_label)
        elif _rank(label) == _rank(known[0]) and label != known[0]:
            raise ValueError(f"span {start}-{end} has labels {known[1]!r} and {source_label!r}")

    kept = {
        at: found for at, found in whole.items()
        if not any(_inside(at, other) and whole[other][0] == found[0] for other in whole)
    }
    for at, source_label in broken.items():
        if at not in whole and not any(_inside(at, other) for other in whole):
            kept[at] = ("OTHER", source_label)
    ordered = sorted(kept.items())
    spans = [Span(start, end, label) for (start, end), (label, _) in ordered]
    return spans, [source_label for _, (_, source_label) in ordered]


def build(per_lang: int, seed: int) -> list[Doc]:
    columns = ["index", "language", "document_type", "generated_text", "pii_spans"]
    rows = pq.read_table(hf_file(REPO, REVISION, FILE, repo_type="dataset"), columns=columns).to_pylist()

    by_lang: dict[str, list[dict]] = {lang: [] for lang in LANGUAGES.values()}
    seen_texts: set[str] = set()
    for row in sorted(rows, key=lambda row: row["index"]):
        if row["language"] in SKIPPED_LANGUAGES:
            continue
        lang = LANGUAGES[row["language"]]
        text = row["generated_text"]
        row["raw_spans"] = json.loads(row["pii_spans"])
        if text in seen_texts or any(item["end"] > len(text) for item in row["raw_spans"]):
            continue
        seen_texts.add(text)
        if lang == "en" or not _is_english(text):
            by_lang[lang].append(row)

    rng = random.Random(seed)
    docs = []
    for lang, lang_rows in by_lang.items():
        ordinary = _ordinary_words(row["generated_text"] for row in lang_rows)
        for row in rng.sample(lang_rows, min(per_lang, len(lang_rows))):
            spans, source_labels = _spans(row["generated_text"], row["raw_spans"], ordinary)
            docs.append(Doc(
                id=f"{NAME}-{lang}-{row['index']}",
                source=NAME,
                lang=lang,
                text=row["generated_text"],
                spans=spans,
                meta={"document_type": row["document_type"], "labels": source_labels},
            ))
    return docs
