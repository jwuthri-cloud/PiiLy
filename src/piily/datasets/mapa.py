"""MAPA EUR-LEX: real legal text from EUR-Lex, annotated by hand for anonymisation, in parallel languages.

What it is: two opinions of Advocates General of the EU Court of Justice (cases C-378/17 and C-457/17,
both delivered on 11 September 2018), each in en, fr, es, de, it and pt (the EU's own language versions).
The MAPA project (Multilingual Anonymisation for Public Administrations) annotated EUR-Lex documents with
a two-level scheme. The dataset card cites de Gibert Bonet et al., LREC 2022
(https://aclanthology.org/2022.lrec-1.400): manual annotation in INCEpTION, following the MAPA guidelines.
Project paper: https://aclanthology.org/2022.legal-1.12.

Source: https://huggingface.co/datasets/dglover1/mapa-eur-lex at the commit in REVISION, file test.jsonl.
It is the joelniklaus/mapa conversion of the MAPA anonymisation packages on ELRC-SHARE (WebAnno TSV), with
the original sentence text added ("sentence" column) and three broken Spanish files repaired.
Licence: CC BY 4.0, read in the dataset card at that URL (front matter "license: cc-by-4.0" and section
"Licensing Information"). The same licence is on https://huggingface.co/datasets/joelniklaus/mapa and on
https://huggingface.co/datasets/FrancophonIA/MAPA_Anonymization_package (a copy of the French ELRC-SHARE
package). The ELRC-SHARE records themselves could not be opened on 2026-11-24 (expired TLS certificate).
Attribution: MAPA project; text from EUR-Lex, (c) European Union.

Split: the test split. MAPA has no official split. joelniklaus/mapa split the files of each language in
name order (80 / 10 / 10 %). In dglover1 the test split is the last two of 12 files, 205542 and 205543,
for every language. For en, fr, de, it and pt these rows have the same tokens and tags as the
joelniklaus/mapa test split (checked). For es, joelniklaus/mapa has 205543 as test and 205542 as
validation. Neither file is in the train split of either repository (checked).

One document is one source row: one "sentence" of the WebAnno file. At this revision the test split has
en 408, fr 490, es 403, de 558, it 550, pt 390 rows (2,799), 230 characters on average. Doc.text is the
"sentence" column unchanged. Against the original text it differs only in white space: no-break spaces
and some line breaks are plain spaces (checked for the two French files against the ELRC source text).

The data is token-level (IOB tags, two tag columns). The text is NOT rebuilt from tokens: every token is
found in the sentence, in order, and only white space may sit between tokens (else an error). A span runs
from the first to the last character of consecutive tokens with the same policy label. A span never
starts or ends on a token without a letter or digit (a tagged comma, full stop or slash).

Label scheme. Level 1 (column coarse_grained): PERSON, ADDRESS, DATE, ORGANISATION, AMOUNT (TIME and
VEHICLE do not occur here). Level 2 (column fine_grained) names a part: FAMILY NAME, INITIAL NAME, TITLE,
ROLE, PROFESSION, AGE, NATIONALITY, URL / CITY, COUNTRY, PLACE, TERRITORY / DAY, MONTH, YEAR / VALUE, UNIT.
The conversion kept one level-1 and one level-2 tag per token, and the two columns do not always agree.
Mapping:
    PERSON + FAMILY NAME, INITIAL NAME or no level-2 tag (given names have none) -> PERSON
    PERSON + TITLE, ROLE, PROFESSION ("Mr", "Advocate General") -> OTHER, so only the name is MUST_MASK
    PERSON + DAY / MONTH / YEAR -> DATE: 5 dates carry a wrong level-1 PERSON tag
    ADDRESS -> LOCATION: 141 of 145 spans are a country written alone; the others are "Cambridge",
        "Afrique" and the university of Cambridge (twice). No street, building or postcode occurs, so
        the OPTIONAL label is the safe choice.
    DATE -> DATE (no date of birth occurs in these two texts), ORGANISATION -> ORG, AMOUNT -> OTHER
    level 2 only: FAMILY NAME -> PERSON (1 span), AGE -> AGE, NATIONALITY and COUNTRY -> LOCATION,
        PROFESSION and ROLE -> OTHER, URL -> URL, DAY / MONTH / YEAR -> DATE
Doc.meta["labels"] gives, per span, the source "level 1/level 2" tag pairs of its tokens.

Names made the same in the six languages (this changes the source labels; see _name_labels). The six
annotators did not agree on the party names of cited cases ("judgment of 9 March 1978, Simmenthal,
106/77"). Counted on the name words (capitalised, 3 or more characters, PERSON in at least one row):
"Simmenthal" is PERSON 14 / 15 / 16 times in en / de / pt, ORGANISATION 16 / 15 times in
fr / es and has no tag 15 times in it. The Italian file tags no cited case at all (57 name words without
a tag, 30 with one). With the source labels as they are, a detector that leaves the 8 company words
listed below visible gets a miss on 28 of 78 PERSON name words in en, 23 of 70 in de, 23 of 83 in pt and
0 in it, and a detector that masks the cited names gets an over-mask in it only. So one label per name
word is used in every row:
    a name word that is ORGANISATION in at least one row -> ORG in all rows. This is the rule "ambiguous
        between MUST_MASK and OPTIONAL -> OPTIONAL". The 19 words: Simmenthal, Costanzo, Peterbroeck,
        Comet, Solred, Gend, Loos, Vrijheidsfonds (party names of companies or an association, as far
        as the reviewer knows these cases; not checked against the judgments) and Baczó, Vizsnyiczai,
        Blaizot, Colson, Kamann, Depesme, Pontin, Rosado, Santana, Runevič-Vardyn, Wardyn (people, with
        the same caveat). A PERSON span that holds one of them becomes ORG as a whole (130 spans).
    any other name word -> PERSON in all rows.
    a name word without a tag gets that label: 20 PERSON spans (en 3, fr 1, es 1, de 2, it 13) and
        50 ORG spans (en 3, fr 2, es 1, de 1, it 43). Their Doc.meta label is "O/O". All 70 were read.
The labels come from all rows of the six languages, so they do not depend on per_lang or seed.

Known limits:
- PERSON is the only MUST_MASK label, and there is little of it: en 36, fr 34, es 37, de 33, it 32, pt 35
  spans in the whole test split, in 24 to 31 documents per language. The annotations hold no email,
  phone, street address, identifier, bank or date-of-birth value (a search for email, phone and IBAN
  patterns finds none in the text). Miss rates are therefore PERSON miss rates, with wide intervals.
- Two source texts only, parallel in the six languages. The same names repeat (Maniero, Boyle,
  Fitzpatrick, Cotter, Wahl, Sharpston), and the six languages are not independent samples.
- The ORG rule above also takes names of real people out of the score (the last 11 words of the list,
  48 spans). A miss on them is not counted.
- Names are matched as exact tokens. Not found, so still without a span: "Aristotle" / "Aristoteles" /
  "Aristotele" (en, de, it; tagged in fr and pt), the glued "Simmenthale" (it), and the particles of a
  name that was added ("van der" before "Weerd"). Cited cases that are never PERSON stay as in the
  source: "Factortame" and "Unibet" are ORGANISATION in five languages and have no tag in it; "Impact"
  is ORGANISATION in es and pt, half of the time in de, and has no tag in en, fr and it.
- Not annotated at all: case numbers and ECLI identifiers ("C-378/17", "EU:C:2014:159"). Over-mask
  numbers are inflated for a detector that masks those.
- Initials used as a case name ("Z.", "J. D.") are PERSON spans of one letter (5 spans).
- Rows come from an automatic sentence splitter. It cuts after some abbreviations ("El Sr. " is one
  row, the name comes in the next), and it puts the number of the next paragraph at the end of a row.
  135 rows are shorter than 20 characters and 518 rows end with spaces.
- The English text of file 205542 has repeated fragments ("van der Weerd and Othersvan der Weerd").
- A few OPTIONAL spans are wrong in the source: one case number tagged as a year (-> DATE), one
  translated court name tagged COUNTRY (-> LOCATION). They are not scored.
"""

