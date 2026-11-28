"""OpenPII 1M (ai4privacy/pii-masking-openpii-1m): synthetic, templated texts with PII spans.

Source: https://huggingface.co/datasets/ai4privacy/pii-masking-openpii-1m at commit
ecfdc547f4a0955600cfe6ab98ba2a162207fcc0, file data/validation.jsonl (920,284,464 bytes,
284,746 rows, 23 languages). The repository has a train and a validation split and no test
split, so this loader uses the validation split and never reads the train file.
Rows per language in that file: en 35,904, fr 25,946, de 23,926, es 18,074, it 17,942, pt 8,758.
Rows the loader keeps (see "Language filter"): en 35,904, fr 25,883, de 23,698, es 18,065, it 17,372,
pt 8,735.

Licence: CC-BY-4.0, read in the section "Licensing and Terms of Use" of the dataset card
(README.md at the commit above). The Hugging Face tag is "license: other" with
"license_name: cc-by-4.0". The card says (Markdown marks removed): "License: CC-BY-4.0. Copyright ©
2026 Ai Suisse SA." and "Permitted Use: Research, commercial use, redistribution, and modification —
subject to attribution requirements under CC-BY-4.0." Attribution asked by the card: credit
"Ai4Privacy / Ai Suisse SA" and link to the repository. The card also says the data is synthetic.

Format: one JSON object per line. `source_text` is the text, `privacy_mask` is a list of
{label, start, end, value}, where start and end are Python character offsets into `source_text`
(text[start:end] == value on every span of the six languages), `language` is the ISO 639-1 code,
`uid` is a unique integer. The other fields (masked_text, mBERT tokens) are not used.
The six languages hold no overlapping and no duplicate spans. 2,654 of 939,016 spans (phone numbers
and a few cities) start or end on white space: the loader trims them.

Language filter: `language` is the locale of the template, not always the language of the text. Some
rows tagged fr, es, de, it or pt are English text (mostly region CH). The loader drops a row
of these five languages when the text outside its spans holds 3 or more words of _ENGLISH_WORDS and
they are 10% or more of its words. This drops 570 "it" rows (3.2%), 228 "de" (1.0%), 63 "fr", 23 "pt"
and 9 "es". 45 dropped rows were read: all 45 are English. Short English rows with fewer than 3 such
words stay: about 20 "it", 11 "de" and 5 "fr" rows have 1 or 2 such words that are 10% or more of
their words. English forms that hold field names only are not counted.

Label choices (the source has 19 labels):
- CITY -> LOCATION. The label marks a city inside a postal address and a city written alone: 45% of
  the CITY spans are within 3 characters of a STREET, BUILDINGNUM or ZIPCODE span, 55% are not. The
  label is ambiguous between ADDRESS (must mask) and LOCATION (optional), so it gets the optional one.
- DATE -> DATE. The source has one date label for dates of birth and for all other dates: 18% of the
  DATE spans have a word for birth in the 40 characters before them. These are not scored.
- TITLE (Mr, Dr), GENDER and SEX -> OTHER.

Known limits:
- Policy labels that are never annotated: DATE_OF_BIRTH (inside DATE), USERNAME, IP_ADDRESS, SECRET,
  ORG and URL. FINANCIAL holds card numbers only (no IBAN, no bank account). Company and project
  names in the text have no span, so a detector that masks them gets over-mask counts here.
- Gold noise that creates false misses: the templates use a value in a role that does not fit its
  label. Of 60 CREDITCARDNUMBER spans read, 18 are a price, an amount or a reference ("a fee of
  $5020318256909"). Identifier labels are also used for booking, ticket and batch codes (about 11 of
  165 spans read). Miss rates on FINANCIAL and ID_NUMBER are therefore too high on this set.
- The values are random, not valid: 9% of the card numbers pass the Luhn check (365 of 3,889), some
  phone numbers have a country code that does not exist ("+0 135.114-5282"), 0.8% of the EMAIL spans
  hold a space ("jetvan overfelt@protonmail.com"). A detector that validates values misses them.
- A few values of annotated kinds have no span. A regular-expression count over the 130,550 rows of
  the six languages found at most 294 e-mail addresses, 93 URLs, 5 IBANs and 6 IP addresses that
  no span fully covers (mostly generic addresses such as support@...). 30 whole documents were read:
  none holds a MUST_MASK value without a span.
- Regions: en is CA, GB, IN and US; fr is CA, CH and FR; es is ES and MX; de is AT, CH and DE; it is
  CH and IT (half each); pt is PT only (no Brazilian text). Doc.meta["region"] holds the region.
- The text is synthetic and templated. Some values stand in an odd context (an identifier with no
  word that says what it is, a date written as a timestamp). Some texts hold a literal backslash-n.
  The train split comes from the same generator: a detector trained on Ai4Privacy data is tested
  on familiar text here. The overlap of train and validation templates was not measured.
- Each part of a name or address is its own span ("John", "Smith"), not one span for the whole value.
- Every row has at least one span, and 2.2% of the rows of the six languages (2,885) have no
  MUST_MASK span, so the "clean flagged" score rests on few documents.
- Each build reads the whole 920 MB file once as a stream (about 15 seconds) and keeps only one
  (uid, byte offset) pair per kept row of the six languages in memory.
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

from .. import hub
from ..types import Doc, Span

NAME = "openpii"
LICENSE = "CC-BY-4.0"
_REPO = "ai4privacy/pii-masking-openpii-1m"
_REVISION = "ecfdc547f4a0955600cfe6ab98ba2a162207fcc0"
_FILE = "data/validation.jsonl"
SOURCE = f"https://huggingface.co/datasets/{_REPO} @ {_REVISION} ({_FILE})"

_LANGS = ("en", "fr", "es", "de", "it", "pt")
# Frequent English words that are not words of French, Spanish, German, Italian or Portuguese.
_ENGLISH_WORDS = frozenset(
    "the and of to is are with for you your our we this that from by have please which their be at if any".split()
)
_WORD = re.compile(r"[^\W\d_]+")
_LABELS = {
    "GIVENNAME": "PERSON",
    "SURNAME": "PERSON",
    "EMAIL": "EMAIL",
    "TELEPHONENUM": "PHONE",
    "STREET": "ADDRESS",
    "BUILDINGNUM": "ADDRESS",
    "ZIPCODE": "ADDRESS",
    "CITY": "LOCATION",
    "IDCARDNUM": "ID_NUMBER",
    "DRIVERLICENSENUM": "ID_NUMBER",
    "TAXNUM": "ID_NUMBER",
    "SOCIALNUM": "ID_NUMBER",
    "PASSPORTNUM": "ID_NUMBER",
    "CREDITCARDNUMBER": "FINANCIAL",
    "DATE": "DATE",
    "AGE": "AGE",
    "TITLE": "OTHER",
    "GENDER": "OTHER",
    "SEX": "OTHER",
}


def _reads_as_english(row: dict) -> bool:
    """True when the text outside the spans holds 3 or more English words and they are 10% or more of its words."""
    text = row["source_text"]
    outside: list[str] = []
    previous_end = 0
    for item in sorted(row["privacy_mask"], key=lambda item: item["start"]):
        outside.append(text[previous_end:item["start"]])
        previous_end = item["end"]
    outside.append(text[previous_end:])
    words = _WORD.findall(" ".join(outside).lower())
    english = sum(word in _ENGLISH_WORDS for word in words)
    return english >= 3 and 10 * english >= len(words)


def _index(path: Path) -> dict[str, list[tuple[int, int]]]:
    """Per language, the (uid, byte offset) of every row that is kept. Reads the file as a stream."""
    rows: dict[str, list[tuple[int, int]]] = {lang: [] for lang in _LANGS}
    offset = 0
    with path.open("rb") as lines:
        for line in lines:
            row = json.loads(line)
            if row["split"] != "validation":
                raise ValueError(f"{NAME}: row {row['uid']} is in split {row['split']!r}, expected 'validation'")
            lang = row["language"]
            if lang in rows and (lang == "en" or not _reads_as_english(row)):
                rows[lang].append((row["uid"], offset))
            offset += len(line)
    return rows


def _doc(row: dict) -> Doc:
    text = row["source_text"]
    doc_id = f"{NAME}-{row['language']}-{row['uid']}"
    spans: list[Span] = []
    source_labels: list[str] = []
    previous_end = 0
    for item in sorted(row["privacy_mask"], key=lambda item: item["start"]):
        start, end, value = item["start"], item["end"], item["value"]
        if text[start:end] != value:
            raise ValueError(f"{doc_id}: offsets {start}:{end} give {text[start:end]!r}, the source value is {value!r}")
        if start < previous_end:
            raise ValueError(f"{doc_id}: the span at {start}:{end} overlaps the span before it")
        previous_end = end
        start += len(value) - len(value.lstrip())
        end -= len(value) - len(value.rstrip())
        spans.append(Span(start, end, _LABELS[item["label"]]))
        source_labels.append(item["label"])
    return Doc(id=doc_id, source=NAME, lang=row["language"], text=text, spans=spans,
               meta={"labels": source_labels, "region": row["region"]})


def build(per_lang: int, seed: int) -> list[Doc]:
    path = hub.hf_file(_REPO, _REVISION, _FILE, repo_type="dataset")
    index = _index(path)
    rng = random.Random(seed)
    docs: list[Doc] = []
    with path.open("rb") as lines:
        for lang in _LANGS:
            rows = sorted(index[lang])
            for _, offset in sorted(rng.sample(rows, min(per_lang, len(rows)))):
                lines.seek(offset)
                docs.append(_doc(json.loads(lines.readline())))
    return docs