from __future__ import annotations

import json
import random
from collections.abc import Iterable
from itertools import groupby

from ..hub import hf_file
from ..types import Doc, Span

NAME = "mapa"
LICENSE = "CC BY 4.0"
REPO = "dglover1/mapa-eur-lex"
REVISION = "4efbe6b90a17d1e5be5f6608a2c21aaf2c8315e8"
FILE = "test.jsonl"
SOURCE = f"https://huggingface.co/datasets/{REPO} @ {REVISION} ({FILE})"

LANGS = ("en", "fr", "es", "de", "it", "pt")
DATE_PARTS = frozenset({"DAY", "MONTH", "YEAR"})
# Level-1 label of a token -> policy label (PERSON is refined with PERSON_PART).
COARSE = {
    "ORGANISATION": "ORG",
    "ADDRESS": "LOCATION",
    "DATE": "DATE",
    "AMOUNT": "OTHER",
}
# Level-2 label of a token inside a level-1 PERSON mention ("O": given names carry no level-2 label).
PERSON_PART = {
    "O": "PERSON",
    "FAMILY NAME": "PERSON",
    "INITIAL NAME": "PERSON",
    "TITLE": "OTHER",
    "ROLE": "OTHER",
    "PROFESSION": "OTHER",
}
# Level-2 label of a token that has no level-1 label.
FINE_ALONE = {
    "FAMILY NAME": "PERSON",
    "AGE": "AGE",
    "NATIONALITY": "LOCATION",
    "COUNTRY": "LOCATION",
    "PROFESSION": "OTHER",
    "ROLE": "OTHER",
    "URL": "URL",
    "DAY": "DATE",
    "MONTH": "DATE",
    "YEAR": "DATE",
}


def _kind(tag: str) -> str:
    """'B-FAMILY NAME' -> 'FAMILY NAME'; 'O' stays 'O'."""
    if tag == "O":
        return tag
    if tag[:2] not in ("B-", "I-"):
        raise ValueError(f"{NAME}: tag {tag!r} is not in IOB form")
    return tag[2:]


def _token_labels(coarse: list[str], fine: list[str]) -> list[str | None]:
    """The policy label of every token, or None for a token without annotation."""
    labels: list[str | None] = []
    for kind, mention in groupby(zip(coarse, fine, strict=True), key=lambda pair: pair[0]):
        parts = [part for _, part in mention]
        if kind == "O":
            labels += [None if part == "O" else FINE_ALONE[part] for part in parts]
        elif kind == "PERSON" and DATE_PARTS.intersection(parts):
            if not DATE_PARTS.union({"O"}).issuperset(parts):
                raise ValueError(f"{NAME}: a PERSON mention mixes date parts and name parts: {parts}")
            labels += ["DATE"] * len(parts)
        elif kind == "PERSON":
            labels += [PERSON_PART[part] for part in parts]
        else:
            labels += [COARSE[kind]] * len(parts)
    return labels


def _tags(row: dict) -> tuple[list[str], list[str]]:
    """The level-1 and the level-2 label of every token of a row."""
    return [_kind(tag) for tag in row["coarse_grained"]], [_kind(tag) for tag in row["fine_grained"]]


def _name_labels(rows: Iterable[dict]) -> dict[str, str]:
    """Name word -> the one label it gets in all six languages (see "Names made the same" in the docstring).

    A name word is a capitalised token of 3 or more characters (no initial, no particle such as "van")
    that has the PERSON label in at least one row. It is ORG if any row tags it ORGANISATION, else PERSON.
    """
    seen: dict[str, set[str]] = {}
    for row in rows:
        for token, label in zip(row["tokens"], _token_labels(*_tags(row)), strict=True):
            if label in ("PERSON", "ORG") and len(token) > 2 and token[0].isupper():
                seen.setdefault(token, set()).add(label)
    return {word: "ORG" if "ORG" in labels else "PERSON" for word, labels in seen.items() if "PERSON" in labels}


def _token_offsets(doc_id: str, text: str, tokens: list[str]) -> list[tuple[int, int]]:
    """Character offsets of the tokens in the sentence. Only white space may sit between tokens."""
    offsets: list[tuple[int, int]] = []
    at = 0
    for token in tokens:
        start = text.find(token, at)
        if start < 0 or text[at:start].strip():
            raise ValueError(f"{doc_id}: token {token!r} does not follow {text[:at][-30:]!r} in the sentence")
        at = start + len(token)
        offsets.append((start, at))
    if text[at:].strip():
        raise ValueError(f"{doc_id}: text after the last token: {text[at:]!r}")
    return offsets


def _doc(row: dict, names: dict[str, str]) -> Doc:
    lang, text, tokens = row["language"], row["sentence"], row["tokens"]
    doc_id = f"{NAME}-{lang}-{row['file_name'].split('_')[0]}-{row['sentence_number']}"
    coarse, fine = _tags(row)
    # A name word without annotation gets the label it has in the other rows.
    labels = [names.get(token) if label is None else label
              for token, label in zip(tokens, _token_labels(coarse, fine), strict=True)]
    offsets = _token_offsets(doc_id, text, tokens)
    spans: list[Span] = []
    source_labels: list[str] = []
    for label, group in groupby(range(len(tokens)), key=lambda i: labels[i]):
        # A span never starts or ends on a token without a letter or digit (comma, full stop, slash).
        solid = [i for i in group if any(ch.isalnum() for ch in tokens[i])]
        if label is None or not solid:
            continue
        if label == "PERSON" and any(names.get(tokens[i]) == "ORG" for i in solid):
            label = "ORG"  # the whole name, with its particles ("van Gend en Loos")
        spans.append(Span(offsets[solid[0]][0], offsets[solid[-1]][1], label))
        pairs = dict.fromkeys(f"{coarse[i]}/{fine[i]}" for i in range(solid[0], solid[-1] + 1))
        source_labels.append("+".join(pairs))
    return Doc(id=doc_id, source=NAME, lang=lang, text=text, spans=spans, meta={"labels": source_labels})


def build(per_lang: int, seed: int) -> list[Doc]:
    rows: dict[str, list[dict]] = {lang: [] for lang in LANGS}
    with hf_file(REPO, REVISION, FILE, repo_type="dataset").open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            if row["language"] in rows:
                rows[row["language"]].append(row)
    names = _name_labels(row for lang in LANGS for row in rows[lang])
    rng = random.Random(seed)
    docs: list[Doc] = []
    for lang in LANGS:
        ordered = sorted(rows[lang], key=lambda row: (row["file_name"], row["sentence_number"]))
        chosen = sorted(rng.sample(range(len(ordered)), min(per_lang, len(ordered))))
        docs += [_doc(ordered[i], names) for i in chosen]
    return docs
